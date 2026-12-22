from typing import Annotated
from uuid import UUID

from advanced_alchemy.filters import LimitOffset, SearchFilter
from fastapi import APIRouter, Depends, Query, Response, status

from src.api.v1 import Artist
from src.db.setup import alchemy

from .schemas import ArtistCreate, ArtistQueryParams, ArtistRead, ArtistUpdate
from .service import _LOAD, ArtistService

artist_service = alchemy.provide_service(ArtistService, load=list(_LOAD))

router = APIRouter(prefix="/artists", tags=["artists"])

ServiceDep = Annotated[ArtistService, Depends(artist_service)]


def _to_read(artist) -> ArtistRead:
    return ArtistRead(
        id=artist.id,
        name=artist.name,
        biography=artist.biography,
        image_path=artist.image_path,
        created_at=artist.created_at,
        updated_at=artist.updated_at,
        albums=[c.album for c in artist.album_credits],
        tracks=[c.track for c in artist.track_credits],
    )


@router.post("", response_model=ArtistRead, status_code=status.HTTP_201_CREATED)
async def create_artist(data: ArtistCreate, service: ServiceDep) -> ArtistRead:
    created = await service.create(data.model_dump())
    return _to_read(await service.get(created.id))


@router.get("/{artist_id}", response_model=ArtistRead)
async def get_artist(artist_id: UUID, service: ServiceDep) -> ArtistRead:
    artist = await service.get(artist_id)
    return _to_read(artist)


@router.get("", response_model=list[ArtistRead])
async def list_artists(
    service: ServiceDep,
    params: Annotated[ArtistQueryParams, Query()],
    response: Response,
) -> list[ArtistRead]:
    filters: list = []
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
    artists, total = await service.get_many_and_count(
        *filters, order_by=[("name", False), ("id", False)]
    )
    response.headers["X-Total-Count"] = str(total)
    return [_to_read(a) for a in artists]


@router.patch("/{artist_id}", response_model=ArtistRead)
async def update_artist(
    artist_id: UUID, data: ArtistUpdate, service: ServiceDep
) -> ArtistRead:
    await service.update(data.model_dump(exclude_unset=True), item_id=artist_id)
    return _to_read(await service.get(artist_id))


@router.delete("/{artist_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_artist(artist_id: UUID, service: ServiceDep) -> Response:
    await service.delete(artist_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
