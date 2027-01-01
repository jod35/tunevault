from dataclasses import dataclass
from uuid import UUID

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from src.api.v1 import Playlist, Track

from .repository import _LOAD, PlaylistRepository

__all__ = [
    "_LOAD",
    "PlaylistDetailData",
    "PlaylistService",
    "PlaylistTracksData",
]


@dataclass(frozen=True)
class PlaylistDetailData:
    playlist: Playlist
    tracks: list[Track]


@dataclass(frozen=True)
class PlaylistTracksData:
    playlist: Playlist
    track_count: int


class PlaylistService(SQLAlchemyAsyncRepositoryService[Playlist]):
    repository_type = PlaylistRepository

    async def ordered_tracks(self, playlist: Playlist) -> list[Track]:
        """Return the playlist's tracks in saved order (with loaded relationships)."""
        return await self.repository.list_ordered_tracks(playlist.id)

    async def count_tracks(self, playlist_id: UUID) -> int:
        return await self.repository.count_tracks(playlist_id)

    async def list_with_counts(self) -> list[Playlist]:
        """List playlists ordered by name, with a track count per playlist."""
        return await self.repository.list_with_counts()

    async def get_playlist_detail(self, playlist_id: UUID) -> PlaylistDetailData:
        playlist = await self.get(playlist_id)
        tracks = await self.repository.list_ordered_tracks(playlist_id)
        return PlaylistDetailData(playlist=playlist, tracks=tracks)

    async def create_playlist(
        self, name: str, description: str | None, track_ids: list[UUID]
    ) -> PlaylistDetailData:
        playlist = await self.repository.insert_playlist(name, description)
        entries = [
            (track_id, position)
            for position, track_id in enumerate(dict.fromkeys(track_ids))
        ]
        await self.repository.insert_entries(playlist.id, entries)
        tracks = await self.repository.list_ordered_tracks(playlist.id)
        return PlaylistDetailData(playlist=playlist, tracks=tracks)

    async def create_with_tracks(
        self, name: str, description: str | None, track_ids: list[UUID]
    ) -> Playlist:
        detail = await self.create_playlist(name, description, track_ids)
        return detail.playlist

    async def add_tracks(
        self, playlist_id: UUID, track_ids: list[UUID]
    ) -> PlaylistTracksData:
        """Append tracks, skipping any already in the playlist."""
        playlist = await self.get(playlist_id)
        existing = await self.repository.list_track_ids(playlist_id)
        position = await self.repository.max_position(playlist_id) + 1
        entries: list[tuple[UUID, int]] = []
        for track_id in dict.fromkeys(track_ids):
            if track_id in existing:
                continue
            existing.add(track_id)
            entries.append((track_id, position))
            position += 1
        await self.repository.insert_entries(playlist_id, entries)
        count = await self.repository.count_tracks(playlist_id)
        return PlaylistTracksData(playlist=playlist, track_count=count)

    async def reorder_tracks(
        self, playlist_id: UUID, track_ids: list[UUID]
    ) -> PlaylistTracksData:
        playlist = await self.get(playlist_id)
        rows = await self.repository.list_entries(playlist_id)
        by_track = {row.track_id: row for row in rows}
        updates = [
            (by_track[track_id], position)
            for position, track_id in enumerate(track_ids)
            if track_id in by_track
        ]
        await self.repository.save_positions(updates)
        return PlaylistTracksData(playlist=playlist, track_count=len(rows))

    async def remove_track(self, playlist_id: UUID, track_id: UUID) -> None:
        await self.get(playlist_id)
        await self.repository.delete_entry(playlist_id, track_id)
        # Compact positions so order stays contiguous.
        rows = await self.repository.list_entries(playlist_id)
        await self.repository.save_positions(
            [(row, position) for position, row in enumerate(rows)]
        )
