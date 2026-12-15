from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from src.api.v1 import Playlist, PlaylistTrack, Track, TrackArtist, TrackGenre

from .repository import PlaylistRepository

_LOAD = (
    selectinload(Playlist.entries).selectinload(PlaylistTrack.track),
    selectinload(Playlist.entries)
    .selectinload(PlaylistTrack.track)
    .selectinload(Track.album),
    selectinload(Playlist.entries)
    .selectinload(PlaylistTrack.track)
    .selectinload(Track.artist_credits)
    .selectinload(TrackArtist.artist),
    selectinload(Playlist.entries)
    .selectinload(PlaylistTrack.track)
    .selectinload(Track.track_genres)
    .selectinload(TrackGenre.genre),
)


class PlaylistService(SQLAlchemyAsyncRepositoryService[Playlist]):
    repository_type = PlaylistRepository

    async def _ordered_tracks(self, playlist: Playlist) -> list[Track]:
        """Return the playlist's tracks in saved order (with loaded relationships)."""
        stmt = (
            select(Track)
            .join(PlaylistTrack, PlaylistTrack.track_id == Track.id)
            .where(PlaylistTrack.playlist_id == playlist.id)
            .options(
                selectinload(Track.album),
                selectinload(Track.artist_credits).selectinload(TrackArtist.artist),
                selectinload(Track.track_genres).selectinload(TrackGenre.genre),
            )
            .order_by(PlaylistTrack.position, Track.id)
        )
        rows = (await self.repository.session.execute(stmt)).scalars().unique().all()
        return list(rows)

    async def count_tracks(self, playlist_id) -> int:
        return await self.repository.session.scalar(
            select(func.count(PlaylistTrack.track_id)).where(
                PlaylistTrack.playlist_id == playlist_id
            )
        ) or 0

    async def _existing_track_ids(self, playlist_id) -> set:
        stmt = select(PlaylistTrack.track_id).where(
            PlaylistTrack.playlist_id == playlist_id
        )
        rows = (await self.repository.session.execute(stmt)).scalars().all()
        return set(rows)

    async def list_with_counts(self) -> list[Playlist]:
        """List playlists ordered by name, with a track count per playlist."""
        track_count = (
            select(func.count(PlaylistTrack.track_id))
            .where(PlaylistTrack.playlist_id == Playlist.id)
            .correlate(Playlist)
            .scalar_subquery()
        )
        # Artwork for list cards comes from the album of the first track.
        cover_album_id = (
            select(Track.album_id)
            .join(PlaylistTrack, PlaylistTrack.track_id == Track.id)
            .where(PlaylistTrack.playlist_id == Playlist.id)
            .order_by(PlaylistTrack.position, Track.id)
            .limit(1)
            .correlate(Playlist)
            .scalar_subquery()
        )
        stmt = (
            select(
                Playlist,
                func.coalesce(track_count, 0).label("track_count"),
                cover_album_id.label("cover_album_id"),
            )
            .order_by(Playlist.name)
        )
        rows = (await self.repository.session.execute(stmt)).all()
        playlists = []
        for playlist, count, cover in rows:
            playlist.track_count = count
            playlist.cover_album_id = cover
            playlists.append(playlist)
        return playlists

    async def create_with_tracks(self, name: str, description, track_ids: list) -> Playlist:
        playlist = Playlist(name=name, description=description)
        self.repository.session.add(playlist)
        await self.repository.session.flush()
        existing = set()
        position = 0
        for track_id in track_ids:
            if track_id in existing:
                continue
            existing.add(track_id)
            self.repository.session.add(
                PlaylistTrack(
                    playlist_id=playlist.id,
                    track_id=track_id,
                    position=position,
                )
            )
            position += 1
        await self.repository.session.flush()
        return playlist

    async def add_tracks(self, playlist_id, track_ids: list) -> int:
        """Append tracks, skipping any already in the playlist. Returns count added."""
        existing = await self._existing_track_ids(playlist_id)
        max_position = await self.repository.session.scalar(
            select(func.coalesce(func.max(PlaylistTrack.position), -1)).where(
                PlaylistTrack.playlist_id == playlist_id
            )
        )
        position = int(max_position) + 1
        added = 0
        for track_id in track_ids:
            if track_id in existing:
                continue
            existing.add(track_id)
            self.repository.session.add(
                PlaylistTrack(
                    playlist_id=playlist_id,
                    track_id=track_id,
                    position=position,
                )
            )
            position += 1
            added += 1
        await self.repository.session.flush()
        return added

    async def reorder_tracks(self, playlist_id, track_ids: list) -> None:
        stmt = (
            select(PlaylistTrack)
            .where(PlaylistTrack.playlist_id == playlist_id)
            .order_by(PlaylistTrack.position)
        )
        rows = (await self.repository.session.execute(stmt)).scalars().all()
        by_track = {row.track_id: row for row in rows}
        for position, track_id in enumerate(track_ids):
            row = by_track.get(track_id)
            if row is not None:
                row.position = position
        await self.repository.session.flush()

    async def remove_track(self, playlist_id, track_id) -> None:
        await self.repository.session.execute(
            PlaylistTrack.__table__.delete().where(
                PlaylistTrack.playlist_id == playlist_id,
                PlaylistTrack.track_id == track_id,
            )
        )
        # Compact positions so order stays contiguous.
        existing = await self._existing_track_ids(playlist_id)
        if existing:
            stmt = (
                select(PlaylistTrack)
                .where(PlaylistTrack.playlist_id == playlist_id)
                .order_by(PlaylistTrack.position)
            )
            rows = (await self.repository.session.execute(stmt)).scalars().all()
            for position, row in enumerate(rows):
                row.position = position
            await self.repository.session.flush()
