from src.api.v1 import Track
from src.api.v1.serializers import artist_brief_from_credit
from src.api.v1.tracks.schemas import GenreBrief, LyricLine, LyricsRead, TrackRead
from src.api.v1.tracks.utils import LyricsResult


def track_to_read(track: Track) -> TrackRead:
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
            artist_brief_from_credit(credit) for credit in track.artist_credits
        ],
        genres=[
            GenreBrief(id=c.genre_id, name=c.genre.name)
            for c in track.track_genres
        ],
    )


def lyrics_to_read(result: LyricsResult) -> LyricsRead:
    return LyricsRead(
        lyrics=result.text,
        synced=result.synced,
        lines=[LyricLine(time=line.time, text=line.text) for line in result.lines],
    )
