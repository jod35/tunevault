from __future__ import annotations

from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings as app_settings

from .models import LibrarySettings

SETTINGS_ROW_ID = 1
SOURCE_SAVED = "saved"
SOURCE_ENV = "env"


def normalize_music_dir(directory: str) -> str:
    """Expand and resolve a music directory path for storage and comparison."""
    return str(Path(directory).expanduser().resolve())


async def get_saved_music_dir(session: AsyncSession) -> str | None:
    row = await session.get(LibrarySettings, SETTINGS_ROW_ID)
    if row is None or not row.music_dir:
        return None
    return row.music_dir


async def save_music_dir(session: AsyncSession, directory: str) -> str:
    normalized = normalize_music_dir(directory)
    row = await session.get(LibrarySettings, SETTINGS_ROW_ID)
    if row is None:
        session.add(LibrarySettings(id=SETTINGS_ROW_ID, music_dir=normalized))
    else:
        row.music_dir = normalized
    await session.flush()
    return normalized


async def resolve_music_dir_with_source(
    session: AsyncSession,
) -> tuple[str | None, str | None]:
    """Return the active music directory and where it came from.

    A folder saved from the UI takes precedence over the optional ``MUSIC_DIR``
    environment variable.
    """
    saved = await get_saved_music_dir(session)
    if saved:
        return saved, SOURCE_SAVED
    if app_settings.MUSIC_DIR:
        return normalize_music_dir(app_settings.MUSIC_DIR), SOURCE_ENV
    return None, None


async def resolve_music_dir(session: AsyncSession) -> str | None:
    directory, _source = await resolve_music_dir_with_source(session)
    return directory
