from datetime import date
from uuid import UUID

from pydantic import BaseModel, Field

from src.api.v1.playlists.schemas import PlaylistRead
from src.api.v1.schemas import ArtistBrief


class LibraryRefreshRead(BaseModel):
    """Summary of a music library refresh."""

    # Identifies the SSE event published for this refresh, so the tab that
    # triggered it can ignore its own library-refreshed event.
    refresh_id: str | None = None
    tracks_scanned: int = 0
    artists_created: int = 0
    albums_created: int = 0
    genres_created: int = 0
    tracks_created: int = 0
    tracks_updated: int = 0
    tracks_deleted: int = 0
    associations_created: int = 0
    albums_deleted: int = 0
    artists_deleted: int = 0
    genres_deleted: int = 0


class LibraryRefreshRequest(BaseModel):
    """Optional folder chosen from the web UI to save and import."""

    directory: str | None = None


class LibrarySettingsRead(BaseModel):
    """The active music directory and where it came from."""

    music_dir: str | None = None
    source: str | None = None
    exists: bool = False


class LibraryFolderUpdate(BaseModel):
    directory: str


class LibraryFolder(BaseModel):
    name: str
    path: str


class LibraryFolderListing(BaseModel):
    path: str
    parent: str | None = None
    directories: list[LibraryFolder] = Field(default_factory=list)
    roots: list[LibraryFolder] = Field(default_factory=list)


class LibraryOverviewCounts(BaseModel):
    """Collection totals shown on the home page."""

    tracks: int = 0
    albums: int = 0
    artists: int = 0
    genres: int = 0
    playlists: int = 0
    total_duration: float = 0.0


class OverviewAlbum(BaseModel):
    """A lightweight album card for the home page."""

    id: UUID
    title: str
    release_type: str
    release_date: date | None = None
    track_count: int = 0
    artists: list[ArtistBrief] = Field(default_factory=list)


class OverviewGenre(BaseModel):
    """A genre tile with a track count."""

    id: UUID
    name: str
    track_count: int = 0


class LibraryOverview(BaseModel):
    """Everything the home page needs in one request."""

    counts: LibraryOverviewCounts
    slider_albums: list[OverviewAlbum] = Field(default_factory=list)
    recent_albums: list[OverviewAlbum] = Field(default_factory=list)
    album_picks: list[OverviewAlbum] = Field(default_factory=list)
    top_genres: list[OverviewGenre] = Field(default_factory=list)
    playlists: list[PlaylistRead] = Field(default_factory=list)
