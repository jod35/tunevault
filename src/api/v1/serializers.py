from src.api.v1 import AlbumArtist, TrackArtist
from src.api.v1.schemas import ArtistBrief


def artist_brief_from_credit(credit: AlbumArtist | TrackArtist) -> ArtistBrief:
    """Serialize an artist credit with its loaded ``artist`` relationship."""
    return ArtistBrief(
        id=credit.artist_id,
        name=credit.artist.name,
        role=credit.role,
        position=credit.position,
    )
