from src.api.v1 import Album, Track
from src.api.v1.serializers import artist_brief_from_credit
from src.api.v1.tracks.sorting import track_sort_key

from .schemas import AlbumRead, TrackBrief


def track_to_brief(track: Track) -> TrackBrief:
    return TrackBrief(
        id=track.id,
        title=track.title,
        format=track.format,
        duration=track.duration,
        track_number=track.track_number,
        disc_number=track.disc_number,
        artists=[artist_brief_from_credit(c) for c in track.artist_credits],
    )


def album_to_read(album: Album) -> AlbumRead:
    return AlbumRead(
        id=album.id,
        title=album.title,
        release_type=album.release_type,
        release_date=album.release_date,
        created_at=album.created_at,
        updated_at=album.updated_at,
        artists=[artist_brief_from_credit(c) for c in album.artist_credits],
        tracks=[
            track_to_brief(t) for t in sorted(album.tracks, key=track_sort_key)
        ],
        total_duration=float(
            sum(
                (t.duration for t in album.tracks if t.duration is not None),
                start=0,
            )
        ),
    )
