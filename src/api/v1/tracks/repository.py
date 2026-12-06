from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from src.api.v1 import Track


class TrackRepository(SQLAlchemyAsyncRepository[Track]):
    model_type = Track
