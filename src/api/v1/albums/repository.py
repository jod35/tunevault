from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from src.api.v1 import Album


class AlbumRepository(SQLAlchemyAsyncRepository[Album]):
    model_type = Album
