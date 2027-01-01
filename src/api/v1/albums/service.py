import os
import uuid
from dataclasses import dataclass
from pathlib import Path

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from fastapi.concurrency import run_in_threadpool

from src.api.v1 import Album
from src.core.config import settings
from src.core.exceptions import ForbiddenError, ResourceNotFoundError
from src.lib.paths import resolve_inside

from .repository import _LOAD, AlbumRepository
from .schemas import AlbumQueryParams

__all__ = ["_LOAD", "AlbumArtwork", "AlbumService"]


@dataclass(frozen=True)
class AlbumArtwork:
    path: Path
    stat_result: os.stat_result


class AlbumService(SQLAlchemyAsyncRepositoryService[Album]):
    repository_type = AlbumRepository

    async def list_by_artist(
        self, artist: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[Album], int]:
        """List albums filtered by an album-artist name (join across credits)."""
        return await self.repository.list_by_artist(artist, limit=limit, offset=offset)

    async def get_album_artwork(self, album_id: uuid.UUID) -> AlbumArtwork:
        album = await self.get(album_id)
        if not album.artwork_path:
            raise ResourceNotFoundError("Artwork not found")
        path = await run_in_threadpool(
            resolve_inside, album.artwork_path, settings.ARTWORK_DIR
        )
        if path is None:
            raise ForbiddenError("Artwork is outside the artwork directory")
        if not await run_in_threadpool(path.is_file):
            raise ResourceNotFoundError("Artwork not found")
        try:
            stat_result = await run_in_threadpool(path.stat)
        except OSError:
            raise ResourceNotFoundError("Artwork not found") from None
        return AlbumArtwork(path=path, stat_result=stat_result)

    async def list_albums(
        self, params: AlbumQueryParams
    ) -> tuple[list[Album], int]:
        """List albums matching the query and the total match count."""
        if params.artist:
            return await self.list_by_artist(
                params.artist, limit=params.limit, offset=params.offset
            )
        return await self.repository.list_albums(
            search=params.search,
            letter=params.letter,
            release_type=params.release_type,
            limit=params.limit,
            offset=params.offset,
        )
