from src.api.v1 import Artist

from .schemas import ArtistRead


def artist_to_read(artist: Artist) -> ArtistRead:
    return ArtistRead(
        id=artist.id,
        name=artist.name,
        biography=artist.biography,
        image_path=artist.image_path,
        created_at=artist.created_at,
        updated_at=artist.updated_at,
        albums=[c.album for c in artist.album_credits],
        tracks=[c.track for c in artist.track_credits],
    )
