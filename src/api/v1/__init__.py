from .albums.models import Album, AlbumArtist
from .artists.models import Artist
from .genres.models import Genre, TrackGenre
from .tracks.models import Track, TrackArtist

__all__ = [
    "Album",
    "AlbumArtist",
    "Artist",
    "Genre",
    "Track",
    "TrackArtist",
    "TrackGenre",
]
