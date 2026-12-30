import logging
import uuid
from pathlib import Path

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from fastapi import HTTPException, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from src.api.v1 import Track
from src.api.v1.library.service import resolve_music_dir
from src.lib.paths import resolve_inside
from src.lib.transcoding import (
    PlaybackUnavailableError,
    TranscodeError,
    resolve_playback,
)

from .repository import _LOAD, TrackRepository
from .schemas import LyricsRead
from .utils import resolve_lyrics

logger = logging.getLogger(__name__)

__all__ = ["_LOAD", "TrackService"]


class TrackService(SQLAlchemyAsyncRepositoryService[Track]):
    repository_type = TrackRepository

    async def list_filtered(
        self,
        *,
        search: str | None = None,
        letter: str | None = None,
        artist: str | None = None,
        genre: str | None = None,
        album_id: uuid.UUID | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Track], int]:
        """List tracks filtered by any combination of title, album, artist, and genre."""
        return await self.repository.list_filtered(
            search=search,
            letter=letter,
            artist=artist,
            genre=genre,
            album_id=album_id,
            limit=limit,
            offset=offset,
        )

    async def resolve_file(self, track: Track) -> Path:
        music_dir = await resolve_music_dir(self.repository.session)
        if not music_dir:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No music folder configured",
            )

        path = await run_in_threadpool(resolve_inside, track.file_path, music_dir)
        if path is None:
            logger.warning("Refusing to access track %s outside MUSIC_DIR", track.id)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Track file is outside the music directory",
            )
        if not await run_in_threadpool(path.is_file):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Audio file not found",
            )
        return path

    async def get_lyrics(self, track_id: uuid.UUID) -> LyricsRead:
        track = await self.get(track_id)
        path = await self.resolve_file(track)
        lyrics = await resolve_lyrics(path, track)
        if lyrics is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No lyrics available for this track",
            )
        return lyrics

    async def stream_track(self, track_id: uuid.UUID) -> FileResponse:
        """Stream a track's audio file, transcoding when needed for playback."""
        track = await self.get(track_id)
        path = await self.resolve_file(track)

        try:
            playback = await run_in_threadpool(resolve_playback, track.id, path)
        except PlaybackUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        except TranscodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

        logger.info(
            "Streaming track %s%s",
            track.id,
            " (transcoded)" if playback.transcoded else "",
        )
        return FileResponse(str(playback.path), media_type=playback.media_type)