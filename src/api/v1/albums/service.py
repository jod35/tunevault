from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from sqlalchemy import distinct, func, select, update
from sqlalchemy.orm import selectinload

from src.api.v1 import Album, AlbumArtist, Artist, Track, TrackArtist

from .repository import AlbumRepository

_LOAD = (
    selectinload(Album.tracks)
    .selectinload(Track.artist_credits)
    .selectinload(TrackArtist.artist),
    selectinload(Album.artist_credits).selectinload(AlbumArtist.artist),
)


class AlbumService(SQLAlchemyAsyncRepositoryService[Album]):
    repository_type = AlbumRepository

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
        total = await self.repository.session.scalar(
            stmt.with_only_columns(func.count(distinct(Album.id))).order_by(None)
        )
        rows = (
            await self.repository.session.execute(stmt.offset(offset).limit(limit))
        ).scalars().unique().all()
        return list(rows), total or 0

    async def delete(self, item_id, *, auto_commit: bool = True):
        # Detach tracks so album_id is cleared regardless of FK enforcement.
        await self.repository.session.execute(
            update(Track).where(Track.album_id == item_id).values(album_id=None)
        )
        return await super().delete(item_id, auto_commit=auto_commit)
