from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ArtistCreate(BaseModel):
    name: str
    biography: str | None = None
    image_path: str | None = None


class ArtistUpdate(BaseModel):
    name: str | None = None
    biography: str | None = None
    image_path: str | None = None


class ArtistQueryParams(BaseModel):
    search: str | None = None
    letter: str | None = Field(default=None, pattern=r"^[A-Za-z]$")
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class AlbumBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    release_type: str
    release_date: date | None = None
    artwork_path: str | None = None


class TrackBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    album_id: UUID | None = None
    title: str
    format: str | None = None
    duration: Decimal | None = None
    track_number: int | None = None
    disc_number: int | None = None
    album: AlbumBrief | None = None


class ArtistRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    biography: str | None = None
    image_path: str | None = None
    created_at: datetime
    updated_at: datetime
    albums: list[AlbumBrief] = Field(default_factory=list)
    tracks: list[TrackBrief] = Field(default_factory=list)
