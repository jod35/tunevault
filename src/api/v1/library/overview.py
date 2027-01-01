from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.v1 import Album, Artist, Genre, Playlist, Track
from src.api.v1.genres.service import GenreCount, GenreService
from src.api.v1.playlists.service import PlaylistService

from .repository import LibraryOverviewRepository

SLIDER_ALBUMS_LIMIT = 8
RECENT_ALBUMS_LIMIT = 8
ALBUM_PICKS_LIMIT = 8
TOP_GENRES_LIMIT = 8
PLAYLISTS_LIMIT = 8


@dataclass(frozen=True)
class OverviewAlbumData:
    album: Album
    track_count: int


@dataclass(frozen=True)
class OverviewCountsData:
    tracks: int = 0
    albums: int = 0
    artists: int = 0
    genres: int = 0
    playlists: int = 0
    total_duration: float = 0.0


@dataclass(frozen=True)
class LibraryOverviewData:
    counts: OverviewCountsData
    slider_albums: list[OverviewAlbumData]
    recent_albums: list[OverviewAlbumData]
    album_picks: list[OverviewAlbumData]
    top_genres: list[GenreCount]
    playlists: list[Playlist]


async def _album_cards(
    repository: LibraryOverviewRepository,
    *,
    limit: int,
    exclude_ids: list[UUID] | None = None,
    random_order: bool = False,
) -> list[OverviewAlbumData]:
    rows = await repository.album_cards(
        limit=limit, exclude_ids=exclude_ids, random_order=random_order
    )
    return [
        OverviewAlbumData(album=album, track_count=count)
        for album, count in rows
    ]


async def _top_genres(session: AsyncSession) -> list[GenreCount]:
    genres = await GenreService(session).list_with_counts()
    counted = [genre for genre in genres if genre.track_count > 0]
    counted.sort(key=lambda genre: (-genre.track_count, genre.name.casefold()))
    return counted[:TOP_GENRES_LIMIT]


async def _playlists(session: AsyncSession) -> list[Playlist]:
    playlists = await PlaylistService(session).list_with_counts()
    return playlists[:PLAYLISTS_LIMIT]


async def build_library_overview(session: AsyncSession) -> LibraryOverviewData:
    """Aggregate collection stats and a curated set of home-page shelves."""
    repository = LibraryOverviewRepository(session=session)
    slider_albums = await _album_cards(
        repository, limit=SLIDER_ALBUMS_LIMIT, random_order=True
    )
    recent_albums = await _album_cards(repository, limit=RECENT_ALBUMS_LIMIT)
    album_picks = await _album_cards(
        repository,
        limit=ALBUM_PICKS_LIMIT,
        exclude_ids=[card.album.id for card in recent_albums],
        random_order=True,
    )
    return LibraryOverviewData(
        counts=OverviewCountsData(
            tracks=await repository.count(Track),
            albums=await repository.count(Album),
            artists=await repository.count(Artist),
            genres=await repository.count(Genre),
            playlists=await repository.count(Playlist),
            total_duration=await repository.total_duration(),
        ),
        slider_albums=slider_albums,
        recent_albums=recent_albums,
        album_picks=album_picks,
        top_genres=await _top_genres(session),
        playlists=await _playlists(session),
    )
