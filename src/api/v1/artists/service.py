from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from src.api.v1 import Artist

from .repository import _LOAD, ArtistRepository

__all__ = ["_LOAD", "ArtistService"]


class ArtistService(SQLAlchemyAsyncRepositoryService[Artist]):
    repository_type = ArtistRepository
