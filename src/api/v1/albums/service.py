import uuid

from advanced_alchemy.filters import (
    CollectionFilter,
    LimitOffset,
    SearchFilter,
    StatementFilter,
)
from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from fastapi import HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy import ColumnElement

from src.api.v1 import Album
from src.core.config import settings
from src.lib.paths import resolve_inside

from .repository import _LOAD, AlbumRepository
from .schemas import AlbumQueryParams, AlbumRead
from .serializers import album_to_read
from .utils import ARTWORK_CACHE_CONTROL, is_not_modified

__all__ = ["_LOAD", "AlbumService"]


class AlbumService(SQLAlchemyAsyncRepositoryService[Album]):
    repository_type = AlbumRepository

    async def list_by_artist(
        self, artist: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[Album], int]:
        """List albums filtered by an album-artist name (join across credits)."""
        return await self.repository.list_by_artist(artist, limit=limit, offset=offset)

    async def get_album_artwork(
        self, album_id: uuid.UUID, request: Request
    ) -> Response:
        album = await self.get(album_id)
        if not album.artwork_path:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Artwork not found",
            )
        path = await run_in_threadpool(
            resolve_inside, album.artwork_path, settings.ARTWORK_DIR
        )
        if path is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Artwork is outside the artwork directory",
            )
        if not await run_in_threadpool(path.is_file):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Artwork not found",
            )
        try:
            stat_result = await run_in_threadpool(path.stat)
        except OSError:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Artwork not found",
            ) from None

        response = FileResponse(
            str(path),
            stat_result=stat_result,
            headers={"Cache-Control": ARTWORK_CACHE_CONTROL},
        )
        etag = response.headers["etag"]
        if is_not_modified(request, etag, stat_result.st_mtime):
            return Response(
                status_code=status.HTTP_304_NOT_MODIFIED,
                headers={
                    "Cache-Control": ARTWORK_CACHE_CONTROL,
                    "ETag": etag,
                    "Last-Modified": response.headers["last-modified"],
                },
            )
        return response

    async def list_albums(
        self, params: AlbumQueryParams, response: Response
    ) -> list[AlbumRead]:
        """List albums matching the query, setting the total count header."""
        if params.artist:
            albums, total = await self.list_by_artist(
                params.artist, limit=params.limit, offset=params.offset
            )
            response.headers["X-Total-Count"] = str(total)
            return [album_to_read(album) for album in albums]

        filters: list[StatementFilter | ColumnElement[bool]] = []
        if params.search:
            filters.append(
                SearchFilter(
                    field_name="title",
                    value=params.search,
                    ignore_case=True,
                    escape_wildcards=True,
                )
            )
        if params.letter:
            filters.append(Album.title.ilike(f"{params.letter}%"))
        if params.release_type:
            filters.append(
                CollectionFilter(
                    field_name="release_type", values=[params.release_type]
                )
            )
        filters.append(LimitOffset(limit=params.limit, offset=params.offset))
        albums, total = await self.get_many_and_count(
            *filters, order_by=[("title", False), ("id", False)]
        )
        response.headers["X-Total-Count"] = str(total)
        return [album_to_read(album) for album in albums]