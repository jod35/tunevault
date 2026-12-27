import uuid

from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from sqlalchemy import case, func, select
from sqlalchemy.orm import selectinload

from src.api.v1 import Artist, Genre, Track, TrackArtist, TrackGenre

_LOAD = (
    selectinload(Track.album),
    selectinload(Track.artist_credits).selectinload(TrackArtist.artist),
    selectinload(Track.track_genres).selectinload(TrackGenre.genre),
)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class TrackRepository(SQLAlchemyAsyncRepository[Track]):
    model_type = Track

    async def list_filtered(
        self,
        *,
        search: str | None = None,
        letter: str | None = None,
        artist: str | None = None,
        genre: str | None = None,
        album_id: uuid.UUID | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Track], int]:
        """List tracks filtered by any combination of title, album, artist, and genre."""
        conditions = []
        if search:
            conditions.append(Track.title.ilike(f"%{_escape_like(search)}%", escape="\\"))
        if letter:
            conditions.append(Track.title.ilike(f"{_escape_like(letter)}%", escape="\\"))
        if album_id is not None:
            conditions.append(Track.album_id == album_id)
        if artist:
            conditions.append(
                Track.id.in_(
                    select(TrackArtist.track_id)
                    .join(Artist, Artist.id == TrackArtist.artist_id)
                    .where(Artist.name.ilike(f"%{_escape_like(artist)}%", escape="\\"))
                )
            )
        if genre:
            conditions.append(
                Track.id.in_(
                    select(TrackGenre.track_id)
                    .join(Genre, Genre.id == TrackGenre.genre_id)
                    .where(Genre.name.ilike(f"%{_escape_like(genre)}%", escape="\\"))
                )
            )

        if album_id is not None:
            disc_number = case(
                (Track.disc_number > 0, Track.disc_number),
                else_=1,
            )
            track_number = case(
                (Track.track_number >= 0, Track.track_number),
                else_=None,
            )
            order_by = (
                disc_number,
                track_number.is_(None),
                track_number,
                Track.title,
                Track.id,
            )
        else:
            order_by = (Track.title, Track.id)

        total = await self.session.scalar(
            select(func.count()).select_from(Track).where(*conditions)
        )
        rows = (
            await self.session.execute(
                select(Track)
                .where(*conditions)
                .options(*_LOAD)
                .order_by(*order_by)
                .offset(offset)
                .limit(limit)
            )
        ).scalars().unique().all()
        return list(rows), total or 0
