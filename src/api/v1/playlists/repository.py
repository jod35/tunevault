from advanced_alchemy.repository import SQLAlchemyAsyncRepository

from src.api.v1 import Playlist


class PlaylistRepository(SQLAlchemyAsyncRepository[Playlist]):
    model_type = Playlist
