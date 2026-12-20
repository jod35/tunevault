from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from sqlalchemy.orm import selectinload

from src.api.v1 import AlbumArtist, Artist, Track, TrackArtist

_LOAD = (
    selectinload(Artist.album_credits).selectinload(AlbumArtist.album),
    selectinload(Artist.track_credits)
    .selectinload(TrackArtist.track)
    .selectinload(Track.album),
)


class ArtistRepository(SQLAlchemyAsyncRepository[Artist]):
    model_type = Artist
