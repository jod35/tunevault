# db models for library settings

from __future__ import annotations

from advanced_alchemy.base import DefaultBase
from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column


class LibrarySettings(DefaultBase):
    """Single-row table storing library preferences chosen in the web UI."""

    __tablename__ = "library_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    music_dir: Mapped[str | None] = mapped_column(String(1000), nullable=True)
