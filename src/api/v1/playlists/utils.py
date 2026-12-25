from src.api.v1 import Playlist, Track
from src.api.v1.tracks.serializers import track_to_read

from .schemas import PlaylistDetail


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
