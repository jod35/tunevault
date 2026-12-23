from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from src.api.v1 import Genre

from .repository import GenreRepository
from .schemas import GenreRead


class GenreService(SQLAlchemyAsyncRepositoryService[Genre]):
    repository_type = GenreRepository

    async def list_with_counts(self) -> list[GenreRead]:
        """List genres ordered by name, with the number of tracks each has."""
        rows = await self.repository.list_with_counts()
        return [GenreRead.model_validate(row) for row in rows]
