from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from src.api.v1 import AlbumArtist, Artist, Track, TrackArtist

_LOAD = (
    selectinload(Artist.album_credits).selectinload(AlbumArtist.album),
    selectinload(Artist.track_credits)
    .selectinload(TrackArtist.track)
    .selectinload(Track.album),
)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class ArtistRepository(SQLAlchemyAsyncRepository[Artist]):
    model_type = Artist

    async def list_artists(
        self,
        *,
        search: str | None = None,
        letter: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Artist], int]:
        conditions = []
        if search:
            conditions.append(
                Artist.name.ilike(f"%{_escape_like(search)}%", escape="\\")
            )
        if letter:
            conditions.append(
                Artist.name.ilike(f"{_escape_like(letter)}%", escape="\\")
            )

        total = await self.session.scalar(
            select(func.count()).select_from(Artist).where(*conditions)
        )
        rows = (
            await self.session.execute(
                select(Artist)
                .where(*conditions)
                .options(*_LOAD)
                .order_by(Artist.name, Artist.id)
                .offset(offset)
                .limit(limit)
            )
        ).scalars().unique().all()
        return list(rows), int(total or 0)
