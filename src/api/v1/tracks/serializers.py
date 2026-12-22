from src.api.v1.schemas import ArtistBrief
from src.api.v1.tracks.schemas import GenreBrief, TrackRead


def track_to_read(track) -> TrackRead:
    """Serialize a Track (with loaded relationships) into a TrackRead."""
    return TrackRead(
        id=track.id,
        album_id=track.album_id,
        title=track.title,
        format=track.format,
        duration=track.duration,
        file_size=track.file_size,
        track_number=track.track_number,
        disc_number=track.disc_number,
        created_at=track.created_at,
        updated_at=track.updated_at,
        album=track.album,
        artists=[
            ArtistBrief(
                id=c.artist_id,
                name=c.artist.name,
                role=c.role,
                position=c.position,
            )
            for c in track.artist_credits
        ],
        genres=[
            GenreBrief(id=c.genre_id, name=c.genre.name)
            for c in track.track_genres
        ],
    )
