from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from sqlalchemy import distinct, func, select

from src.api.v1 import Genre, TrackGenre

from .repository import GenreRepository


class GenreService(SQLAlchemyAsyncRepositoryService[Genre]):
    repository_type = GenreRepository

    async def list_with_counts(self) -> list[dict]:
        """List genres ordered by name, with the number of tracks each has."""
        stmt = (
            select(
                Genre.id,
                Genre.name,
                func.count(distinct(TrackGenre.track_id)).label("track_count"),
            )
            .outerjoin(TrackGenre, TrackGenre.genre_id == Genre.id)
            .group_by(Genre.id, Genre.name)
            .order_by(Genre.name)
        )
        rows = (await self.repository.session.execute(stmt)).all()
        return [
            {"id": row.id, "name": row.name, "track_count": row.track_count}
            for row in rows
        ]
