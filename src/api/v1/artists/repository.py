from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from src.api.v1 import Artist


class ArtistRepository(SQLAlchemyAsyncRepository[Artist]):
    model_type = Artist
