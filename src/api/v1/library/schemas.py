from pydantic import BaseModel


class LibraryRefreshRead(BaseModel):
    """Summary of a music library refresh."""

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


class LibraryFolderRead(BaseModel):
    name: str
    path: str


class LibraryFolderListing(BaseModel):
    path: str
    parent: str | None = None
    directories: list[LibraryFolderRead] = []
