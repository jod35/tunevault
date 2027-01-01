from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from src.db.setup import alchemy

from .schemas import ArtistCreate, ArtistQueryParams, ArtistRead, ArtistUpdate
from .serializers import artist_to_read
from .service import _LOAD, ArtistService

artist_service = alchemy.provide_service(ArtistService, load=list(_LOAD))

router = APIRouter(prefix="/artists", tags=["artists"])

ServiceDep = Annotated[ArtistService, Depends(artist_service)]


@router.post("", response_model=ArtistRead, status_code=status.HTTP_201_CREATED)
async def create_artist(data: ArtistCreate, service: ServiceDep) -> ArtistRead:
    created = await service.create(data.model_dump())
    return artist_to_read(await service.get(created.id))


@router.get("/{artist_id}", response_model=ArtistRead)
async def get_artist(artist_id: UUID, service: ServiceDep) -> ArtistRead:
    artist = await service.get(artist_id)
    return artist_to_read(artist)


@router.get("", response_model=list[ArtistRead])
async def list_artists(
    service: ServiceDep,
    params: Annotated[ArtistQueryParams, Query()],
    response: Response,
) -> list[ArtistRead]:
    artists, total = await service.list_artists(params=params)
    response.headers["X-Total-Count"] = str(total)
    return [artist_to_read(artist) for artist in artists]


@router.patch("/{artist_id}", response_model=ArtistRead)
async def update_artist(
    artist_id: UUID, data: ArtistUpdate, service: ServiceDep
) -> ArtistRead:
    await service.update(data.model_dump(exclude_unset=True), item_id=artist_id)
    return artist_to_read(await service.get(artist_id))


@router.delete("/{artist_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_artist(artist_id: UUID, service: ServiceDep) -> Response:
    await service.delete(artist_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
