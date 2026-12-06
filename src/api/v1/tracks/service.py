from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import selectinload

from src.api.v1 import Artist, Genre, Track, TrackArtist, TrackGenre

from .repository import TrackRepository

_LOAD = (
    selectinload(Track.album),
    selectinload(Track.artist_credits).selectinload(TrackArtist.artist),
    selectinload(Track.track_genres).selectinload(TrackGenre.genre),
)


class TrackService(SQLAlchemyAsyncRepositoryService[Track]):
    repository_type = TrackRepository

    async def list_by_artist(
        self, artist: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[Track], int]:
        """List tracks filtered by an artist name (join across credits)."""
        stmt = (
            select(Track)
            .join(TrackArtist, TrackArtist.track_id == Track.id)
            .join(Artist, Artist.id == TrackArtist.artist_id)
            .where(Artist.name.ilike(f"%{artist}%"))
            .options(*_LOAD)
        )
        total = await self.repository.session.scalar(
            stmt.with_only_columns(func.count(distinct(Track.id))).order_by(None)
        )
        rows = (
            await self.repository.session.execute(stmt.offset(offset).limit(limit))
        ).scalars().unique().all()
        return list(rows), total or 0

    async def list_by_genre(
        self, genre: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[Track], int]:
        """List tracks filtered by a genre name (join across track_genres)."""
        stmt = (
            select(Track)
            .join(TrackGenre, TrackGenre.track_id == Track.id)
            .join(Genre, Genre.id == TrackGenre.genre_id)
            .where(Genre.name.ilike(f"%{genre}%"))
            .options(*_LOAD)
        )
        total = await self.repository.session.scalar(
            stmt.with_only_columns(func.count(distinct(Track.id))).order_by(None)
        )
        rows = (
            await self.repository.session.execute(stmt.offset(offset).limit(limit))
        ).scalars().unique().all()
        return list(rows), total or 0
