from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.api.v1.tracks.schemas import TrackRead


class PlaylistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    # Ordered list of track ids that make up the initial playlist.
    track_ids: list[UUID] = Field(default_factory=list)


class PlaylistUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None


class PlaylistRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None = None
    created_at: datetime
    updated_at: datetime
    track_count: int = 0
    # Album to use for playlist artwork; the first track's album, when present.
    cover_album_id: UUID | None = None


class PlaylistDetail(PlaylistRead):
    tracks: list[TrackRead] = Field(default_factory=list)


class PlaylistAddTracks(BaseModel):
    track_ids: list[UUID] = Field(default_factory=list)


class PlaylistReorder(BaseModel):
    track_ids: list[UUID]
