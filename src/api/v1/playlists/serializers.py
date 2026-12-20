from .schemas import PlaylistRead


def playlist_to_read(playlist, count=None) -> PlaylistRead:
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
