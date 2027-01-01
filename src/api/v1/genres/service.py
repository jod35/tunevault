from dataclasses import dataclass
from uuid import UUID

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from src.api.v1 import Genre

from .repository import GenreRepository


@dataclass(frozen=True)
class GenreCount:
    id: UUID
    name: str
    track_count: int


class GenreService(SQLAlchemyAsyncRepositoryService[Genre]):
    repository_type = GenreRepository

    async def list_with_counts(self) -> list[GenreCount]:
        """List genres ordered by name, with the number of tracks each has."""
        rows = await self.repository.list_with_counts()
        return [GenreCount(**row) for row in rows]
