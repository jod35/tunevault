from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from src.api.v1 import Genre

from .repository import GenreRepository


class GenreService(SQLAlchemyAsyncRepositoryService[Genre]):
    repository_type = GenreRepository

    async def list_with_counts(self) -> list[dict]:
        """List genres ordered by name, with the number of tracks each has."""
        return await self.repository.list_with_counts()
