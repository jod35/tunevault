# db models for playlists

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from advanced_alchemy.base import DefaultBase, UUIDAuditBase
from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from ..tracks.models import Track


class Playlist(UUIDAuditBase):
    __tablename__ = "playlists"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

    entries: Mapped[list[PlaylistTrack]] = relationship(
        back_populates="playlist",
        cascade="all, delete-orphan",
        order_by="PlaylistTrack.position",
    )


class PlaylistTrack(DefaultBase):
    __tablename__ = "playlist_tracks"

    playlist_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("playlists.id", ondelete="CASCADE"),
        primary_key=True,
    )

    track_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"),
        primary_key=True,
    )

    position: Mapped[int] = mapped_column(
        nullable=False,
        default=0,
    )

    playlist: Mapped[Playlist] = relationship(
        back_populates="entries",
    )

    track: Mapped[Track] = relationship(
        back_populates="playlist_entries",
    )
