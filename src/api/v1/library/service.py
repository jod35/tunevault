from __future__ import annotations

from pathlib import Path

from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings as app_settings

from .repository import LibrarySettingsRepository

SOURCE_SAVED = "saved"
SOURCE_ENV = "env"


def normalize_music_dir(directory: str) -> str:
    """Expand and resolve a music directory path for storage and comparison."""
    return str(Path(directory).expanduser().resolve())


async def get_saved_music_dir(session: AsyncSession) -> str | None:
    return await LibrarySettingsRepository(session=session).get_music_dir()


async def save_music_dir(session: AsyncSession, directory: str) -> str:
    normalized = await run_in_threadpool(normalize_music_dir, directory)
    await LibrarySettingsRepository(session=session).set_music_dir(normalized)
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
        directory = await run_in_threadpool(
            normalize_music_dir, app_settings.MUSIC_DIR
        )
        return directory, SOURCE_ENV
    return None, None


async def resolve_music_dir(session: AsyncSession) -> str | None:
    directory, _source = await resolve_music_dir_with_source(session)
    return directory
