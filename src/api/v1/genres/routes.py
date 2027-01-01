from typing import Annotated

from fastapi import APIRouter, Depends

from src.db.setup import alchemy

from .schemas import GenreRead
from .service import GenreService

genre_service = alchemy.provide_service(GenreService)

router = APIRouter(prefix="/genres", tags=["genres"])

ServiceDep = Annotated[GenreService, Depends(genre_service)]


@router.get("", response_model=list[GenreRead])
async def list_genres(service: ServiceDep) -> list[GenreRead]:
    genres = await service.list_with_counts()
    return [
        GenreRead(id=genre.id, name=genre.name, track_count=genre.track_count)
        for genre in genres
    ]
