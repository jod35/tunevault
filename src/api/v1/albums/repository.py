from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import selectinload

from src.api.v1 import Album, AlbumArtist, Artist, Track, TrackArtist

_LOAD = (
    selectinload(Album.tracks)
    .selectinload(Track.artist_credits)
    .selectinload(TrackArtist.artist),
    selectinload(Album.artist_credits).selectinload(AlbumArtist.artist),
)


class AlbumRepository(SQLAlchemyAsyncRepository[Album]):
    model_type = Album

    async def list_by_artist(
        self, artist: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[Album], int]:
        """List albums filtered by an album-artist name (join across credits)."""
        stmt = (
            select(Album)
            .join(AlbumArtist, AlbumArtist.album_id == Album.id)
            .join(Artist, Artist.id == AlbumArtist.artist_id)
            .where(Artist.name.ilike(f"%{artist}%"))
            .options(*_LOAD)
            .order_by(Album.title, Album.id)
        )
        total = await self.session.scalar(
            stmt.with_only_columns(func.count(distinct(Album.id))).order_by(None)
        )
        rows = (
            await self.session.execute(stmt.offset(offset).limit(limit))
        ).scalars().unique().all()
        return list(rows), total or 0
