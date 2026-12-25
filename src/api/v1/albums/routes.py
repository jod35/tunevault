from typing import Annotated
from uuid import UUID

from advanced_alchemy.filters import (
    CollectionFilter,
    LimitOffset,
    SearchFilter,
    StatementFilter,
)
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy import ColumnElement

from src.api.v1 import Album
from src.core.config import settings
from src.db.setup import alchemy
from src.lib.paths import resolve_inside

from .schemas import (
    AlbumCreate,
    AlbumQueryParams,
    AlbumRead,
    AlbumUpdate,
)
from .serializers import album_to_read
from .service import _LOAD, AlbumService
from .utils import ARTWORK_CACHE_CONTROL, is_not_modified

album_service = alchemy.provide_service(AlbumService, load=list(_LOAD))

router = APIRouter(prefix="/albums", tags=["albums"])

ServiceDep = Annotated[AlbumService, Depends(album_service)]


@router.post("", response_model=AlbumRead, status_code=status.HTTP_201_CREATED)
async def create_album(data: AlbumCreate, service: ServiceDep) -> AlbumRead:
    created = await service.create(data.model_dump())
    return album_to_read(await service.get(created.id))


@router.get("/{album_id}", response_model=AlbumRead)
async def get_album(album_id: UUID, service: ServiceDep) -> AlbumRead:
    album = await service.get(album_id)
    return album_to_read(album)


@router.get("/{album_id}/artwork")
async def get_album_artwork(
    album_id: UUID, request: Request, service: ServiceDep
) -> Response:
    """Serve the album's embedded artwork file, if it has one."""
    album = await service.get(album_id)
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


@router.get("", response_model=list[AlbumRead])
async def list_albums(
    service: ServiceDep,
    params: Annotated[AlbumQueryParams, Query()],
    response: Response,
) -> list[AlbumRead]:
    if params.artist:
        albums, total = await service.list_by_artist(
            params.artist, limit=params.limit, offset=params.offset
        )
        response.headers["X-Total-Count"] = str(total)
        return [album_to_read(a) for a in albums]

    filters: list[StatementFilter | ColumnElement[bool]] = []
    if params.search:
        filters.append(SearchFilter(
            field_name="title",
            value=params.search,
            ignore_case=True,
            escape_wildcards=True,
        ))
    if params.letter:
        filters.append(Album.title.ilike(f"{params.letter}%"))
    if params.release_type:
        filters.append(CollectionFilter(field_name="release_type", values=[params.release_type]))
    filters.append(LimitOffset(limit=params.limit, offset=params.offset))
    albums, total = await service.get_many_and_count(
        *filters, order_by=[("title", False), ("id", False)]
    )
    response.headers["X-Total-Count"] = str(total)
    return [album_to_read(a) for a in albums]


@router.patch("/{album_id}", response_model=AlbumRead)
async def update_album(
    album_id: UUID, data: AlbumUpdate, service: ServiceDep
) -> AlbumRead:
    await service.update(data.model_dump(exclude_unset=True), item_id=album_id)
    return album_to_read(await service.get(album_id))


@router.delete("/{album_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_album(album_id: UUID, service: ServiceDep) -> Response:
    await service.delete(album_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
