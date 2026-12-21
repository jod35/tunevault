from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from src.api.v1 import Album

from .repository import _LOAD, AlbumRepository

__all__ = ["_LOAD", "AlbumService"]


class AlbumService(SQLAlchemyAsyncRepositoryService[Album]):
    repository_type = AlbumRepository

    async def list_by_artist(
        self, artist: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[Album], int]:
        """List albums filtered by an album-artist name (join across credits)."""
        return await self.repository.list_by_artist(
            artist, limit=limit, offset=offset
        )
