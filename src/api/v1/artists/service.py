from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from sqlalchemy.orm import selectinload

from src.api.v1 import AlbumArtist, Artist, TrackArtist

from .repository import ArtistRepository

_LOAD = (
    selectinload(Artist.album_credits).selectinload(AlbumArtist.album),
    selectinload(Artist.track_credits).selectinload(TrackArtist.track),
)


class ArtistService(SQLAlchemyAsyncRepositoryService[Artist]):
    repository_type = ArtistRepository
