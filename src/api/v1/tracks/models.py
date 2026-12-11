from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from advanced_alchemy.base import DefaultBase, UUIDAuditBase
from sqlalchemy import BigInteger, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from ..albums.models import Album
    from ..artists.models import Artist
    from ..genres.models import TrackGenre
    from ..playlists.models import PlaylistTrack


class Track(UUIDAuditBase):
    __tablename__ = "tracks"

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

    playlist_entries: Mapped[list[PlaylistTrack]] = relationship(
        back_populates="track",
        passive_deletes=True,
    )


class TrackArtist(DefaultBase):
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


