from uuid import UUID

from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from src.api.v1 import (
    Album,
    AlbumArtist,
    LibrarySettings,
    Track,
)

SETTINGS_ROW_ID = 1


class LibrarySettingsRepository(SQLAlchemyAsyncRepository[LibrarySettings]):
    model_type = LibrarySettings

    async def get_music_dir(self) -> str | None:
        row = await self.session.get(LibrarySettings, SETTINGS_ROW_ID)
        if row is None or not row.music_dir:
            return None
        return row.music_dir

    async def set_music_dir(self, directory: str) -> None:
        row = await self.session.get(LibrarySettings, SETTINGS_ROW_ID)
        if row is None:
            self.session.add(LibrarySettings(id=SETTINGS_ROW_ID, music_dir=directory))
        else:
            row.music_dir = directory
        await self.session.flush()


class LibraryOverviewRepository(SQLAlchemyAsyncRepository[Album]):
    model_type = Album

    async def count(self, model) -> int:
        return int(
            await self.session.scalar(select(func.count()).select_from(model)) or 0
        )

    async def total_duration(self) -> float:
        value = await self.session.scalar(
            select(func.coalesce(func.sum(Track.duration), 0))
        )
        return float(value or 0)

    async def album_cards(
        self,
        *,
        limit: int,
        exclude_ids: list[UUID] | None = None,
        random_order: bool = False,
    ) -> list[tuple[Album, int]]:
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
        rows = (await self.session.execute(stmt)).unique().all()
        return [(album, int(count or 0)) for album, count in rows]
