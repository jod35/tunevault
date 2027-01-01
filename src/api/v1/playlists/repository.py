import uuid

from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from src.api.v1 import Playlist, PlaylistTrack, Track, TrackArtist, TrackGenre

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


class PlaylistRepository(SQLAlchemyAsyncRepository[Playlist]):
    model_type = Playlist

    async def list_ordered_tracks(self, playlist_id: uuid.UUID) -> list[Track]:
        """Return the playlist's tracks in saved order (with loaded relationships)."""
        stmt = (
            select(Track)
            .join(PlaylistTrack, PlaylistTrack.track_id == Track.id)
            .where(PlaylistTrack.playlist_id == playlist_id)
            .options(
                selectinload(Track.album),
                selectinload(Track.artist_credits).selectinload(TrackArtist.artist),
                selectinload(Track.track_genres).selectinload(TrackGenre.genre),
            )
            .order_by(PlaylistTrack.position, Track.id)
        )
        rows = (await self.session.execute(stmt)).scalars().unique().all()
        return list(rows)

    async def count_tracks(self, playlist_id: uuid.UUID) -> int:
        return await self.session.scalar(
            select(func.count(PlaylistTrack.track_id)).where(
                PlaylistTrack.playlist_id == playlist_id
            )
        ) or 0

    async def list_track_ids(self, playlist_id: uuid.UUID) -> set[uuid.UUID]:
        stmt = select(PlaylistTrack.track_id).where(
            PlaylistTrack.playlist_id == playlist_id
        )
        rows = (await self.session.execute(stmt)).scalars().all()
        return set(rows)

    async def list_entries(self, playlist_id: uuid.UUID) -> list[PlaylistTrack]:
        stmt = (
            select(PlaylistTrack)
            .where(PlaylistTrack.playlist_id == playlist_id)
            .order_by(PlaylistTrack.position)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def max_position(self, playlist_id: uuid.UUID) -> int:
        value = await self.session.scalar(
            select(func.coalesce(func.max(PlaylistTrack.position), -1)).where(
                PlaylistTrack.playlist_id == playlist_id
            )
        )
        return int(value)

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
        rows = (await self.session.execute(stmt)).all()
        playlists = []
        for playlist, count, cover in rows:
            playlist.track_count = count
            playlist.cover_album_id = cover
            playlists.append(playlist)
        return playlists

    async def insert_playlist(
        self, name: str, description: str | None = None
    ) -> Playlist:
        playlist = Playlist(name=name, description=description)
        self.session.add(playlist)
        await self.session.flush()
        return playlist

    async def insert_entries(
        self, playlist_id: uuid.UUID, entries: list[tuple[uuid.UUID, int]]
    ) -> None:
        for track_id, position in entries:
            self.session.add(
                PlaylistTrack(
                    playlist_id=playlist_id,
                    track_id=track_id,
                    position=position,
                )
            )
        await self.session.flush()

    async def delete_entry(self, playlist_id: uuid.UUID, track_id: uuid.UUID) -> None:
        await self.session.execute(
            PlaylistTrack.__table__.delete().where(
                PlaylistTrack.playlist_id == playlist_id,
                PlaylistTrack.track_id == track_id,
            )
        )
        await self.session.flush()

    async def save_positions(
        self, updates: list[tuple[PlaylistTrack, int]]
    ) -> None:
        for entry, position in updates:
            entry.position = position
        await self.session.flush()
