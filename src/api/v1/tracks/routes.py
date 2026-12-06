import logging
from pathlib import Path
from typing import Annotated
from uuid import UUID

from advanced_alchemy.exceptions import NotFoundError
from advanced_alchemy.filters import CollectionFilter, LimitOffset, SearchFilter
from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import FileResponse

from src.db.setup import alchemy

MEDIA_TYPES = {
    ".mp3": "audio/mpeg",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
}

from .schemas import ArtistBrief, GenreBrief, TrackCreate, TrackRead, TrackUpdate
from .service import _LOAD, TrackService

track_service = alchemy.provide_service(TrackService, load=list(_LOAD))

router = APIRouter(prefix="/tracks", tags=["tracks"])

ServiceDep = Annotated[TrackService, Depends(track_service)]


def _to_read(track) -> TrackRead:
    return TrackRead(
        id=track.id,
        album_id=track.album_id,
        title=track.title,
        file_path=track.file_path,
        format=track.format,
        duration=track.duration,
        file_size=track.file_size,
        track_number=track.track_number,
        disc_number=track.disc_number,
        created_at=track.created_at,
        updated_at=track.updated_at,
        album=track.album,
        artists=[
            ArtistBrief(id=c.artist_id, name=c.artist.name, role=c.role, position=c.position)
            for c in track.artist_credits
        ],
        genres=[
            GenreBrief(id=c.genre_id, name=c.genre.name)
            for c in track.track_genres
        ],
    )


@router.post("", response_model=TrackRead, status_code=status.HTTP_201_CREATED)
async def create_track(data: TrackCreate, service: ServiceDep):
    created = await service.create(data.model_dump())
    return _to_read(await service.get(created.id))


@router.get("/{track_id}", response_model=TrackRead)
async def get_track(track_id: UUID, service: ServiceDep):
    try:
        track = await service.get(track_id)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Track not found")
    return _to_read(track)


@router.get("/{track_id}/stream")
async def stream_track(track_id: UUID, service: ServiceDep):
    """Stream a track's audio file (supports HTTP Range requests for seeking)."""
    try:
        track = await service.get(track_id)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Track not found")

    logging.info(f"Loading {track.file_path}")
    path = Path(track.file_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Audio file not found")

    media_type = MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")
    return FileResponse(str(path), media_type=media_type)


@router.get("", response_model=list[TrackRead])
async def list_tracks(
    service: ServiceDep,
    search: str | None = None,
    album_id: UUID | None = None,
    artist: str | None = None,
    genre: str | None = None,
    offset: int = 0,
    limit: int = 20,
):
    if artist:
        tracks, _ = await service.list_by_artist(artist, limit=limit, offset=offset)
        return [_to_read(t) for t in tracks]

    if genre:
        tracks, _ = await service.list_by_genre(genre, limit=limit, offset=offset)
        return [_to_read(t) for t in tracks]

    filters: list = []
    if search:
        filters.append(SearchFilter(field_name="title", value=search, ignore_case=True))
    if album_id is not None:
        filters.append(CollectionFilter(field_name="album_id", values=[album_id]))
    filters.append(LimitOffset(limit=limit, offset=offset))
    tracks, _ = await service.get_many_and_count(*filters)
    return [_to_read(t) for t in tracks]


@router.patch("/{track_id}", response_model=TrackRead)
async def update_track(track_id: UUID, data: TrackUpdate, service: ServiceDep):
    try:
        await service.update(data.model_dump(exclude_unset=True), item_id=track_id)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Track not found")
    return _to_read(await service.get(track_id))


@router.delete("/{track_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_track(track_id: UUID, service: ServiceDep):
    try:
        await service.delete(track_id)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Track not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
