from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

RELEASE_TYPES = ("album", "ep", "single", "compilation")


class AlbumCreate(BaseModel):
    title: str
    release_type: str = "album"
    release_date: date | None = None
    artwork_path: str | None = None


class AlbumUpdate(BaseModel):
    title: str | None = None
    release_type: str | None = None
    release_date: date | None = None
    artwork_path: str | None = None


class AlbumQueryParams(BaseModel):
    search: str | None = None
    release_type: str | None = None
    artist: str | None = None
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class ArtistBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    role: str = "primary"
    position: int = 1


class TrackBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    format: str | None = None
    duration: Decimal | None = None
    track_number: int | None = None
    disc_number: int | None = None
    artists: list[ArtistBrief] = []


class AlbumRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    release_type: str
    release_date: date | None = None
    created_at: datetime
    updated_at: datetime
    artists: list[ArtistBrief] = []
    tracks: list[TrackBrief] = []
