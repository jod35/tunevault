from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from src.api.v1 import Genre


class GenreRepository(SQLAlchemyAsyncRepository[Genre]):
    model_type = Genre
