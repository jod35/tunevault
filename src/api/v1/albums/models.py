# db models for albums

from __future__ import annotations

import uuid
from datetime import date
from typing import TYPE_CHECKING

from advanced_alchemy.base import DefaultBase, UUIDAuditBase
from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from ..artists.models import Artist
    from ..tracks.models import Track


class Album(UUIDAuditBase):
    __tablename__ = "albums"

    __table_args__ = (
        CheckConstraint(
            "release_type IN ('album', 'ep', 'single', 'compilation')",
            name="ck_albums_release_type",
        ),
    )


    title: Mapped[str] = mapped_column(String(255), nullable=False)
    release_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="album",
    )
    release_date: Mapped[date | None] = mapped_column(Date)
    artwork_path: Mapped[str | None] = mapped_column(String(500))

    tracks: Mapped[list[Track]] = relationship(
        back_populates="album",
        passive_deletes=True,
    )

    artist_credits: Mapped[list[AlbumArtist]] = relationship(
        back_populates="album",
        cascade="all, delete-orphan",
    )

class AlbumArtist(DefaultBase):
    __tablename__ = "album_artists"

    album_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("albums.id", ondelete="CASCADE"),
        primary_key=True,
    )

    artist_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("artists.id", ondelete="CASCADE"),
        primary_key=True,
    )

    role: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="primary",
    )

    position: Mapped[int] = mapped_column(
        nullable=False,
        default=1,
    )

    album: Mapped[Album] = relationship(
        back_populates="artist_credits",
    )

    artist: Mapped[Artist] = relationship(
        back_populates="album_credits",
    )