from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.api.v1 import (
    Album,
    AlbumArtist,
    Artist,
    Genre,
    Playlist,
    Track,
    TrackArtist,
)
from src.api.v1.albums.schemas import ArtistBrief
from src.api.v1.genres.service import GenreService
from src.api.v1.playlists.schemas import PlaylistRead
from src.api.v1.playlists.serializers import playlist_to_read
from src.api.v1.playlists.service import PlaylistService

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


async def _count(session: AsyncSession, model) -> int:
    return int(await session.scalar(select(func.count()).select_from(model)) or 0)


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
    session: AsyncSession,
    *,
    limit: int,
    exclude_ids: list[UUID] | None = None,
    random_order: bool = False,
) -> list[OverviewAlbum]:
    track_count = (
        select(func.count(Track.id))
        .where(Track.album_id == Album.id)
        .correlate(Album)
        .scalar_subquery()
    )
    order_by = (
        [func.random()]
        if random_order
        else [Album.created_at.desc(), Album.title, Album.id]
    )
    stmt = (
        select(Album, track_count.label("track_count"))
        .options(selectinload(Album.artist_credits).selectinload(AlbumArtist.artist))
        .where(Album.tracks.any())
        .order_by(*order_by)
        .limit(limit)
    )
    if exclude_ids:
        stmt = stmt.where(Album.id.notin_(exclude_ids))
    rows = (await session.execute(stmt)).unique().all()
    return [_album_card(album, int(count or 0)) for album, count in rows]


async def _top_artists(session: AsyncSession) -> list[OverviewArtist]:
    track_count = (
        select(func.count(func.distinct(TrackArtist.track_id)))
        .where(TrackArtist.artist_id == Artist.id)
        .correlate(Artist)
        .scalar_subquery()
    )
    album_count = (
        select(func.count(func.distinct(AlbumArtist.album_id)))
        .where(AlbumArtist.artist_id == Artist.id)
        .correlate(Artist)
        .scalar_subquery()
    )
    stmt = (
        select(
            Artist,
            track_count.label("track_count"),
            album_count.label("album_count"),
        )
        .where(Artist.id.in_(select(TrackArtist.artist_id)))
        .order_by(track_count.desc(), Artist.name, Artist.id)
        .limit(TOP_ARTISTS_LIMIT)
    )
    rows = (await session.execute(stmt)).all()
    return [
        OverviewArtist(
            id=artist.id,
            name=artist.name,
            track_count=int(count or 0),
            album_count=int(albums or 0),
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
    total_duration = await session.scalar(
        select(func.coalesce(func.sum(Track.duration), 0))
    )
    recent_albums = await _album_cards(session, limit=RECENT_ALBUMS_LIMIT)
    album_picks = await _album_cards(
        session,
        limit=ALBUM_PICKS_LIMIT,
        exclude_ids=[album.id for album in recent_albums],
        random_order=True,
    )
    return LibraryOverview(
        counts=LibraryOverviewCounts(
            tracks=await _count(session, Track),
            albums=await _count(session, Album),
            artists=await _count(session, Artist),
            genres=await _count(session, Genre),
            playlists=await _count(session, Playlist),
            total_duration=float(total_duration or 0),
        ),
        featured_album=recent_albums[0] if recent_albums else None,
        recent_albums=recent_albums,
        album_picks=album_picks,
        top_artists=await _top_artists(session),
        top_genres=await _top_genres(session),
        playlists=await _playlists(session),
    )
