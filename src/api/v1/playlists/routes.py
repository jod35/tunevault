from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from src.api.v1.tracks.serializers import track_to_read
from src.db.setup import alchemy

from .schemas import (
    PlaylistAddTracks,
    PlaylistCreate,
    PlaylistDetail,
    PlaylistRead,
    PlaylistReorder,
    PlaylistUpdate,
)
from .service import _LOAD, PlaylistService

playlist_service = alchemy.provide_service(PlaylistService, load=list(_LOAD))

router = APIRouter(prefix="/playlists", tags=["playlists"])

ServiceDep = Annotated[PlaylistService, Depends(playlist_service)]


def _to_read(playlist, count=None) -> PlaylistRead:
    if count is None:
        count = getattr(playlist, "track_count", None)
    if count is None:
        count = len(playlist.entries)
    return PlaylistRead(
        id=playlist.id,
        name=playlist.name,
        description=playlist.description,
        created_at=playlist.created_at,
        updated_at=playlist.updated_at,
        track_count=count,
        cover_album_id=getattr(playlist, "cover_album_id", None),
    )


def _to_detail(playlist, tracks) -> PlaylistDetail:
    return PlaylistDetail(
        id=playlist.id,
        name=playlist.name,
        description=playlist.description,
        created_at=playlist.created_at,
        updated_at=playlist.updated_at,
        track_count=len(tracks),
        cover_album_id=tracks[0].album_id if tracks else None,
        tracks=[track_to_read(t) for t in tracks],
    )


@router.get("", response_model=list[PlaylistRead])
async def list_playlists(service: ServiceDep):
    playlists = await service.list_with_counts()
    return [_to_read(p) for p in playlists]


@router.post("", response_model=PlaylistDetail, status_code=status.HTTP_201_CREATED)
async def create_playlist(data: PlaylistCreate, service: ServiceDep):
    playlist = await service.create_with_tracks(
        data.name, data.description, list(data.track_ids)
    )
    tracks = await service._ordered_tracks(playlist)
    return _to_detail(playlist, tracks)


@router.get("/{playlist_id}", response_model=PlaylistDetail)
async def get_playlist(playlist_id: UUID, service: ServiceDep):
    playlist = await service.get(playlist_id)
    tracks = await service._ordered_tracks(playlist)
    return _to_detail(playlist, tracks)


@router.patch("/{playlist_id}", response_model=PlaylistRead)
async def update_playlist(
    playlist_id: UUID, data: PlaylistUpdate, service: ServiceDep
):
    updated = await service.update(
        data.model_dump(exclude_unset=True, exclude_none=True), item_id=playlist_id
    )
    return _to_read(updated)


@router.delete("/{playlist_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_playlist(playlist_id: UUID, service: ServiceDep):
    await service.delete(playlist_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{playlist_id}/tracks", response_model=PlaylistRead)
async def add_playlist_tracks(
    playlist_id: UUID, data: PlaylistAddTracks, service: ServiceDep
):
    await service.get(playlist_id)
    await service.add_tracks(playlist_id, list(data.track_ids))
    count = await service.count_tracks(playlist_id)
    return _to_read(await service.get(playlist_id), count=count)


@router.put("/{playlist_id}/tracks", response_model=PlaylistRead)
async def reorder_playlist_tracks(
    playlist_id: UUID, data: PlaylistReorder, service: ServiceDep
):
    await service.get(playlist_id)
    await service.reorder_tracks(playlist_id, list(data.track_ids))
    count = await service.count_tracks(playlist_id)
    return _to_read(await service.get(playlist_id), count=count)


@router.delete(
    "/{playlist_id}/tracks/{track_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def remove_playlist_track(
    playlist_id: UUID, track_id: UUID, service: ServiceDep
):
    await service.get(playlist_id)
    await service.remove_track(playlist_id, track_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
