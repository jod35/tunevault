import uuid

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from src.api.v1 import Track

from .repository import _LOAD, TrackRepository

__all__ = ["_LOAD", "TrackService"]


class TrackService(SQLAlchemyAsyncRepositoryService[Track]):
    repository_type = TrackRepository

    async def list_filtered(
        self,
        *,
        search: str | None = None,
        letter: str | None = None,
        artist: str | None = None,
        genre: str | None = None,
        album_id: uuid.UUID | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Track], int]:
        """List tracks filtered by any combination of title, album, artist, and genre."""
        return await self.repository.list_filtered(
            search=search,
            letter=letter,
            artist=artist,
            genre=genre,
            album_id=album_id,
            limit=limit,
            offset=offset,
        )
