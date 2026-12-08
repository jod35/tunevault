# db models for artists

from advanced_alchemy.base import UUIDAuditBase
from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .. import *


class Artist(UUIDAuditBase):
    __tablename__ = "artists"

    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    biography: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_path: Mapped[str | None] = mapped_column(String(500))

    track_credits: Mapped[list[TrackArtist]] = relationship(
        back_populates="artist",
        cascade="all, delete-orphan",
    )

    album_credits: Mapped[list[AlbumArtist]] = relationship(
        back_populates="artist",
        cascade="all, delete-orphan",
    )
