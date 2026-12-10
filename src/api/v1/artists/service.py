from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from sqlalchemy.orm import selectinload

from src.api.v1 import AlbumArtist, Artist, Track, TrackArtist

from .repository import ArtistRepository

_LOAD = (
    selectinload(Artist.album_credits).selectinload(AlbumArtist.album),
    selectinload(Artist.track_credits)
    .selectinload(TrackArtist.track)
    .selectinload(Track.album),
)


class ArtistService(SQLAlchemyAsyncRepositoryService[Artist]):
    repository_type = ArtistRepository
