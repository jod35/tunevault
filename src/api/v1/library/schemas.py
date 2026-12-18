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
