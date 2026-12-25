import logging
from pathlib import Path

from fastapi import HTTPException, status
from fastapi.concurrency import run_in_threadpool

from src.api.v1 import Track
from src.api.v1.library.service import resolve_music_dir
from src.lib.paths import resolve_inside

from .service import TrackService

MEDIA_TYPES = {
    ".mp3": "audio/mpeg",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
}

logger = logging.getLogger(__name__)


async def resolve_track_file(track: Track, service: TrackService) -> Path:
    music_dir = await resolve_music_dir(service.repository.session)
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
