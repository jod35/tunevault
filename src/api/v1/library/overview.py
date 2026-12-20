from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.v1 import Album, Artist, Genre, Playlist, Track
from src.api.v1.albums.schemas import ArtistBrief
from src.api.v1.genres.service import GenreService
from src.api.v1.playlists.schemas import PlaylistRead
from src.api.v1.playlists.serializers import playlist_to_read
from src.api.v1.playlists.service import PlaylistService

from .repository import LibraryOverviewRepository
from .schemas import (
    LibraryOverview,
    LibraryOverviewCounts,
    OverviewAlbum,
    OverviewArtist,
    OverviewGenre,
)

RECENT_ALBUMS_LIMIT = 8
ALBUM_PICKS_LIMIT = 8
TOP_ARTISTS_LIMIT = 8
TOP_GENRES_LIMIT = 8
PLAYLISTS_LIMIT = 8


def _album_card(album: Album, track_count: int) -> OverviewAlbum:
    return OverviewAlbum(
        id=album.id,
        title=album.title,
        release_type=album.release_type,
        release_date=album.release_date,
        track_count=track_count,
        artists=[
            ArtistBrief(
                id=credit.artist_id,
                name=credit.artist.name,
                role=credit.role,
                position=credit.position,
            )
            for credit in album.artist_credits
        ],
    )


async def _album_cards(
    repository: LibraryOverviewRepository,
    *,
    limit: int,
    exclude_ids: list[UUID] | None = None,
    random_order: bool = False,
) -> list[OverviewAlbum]:
    rows = await repository.album_cards(
        limit=limit, exclude_ids=exclude_ids, random_order=random_order
    )
    return [_album_card(album, count) for album, count in rows]


async def _top_artists(
    repository: LibraryOverviewRepository,
) -> list[OverviewArtist]:
    rows = await repository.top_artists(limit=TOP_ARTISTS_LIMIT)
    return [
        OverviewArtist(
            id=artist.id,
            name=artist.name,
            track_count=count,
            album_count=albums,
        )
        for artist, count, albums in rows
    ]


async def _top_genres(session: AsyncSession) -> list[OverviewGenre]:
    rows = await GenreService(session).list_with_counts()
    counted = [row for row in rows if row["track_count"] > 0]
    counted.sort(key=lambda row: (-row["track_count"], row["name"].casefold()))
    return [OverviewGenre(**row) for row in counted[:TOP_GENRES_LIMIT]]


async def _playlists(session: AsyncSession) -> list[PlaylistRead]:
    playlists = await PlaylistService(session).list_with_counts()
    return [playlist_to_read(playlist) for playlist in playlists[:PLAYLISTS_LIMIT]]


async def build_library_overview(session: AsyncSession) -> LibraryOverview:
    """Aggregate collection stats and a curated set of home-page shelves."""
    repository = LibraryOverviewRepository(session=session)
    recent_albums = await _album_cards(repository, limit=RECENT_ALBUMS_LIMIT)
    album_picks = await _album_cards(
        repository,
        limit=ALBUM_PICKS_LIMIT,
        exclude_ids=[album.id for album in recent_albums],
        random_order=True,
    )
    return LibraryOverview(
        counts=LibraryOverviewCounts(
            tracks=await repository.count(Track),
            albums=await repository.count(Album),
            artists=await repository.count(Artist),
            genres=await repository.count(Genre),
            playlists=await repository.count(Playlist),
            total_duration=await repository.total_duration(),
        ),
        featured_album=recent_albums[0] if recent_albums else None,
        recent_albums=recent_albums,
        album_picks=album_picks,
        top_artists=await _top_artists(repository),
        top_genres=await _top_genres(session),
        playlists=await _playlists(session),
    )
