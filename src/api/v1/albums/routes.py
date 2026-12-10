from typing import Annotated
from uuid import UUID

from advanced_alchemy.filters import CollectionFilter, LimitOffset, SearchFilter
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse

from src.api.v1 import Album
from src.config import settings
from src.db.setup import alchemy
from src.lib.paths import resolve_inside

from .schemas import (
    AlbumCreate,
    AlbumQueryParams,
    AlbumRead,
    AlbumUpdate,
    ArtistBrief,
    TrackBrief,
)
from .service import _LOAD, AlbumService

album_service = alchemy.provide_service(AlbumService, load=list(_LOAD))

router = APIRouter(prefix="/albums", tags=["albums"])

ServiceDep = Annotated[AlbumService, Depends(album_service)]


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
async def create_album(data: AlbumCreate, service: ServiceDep):
    created = await service.create(data.model_dump())
    return _to_read(await service.get(created.id))


@router.get("/{album_id}", response_model=AlbumRead)
async def get_album(album_id: UUID, service: ServiceDep):
    album = await service.get(album_id)
    return _to_read(album)


@router.get("/{album_id}/artwork")
async def get_album_artwork(album_id: UUID, service: ServiceDep):
    """Serve the album's embedded artwork file, if it has one."""
    album = await service.get(album_id)
    if not album.artwork_path:
        raise HTTPException(status_code=404, detail="Artwork not found")
    path = resolve_inside(album.artwork_path, settings.ARTWORK_DIR)
    if path is None:
        raise HTTPException(
            status_code=403, detail="Artwork is outside the artwork directory"
        )
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Artwork not found")
    return FileResponse(str(path))


@router.get("", response_model=list[AlbumRead])
async def list_albums(
    service: ServiceDep,
    params: Annotated[AlbumQueryParams, Query()],
    response: Response,
):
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
async def update_album(album_id: UUID, data: AlbumUpdate, service: ServiceDep):
    await service.update(data.model_dump(exclude_unset=True), item_id=album_id)
    return _to_read(await service.get(album_id))


@router.delete("/{album_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_album(album_id: UUID, service: ServiceDep):
    await service.delete(album_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
