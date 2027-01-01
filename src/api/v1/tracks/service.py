import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from fastapi.concurrency import run_in_threadpool

from src.api.v1 import Track
from src.api.v1.library.service import resolve_music_dir
from src.core.exceptions import (
    ForbiddenError,
    InvalidRequestError,
    ResourceNotFoundError,
    ServiceUnavailableError,
    UnprocessableEntityError,
)
from src.lib.paths import resolve_inside
from src.lib.transcoding import (
    PlaybackUnavailableError,
    TranscodeError,
    remove_cached_transcodes,
    resolve_playback,
)

from .repository import _LOAD, TrackRepository
from .utils import LyricsResult, resolve_lyrics

logger = logging.getLogger(__name__)

__all__ = ["_LOAD", "Playback", "TrackService"]


@dataclass(frozen=True)
class Playback:
    path: Path
    media_type: str
    transcoded: bool = False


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
            raise InvalidRequestError("No music folder configured")

        path = await run_in_threadpool(resolve_inside, track.file_path, music_dir)
        if path is None:
            logger.warning("Refusing to access track %s outside MUSIC_DIR", track.id)
            raise ForbiddenError("Track file is outside the music directory")
        if not await run_in_threadpool(path.is_file):
            raise ResourceNotFoundError("Audio file not found")
        return path

    async def get_lyrics(self, track_id: uuid.UUID) -> LyricsResult:
        track = await self.get(track_id)
        path = await self.resolve_file(track)
        lyrics = await resolve_lyrics(path, track)
        if lyrics is None:
            raise ResourceNotFoundError("No lyrics available for this track")
        return lyrics

    async def stream_track(self, track_id: uuid.UUID) -> Playback:
        """Resolve the file to stream, transcoding when playback requires it."""
        track = await self.get(track_id)
        path = await self.resolve_file(track)

        try:
            playback = await run_in_threadpool(resolve_playback, track.id, path)
        except PlaybackUnavailableError as exc:
            raise ServiceUnavailableError(str(exc)) from exc
        except TranscodeError as exc:
            raise UnprocessableEntityError(str(exc)) from exc

        logger.info(
            "Streaming track %s%s",
            track.id,
            " (transcoded)" if playback.transcoded else "",
        )
        return Playback(
            path=playback.path,
            media_type=playback.media_type,
            transcoded=playback.transcoded,
        )

    async def delete_track(self, track_id: uuid.UUID) -> None:
        await self.delete(track_id)
        await run_in_threadpool(remove_cached_transcodes, str(track_id))
