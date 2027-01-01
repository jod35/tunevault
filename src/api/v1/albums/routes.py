from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import FileResponse

from src.db.setup import alchemy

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
    artwork = await service.get_album_artwork(album_id=album_id)
    file_response = FileResponse(
        str(artwork.path),
        stat_result=artwork.stat_result,
        headers={"Cache-Control": ARTWORK_CACHE_CONTROL},
    )
    etag = file_response.headers["etag"]
    if is_not_modified(request, etag, artwork.stat_result.st_mtime):
        return Response(
            status_code=status.HTTP_304_NOT_MODIFIED,
            headers={
                "Cache-Control": ARTWORK_CACHE_CONTROL,
                "ETag": etag,
                "Last-Modified": file_response.headers["last-modified"],
            },
        )
    return file_response


@router.get("", response_model=list[AlbumRead])
async def list_albums(
    service: ServiceDep,
    params: Annotated[AlbumQueryParams, Query()],
    response: Response,
) -> list[AlbumRead]:
    albums, total = await service.list_albums(params=params)
    response.headers["X-Total-Count"] = str(total)
    return [album_to_read(album) for album in albums]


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
