import uuid

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from fastapi import HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from src.api.v1 import Album
from src.core.config import settings
from src.lib.paths import resolve_inside

from .repository import _LOAD, AlbumRepository
from .utils import ARTWORK_CACHE_CONTROL, is_not_modified

__all__ = ["_LOAD", "AlbumService"]


class AlbumService(SQLAlchemyAsyncRepositoryService[Album]):
    repository_type = AlbumRepository

    async def list_by_artist(
        self, artist: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[Album], int]:
        """List albums filtered by an album-artist name (join across credits)."""
        return await self.repository.list_by_artist(artist, limit=limit, offset=offset)

    async def get_album_artwork(
        self, album_id: uuid.UUID, request: Request
    ) -> Response:
        album = await self.get(album_id)
        if not album.artwork_path:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Artwork not found",
            )
        path = await run_in_threadpool(
            resolve_inside, album.artwork_path, settings.ARTWORK_DIR
        )
        if path is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Artwork is outside the artwork directory",
            )
        if not await run_in_threadpool(path.is_file):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Artwork not found",
            )
        try:
            stat_result = await run_in_threadpool(path.stat)
        except OSError:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Artwork not found",
            ) from None

        response = FileResponse(
            str(path),
            stat_result=stat_result,
            headers={"Cache-Control": ARTWORK_CACHE_CONTROL},
        )
        etag = response.headers["etag"]
        if is_not_modified(request, etag, stat_result.st_mtime):
            return Response(
                status_code=status.HTTP_304_NOT_MODIFIED,
                headers={
                    "Cache-Control": ARTWORK_CACHE_CONTROL,
                    "ETag": etag,
                    "Last-Modified": response.headers["last-modified"],
                },
            )
        return response
