from advanced_alchemy.filters import LimitOffset, SearchFilter, StatementFilter
from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from fastapi import Response
from sqlalchemy import ColumnElement

from src.api.v1 import Artist
from src.api.v1.artists.schemas import ArtistQueryParams
from src.api.v1.artists.serializers import artist_to_read

from .repository import _LOAD, ArtistRepository

__all__ = ["_LOAD", "ArtistService"]


class ArtistService(SQLAlchemyAsyncRepositoryService[Artist]):
    repository_type = ArtistRepository

    async def list_artists(self, params:ArtistQueryParams, response: Response):
        filters: list[StatementFilter | ColumnElement[bool]] = []
        if params.search:
            filters.append(SearchFilter(
                field_name="name",
                value=params.search,
                ignore_case=True,
                escape_wildcards=True,
            ))
        if params.letter:
            filters.append(Artist.name.ilike(f"{params.letter}%"))
        filters.append(LimitOffset(limit=params.limit, offset=params.offset))
        artists, total = await self.get_many_and_count(
            *filters, order_by=[("name", False), ("id", False)]
        )
        response.headers["X-Total-Count"] = str(total)
        return [artist_to_read(a) for a in artists]