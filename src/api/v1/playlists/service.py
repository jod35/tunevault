from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from src.api.v1 import Playlist, Track

from .repository import _LOAD, PlaylistRepository

__all__ = ["_LOAD", "PlaylistService"]


class PlaylistService(SQLAlchemyAsyncRepositoryService[Playlist]):
    repository_type = PlaylistRepository

    async def _ordered_tracks(self, playlist: Playlist) -> list[Track]:
        """Return the playlist's tracks in saved order (with loaded relationships)."""
        return await self.repository.list_ordered_tracks(playlist.id)

    async def count_tracks(self, playlist_id) -> int:
        return await self.repository.count_tracks(playlist_id)

    async def list_with_counts(self) -> list[Playlist]:
        """List playlists ordered by name, with a track count per playlist."""
        return await self.repository.list_with_counts()

    async def create_with_tracks(self, name: str, description, track_ids: list) -> Playlist:
        return await self.repository.create_with_tracks(name, description, track_ids)

    async def add_tracks(self, playlist_id, track_ids: list) -> int:
        """Append tracks, skipping any already in the playlist. Returns count added."""
        return await self.repository.add_tracks(playlist_id, track_ids)

    async def reorder_tracks(self, playlist_id, track_ids: list) -> None:
        await self.repository.reorder_tracks(playlist_id, track_ids)

    async def remove_track(self, playlist_id, track_id) -> None:
        await self.repository.remove_track(playlist_id, track_id)
