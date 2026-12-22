from datetime import UTC
from email.utils import parsedate_to_datetime
from typing import Annotated
from uuid import UUID

from advanced_alchemy.filters import CollectionFilter, LimitOffset, SearchFilter
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse

from src.api.v1 import Album
from src.api.v1.schemas import ArtistBrief
from src.core.config import settings
from src.db.setup import alchemy
from src.lib.paths import resolve_inside

from .schemas import (
    AlbumCreate,
    AlbumQueryParams,
    AlbumRead,
    AlbumUpdate,
    TrackBrief,
)
from .service import _LOAD, AlbumService

album_service = alchemy.provide_service(AlbumService, load=list(_LOAD))

router = APIRouter(prefix="/albums", tags=["albums"])

ServiceDep = Annotated[AlbumService, Depends(album_service)]

ARTWORK_CACHE_CONTROL = "public, max-age=86400, must-revalidate"


def _etag_matches(header_value: str, etag: str) -> bool:
    """Compare an If-None-Match header using weak ETag comparison."""
    target = etag[2:].strip() if etag.startswith("W/") else etag
    for candidate in header_value.split(","):
        candidate = candidate.strip()
        if candidate == "*":
            return True
        if candidate.startswith("W/"):
            candidate = candidate[2:].strip()
        if candidate == target:
            return True
    return False


def _is_not_modified(request: Request, etag: str, mtime: float) -> bool:
    if_none_match = request.headers.get("if-none-match")
    if if_none_match is not None:
        return _etag_matches(if_none_match, etag)

    if_modified_since = request.headers.get("if-modified-since")
    if not if_modified_since:
        return False
    try:
        since = parsedate_to_datetime(if_modified_since)
    except (TypeError, ValueError, OverflowError):
        return False
    if since is None:
        return False
    if since.tzinfo is None:
        since = since.replace(tzinfo=UTC)
    return int(mtime) <= int(since.timestamp())


def _track_brief(track) -> TrackBrief:
    return TrackBrief(
        id=track.id,
        title=track.title,
        format=track.format,
        duration=track.duration,
        track_number=track.track_number,
        disc_number=track.disc_number,
        artists=[
            ArtistBrief(
                id=c.artist_id,
                name=c.artist.name,
                role=c.role,
                position=c.position,
            )
            for c in track.artist_credits
        ],
    )


def _to_read(album) -> AlbumRead:
    return AlbumRead(
        id=album.id,
        title=album.title,
        release_type=album.release_type,
        release_date=album.release_date,
        created_at=album.created_at,
        updated_at=album.updated_at,
        artists=[
            ArtistBrief(id=c.artist_id, name=c.artist.name, role=c.role, position=c.position)
            for c in album.artist_credits
        ],
        tracks=[_track_brief(t) for t in album.tracks],
    )


@router.post("", response_model=AlbumRead, status_code=status.HTTP_201_CREATED)
async def create_album(data: AlbumCreate, service: ServiceDep) -> AlbumRead:
    created = await service.create(data.model_dump())
    return _to_read(await service.get(created.id))


@router.get("/{album_id}", response_model=AlbumRead)
async def get_album(album_id: UUID, service: ServiceDep) -> AlbumRead:
    album = await service.get(album_id)
    return _to_read(album)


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
    path = resolve_inside(album.artwork_path, settings.ARTWORK_DIR)
    if path is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Artwork is outside the artwork directory",
        )
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Artwork not found",
        )
    try:
        stat_result = path.stat()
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
    if _is_not_modified(request, etag, stat_result.st_mtime):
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
        return [_to_read(a) for a in albums]

    filters: list = []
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
    return [_to_read(a) for a in albums]


@router.patch("/{album_id}", response_model=AlbumRead)
async def update_album(
    album_id: UUID, data: AlbumUpdate, service: ServiceDep
) -> AlbumRead:
    await service.update(data.model_dump(exclude_unset=True), item_id=album_id)
    return _to_read(await service.get(album_id))


@router.delete("/{album_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_album(album_id: UUID, service: ServiceDep) -> Response:
    await service.delete(album_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
