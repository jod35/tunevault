from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ReleaseType = Literal["album", "ep", "single", "compilation"]


class AlbumCreate(BaseModel):
    title: str
    release_type: ReleaseType = "album"
    release_date: date | None = None
    artwork_path: str | None = None


class AlbumUpdate(BaseModel):
    title: str | None = None
    release_type: ReleaseType | None = None
    release_date: date | None = None
    artwork_path: str | None = None


class AlbumQueryParams(BaseModel):
    search: str | None = None
    letter: str | None = Field(default=None, pattern=r"^[A-Za-z]$")
    release_type: ReleaseType | None = None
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
    artists: list[ArtistBrief] = Field(default_factory=list)


class AlbumRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    release_type: str
    release_date: date | None = None
    created_at: datetime
    updated_at: datetime
    artists: list[ArtistBrief] = Field(default_factory=list)
    tracks: list[TrackBrief] = Field(default_factory=list)
