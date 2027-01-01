from src.api.v1 import Playlist, Track
from src.api.v1.tracks.serializers import track_to_read

from .schemas import PlaylistDetail, PlaylistRead


def playlist_to_read(
    playlist: Playlist, count: int | None = None
) -> PlaylistRead:
    """Serialize a Playlist (optionally with a precomputed track count)."""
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


def to_playlist_detail(playlist: Playlist, tracks: list[Track]) -> PlaylistDetail:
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
