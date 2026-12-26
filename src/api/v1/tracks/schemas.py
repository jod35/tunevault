from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.api.v1.schemas import ArtistBrief


class TrackCreate(BaseModel):
    album_id: UUID | None = None
    title: str
    file_path: str
    format: str | None = None
    duration: Decimal | None = None
    file_size: int | None = None
    track_number: int | None = None
    disc_number: int | None = None


class TrackUpdate(BaseModel):
    album_id: UUID | None = None
    title: str | None = None
    file_path: str | None = None
    format: str | None = None
    duration: Decimal | None = None
    file_size: int | None = None
    track_number: int | None = None
    disc_number: int | None = None


class TrackQueryParams(BaseModel):
    search: str | None = None
    letter: str | None = Field(default=None, pattern=r"^[A-Za-z]$")
    album_id: UUID | None = None
    artist: str | None = None
    genre: str | None = None
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class AlbumBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    release_type: str


class GenreBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str


class LyricLine(BaseModel):
    """A single lyric line and its start time in seconds."""

    time: float
    text: str


class LyricsRead(BaseModel):
    """Embedded lyrics for a track."""

    lyrics: str
    synced: bool = False
    lines: list[LyricLine] = Field(default_factory=list)


class TrackRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    album_id: UUID | None = None
    title: str
    format: str | None = None
    duration: Decimal | None = None
    file_size: int | None = None
    track_number: int | None = None
    disc_number: int | None = None
    created_at: datetime
    updated_at: datetime
    album: AlbumBrief | None = None
    artists: list[ArtistBrief] = Field(default_factory=list)
    genres: list[GenreBrief] = Field(default_factory=list)
