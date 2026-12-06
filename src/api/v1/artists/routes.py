from typing import Annotated
from uuid import UUID

from advanced_alchemy.exceptions import NotFoundError
from advanced_alchemy.filters import LimitOffset, SearchFilter
from fastapi import APIRouter, Depends, HTTPException, Response, status

from src.db.setup import alchemy

from .schemas import ArtistCreate, ArtistRead, ArtistUpdate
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
async def create_artist(data: ArtistCreate, service: ServiceDep):
    created = await service.create(data.model_dump())
    return _to_read(await service.get(created.id))


@router.get("/{artist_id}", response_model=ArtistRead)
async def get_artist(artist_id: UUID, service: ServiceDep):
    try:
        artist = await service.get(artist_id)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Artist not found")
    return _to_read(artist)


@router.get("", response_model=list[ArtistRead])
async def list_artists(
    service: ServiceDep,
    search: str | None = None,
    offset: int = 0,
    limit: int = 20,
):
    filters: list = []
    if search:
        filters.append(SearchFilter(field_name="name", value=search, ignore_case=True))
    filters.append(LimitOffset(limit=limit, offset=offset))
    artists, _ = await service.get_many_and_count(*filters)
    return [_to_read(a) for a in artists]


@router.patch("/{artist_id}", response_model=ArtistRead)
async def update_artist(artist_id: UUID, data: ArtistUpdate, service: ServiceDep):
    try:
        await service.update(data.model_dump(exclude_unset=True), item_id=artist_id)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Artist not found")
    return _to_read(await service.get(artist_id))


@router.delete("/{artist_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_artist(artist_id: UUID, service: ServiceDep):
    try:
        await service.delete(artist_id)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Artist not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
