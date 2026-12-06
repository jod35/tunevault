from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from advanced_alchemy.base import UUIDAuditBase
from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

if TYPE_CHECKING:
    from ..tracks.models import Track


class Genre(UUIDAuditBase):
    __tablename__ = "genres"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True,
    )

    track_credits: Mapped[list[TrackGenre]] = relationship(
        back_populates="genre",
        cascade="all, delete-orphan",
    )


class TrackGenre(UUIDAuditBase):
    __tablename__ = "track_genres"

    track_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"),
        primary_key=True,
    )

    genre_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("genres.id", ondelete="CASCADE"),
        primary_key=True,
    )

    track: Mapped[Track] = relationship(
        back_populates="track_genres",
    )

    genre: Mapped[Genre] = relationship(
        back_populates="track_credits",
    )
