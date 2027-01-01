from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from src.api.v1 import Artist
from src.api.v1.artists.schemas import ArtistQueryParams

from .repository import _LOAD, ArtistRepository

__all__ = ["_LOAD", "ArtistService"]


class ArtistService(SQLAlchemyAsyncRepositoryService[Artist]):
    repository_type = ArtistRepository

    async def list_artists(
        self, params: ArtistQueryParams
    ) -> tuple[list[Artist], int]:
        return await self.repository.list_artists(
            search=params.search,
            letter=params.letter,
            limit=params.limit,
            offset=params.offset,
        )
