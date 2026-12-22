import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse

from src.api.v1.library.service import resolve_music_dir
from src.db.setup import alchemy
from src.lib.lyrics import extract_lyrics
from src.lib.paths import resolve_inside

from .schemas import (
    LyricsRead,
    TrackCreate,
    TrackQueryParams,
    TrackRead,
    TrackUpdate,
)
from .serializers import track_to_read
from .service import _LOAD, TrackService

MEDIA_TYPES = {
    ".mp3": "audio/mpeg",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
}

logger = logging.getLogger(__name__)

track_service = alchemy.provide_service(TrackService, load=list(_LOAD))

router = APIRouter(prefix="/tracks", tags=["tracks"])

ServiceDep = Annotated[TrackService, Depends(track_service)]

_to_read = track_to_read


@router.post("", response_model=TrackRead, status_code=status.HTTP_201_CREATED)
async def create_track(data: TrackCreate, service: ServiceDep) -> TrackRead:
    created = await service.create(data.model_dump())
    return _to_read(await service.get(created.id))


@router.get("/{track_id}", response_model=TrackRead)
async def get_track(track_id: UUID, service: ServiceDep) -> TrackRead:
    track = await service.get(track_id)
    return _to_read(track)


@router.get("/{track_id}/stream")
async def stream_track(track_id: UUID, service: ServiceDep) -> FileResponse:
    """Stream a track's audio file (supports HTTP Range requests for seeking)."""
    track = await service.get(track_id)
    music_dir = await resolve_music_dir(service.repository.session)
    if not music_dir:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No music folder configured",
        )

    path = resolve_inside(track.file_path, music_dir)
    if path is None:
        logger.warning("Refusing to stream track %s outside MUSIC_DIR", track.id)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Track file is outside the music directory",
        )
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio file not found",
        )

    logger.info("Streaming track %s", track.id)
    media_type = MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")
    return FileResponse(str(path), media_type=media_type)


@router.get("/{track_id}/lyrics", response_model=LyricsRead)
async def get_track_lyrics(track_id: UUID, service: ServiceDep) -> LyricsRead:
    """Return a track's embedded lyrics (extracted on demand)."""
    track = await service.get(track_id)
    music_dir = await resolve_music_dir(service.repository.session)
    if not music_dir:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No music folder configured",
        )

    path = resolve_inside(track.file_path, music_dir)
    if path is None:
        logger.warning(
            "Refusing to read lyrics for track %s outside MUSIC_DIR", track.id
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Track file is outside the music directory",
        )
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio file not found",
        )

    lyrics, synced = extract_lyrics(path)
    if not lyrics:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No lyrics available for this track",
        )

    return LyricsRead(lyrics=lyrics, synced=synced)


@router.get("", response_model=list[TrackRead])
async def list_tracks(
    service: ServiceDep,
    params: Annotated[TrackQueryParams, Query()],
    response: Response,
) -> list[TrackRead]:
    tracks, total = await service.list_filtered(**params.model_dump())
    response.headers["X-Total-Count"] = str(total)
    return [_to_read(t) for t in tracks]


@router.patch("/{track_id}", response_model=TrackRead)
async def update_track(track_id: UUID, data: TrackUpdate, service: ServiceDep) -> TrackRead:
    await service.update(data.model_dump(exclude_unset=True), item_id=track_id)
    return _to_read(await service.get(track_id))


@router.delete("/{track_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_track(track_id: UUID, service: ServiceDep) -> Response:
    await service.delete(track_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
