import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from src.db.setup import alchemy
from src.lib.transcoding import (
    PlaybackUnavailableError,
    TranscodeError,
    remove_cached_transcodes,
    resolve_playback,
)

from .schemas import (
    LyricsRead,
    TrackCreate,
    TrackQueryParams,
    TrackRead,
    TrackUpdate,
)
from .serializers import track_to_read
from .service import _LOAD, TrackService

logger = logging.getLogger(__name__)

track_service = alchemy.provide_service(TrackService, load=list(_LOAD))

router = APIRouter(prefix="/tracks", tags=["tracks"])

ServiceDep = Annotated[TrackService, Depends(track_service)]


@router.post("", response_model=TrackRead, status_code=status.HTTP_201_CREATED)
async def create_track(data: TrackCreate, service: ServiceDep) -> TrackRead:
    created = await service.create(data.model_dump())
    return track_to_read(await service.get(created.id))


@router.get("/{track_id}", response_model=TrackRead)
async def get_track(track_id: UUID, service: ServiceDep) -> TrackRead:
    track = await service.get(track_id)
    return track_to_read(track)


@router.get("/{track_id}/stream")
async def stream_track(track_id: UUID, service: ServiceDep) -> FileResponse:
    """Stream a track's audio file (supports HTTP Range requests for seeking)."""
    track = await service.get(track_id)
    path = await service.resolve_file(track)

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


@router.get("/{track_id}/lyrics", response_model=LyricsRead)
async def get_track_lyrics(track_id: UUID, service: ServiceDep) -> LyricsRead:
    """Return a track's embedded lyrics (extracted on demand)."""
    return await service.get_lyrics(track_id)


@router.get("", response_model=list[TrackRead])
async def list_tracks(
    service: ServiceDep,
    params: Annotated[TrackQueryParams, Query()],
    response: Response,
) -> list[TrackRead]:
    tracks, total = await service.list_filtered(**params.model_dump())
    response.headers["X-Total-Count"] = str(total)
    return [track_to_read(t) for t in tracks]


@router.patch("/{track_id}", response_model=TrackRead)
async def update_track(track_id: UUID, data: TrackUpdate, service: ServiceDep) -> TrackRead:
    await service.update(data.model_dump(exclude_unset=True), item_id=track_id)
    return track_to_read(await service.get(track_id))


@router.delete("/{track_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_track(track_id: UUID, service: ServiceDep) -> Response:
    await service.delete(track_id)
    await run_in_threadpool(remove_cached_transcodes, str(track_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
