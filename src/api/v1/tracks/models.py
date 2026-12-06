import uuid
from datetime import datetime
from decimal import Decimal

from advanced_alchemy.base import UUIDAuditBase
from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from .. import *


class Track(UUIDAuditBase):
    __tablename__ = "tracks"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    album_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("albums.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    title: Mapped[str] = mapped_column(String(255), nullable=False)

    file_path: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
        unique=True,
    )

    format: Mapped[str | None] = mapped_column(String(20))
    duration: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    file_size: Mapped[int | None] = mapped_column(BigInteger)

    track_number: Mapped[int | None]
    disc_number: Mapped[int | None]

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    album: Mapped[Album | None] = relationship(
        back_populates="tracks",
    )

    artist_credits: Mapped[list[TrackArtist]] = relationship(
        back_populates="track",
        cascade="all, delete-orphan",
    )

    track_genres: Mapped[list[TrackGenre]] = relationship(
        "TrackGenre",
        back_populates="track",
        cascade="all, delete-orphan",
    )


class TrackArtist(UUIDAuditBase):
    __tablename__ = "track_artists"

    track_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"),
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

    track: Mapped[Track] = relationship(
        back_populates="artist_credits",
    )

    artist: Mapped[Artist] = relationship(
        back_populates="track_credits",
    )


