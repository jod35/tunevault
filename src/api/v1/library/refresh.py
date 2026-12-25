"""Shared library-refresh logic used by both the API and the filesystem watcher.

The refresh button (``POST /library/refresh``) and the background watcher both
end up here so they behave identically: validate the music directory, then run
the importer, all under a single shared lock.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.concurrency import run_in_threadpool

from src.db.setup import sqlal_config
from src.lib.host_fs import allowed_roots, is_allowed
from src.lib.importer import ImportResult, run_importer

from .events import (
    new_refresh_id,
    publish_refresh,
    publish_refresh_failed,
    publish_refresh_started,
)
from .service import resolve_music_dir_with_source

# Shared by the refresh route and the filesystem watcher so a background
# refresh and a manual one never run at the same time.
refresh_lock = asyncio.Lock()

__all__ = [
    "InvalidMusicDirectory",
    "RefreshInProgress",
    "refresh_active_library",
    "refresh_lock",
    "resolve_directory",
    "run_refresh",
]


class RefreshInProgress(Exception):
    """Raised when a refresh is already running (the watcher retries later)."""


class InvalidMusicDirectory(Exception):
    """Raised when a music directory is empty, invalid, or not allowed."""

    def __init__(self, detail: str, status_code: int = 400) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


def _resolve_path(raw: str) -> Path:
    return Path(raw).expanduser().resolve()


async def resolve_directory(directory: str, allowed: list[Path] | None = None) -> Path:
    """Resolve ``directory`` and validate it, raising ``InvalidMusicDirectory``."""
    raw = directory.strip()
    if not raw:
        raise InvalidMusicDirectory("Music directory cannot be empty.")
    try:
        path = await run_in_threadpool(_resolve_path, raw)
    except (OSError, RuntimeError) as exc:
        raise InvalidMusicDirectory(f"Invalid music directory: {raw}") from exc
    if not is_allowed(path, allowed):
        raise InvalidMusicDirectory(
            "Music directory is outside the available folders.",
            status_code=403,
        )
    if not await run_in_threadpool(path.is_dir):
        raise InvalidMusicDirectory(f"Music directory not found: {path}")
    return path


async def run_refresh(
    directory: str,
    *,
    allowed: list[Path] | None = None,
    replace: bool = False,
) -> ImportResult:
    """Validate ``directory`` and import it. The caller holds ``refresh_lock``."""
    root = await resolve_directory(directory, allowed)
    return await run_importer(directory=str(root), replace=replace)


async def refresh_active_library(session_maker=None) -> ImportResult:
    """Refresh the currently configured music folder (used by the watcher).

    Raises ``RefreshInProgress`` if a refresh is already running so the caller
    can retry once it finishes.
    """
    if refresh_lock.locked():
        raise RefreshInProgress("A library refresh is already in progress.")
    maker = session_maker or sqlal_config.create_session_maker()
    async with maker() as session:
        directory, _source = await resolve_music_dir_with_source(session)
    if not directory:
        raise InvalidMusicDirectory(
            "No music folder configured. Choose a folder in Settings."
        )
    allowed = await run_in_threadpool(allowed_roots, directory)
    refresh_id = new_refresh_id()
    async with refresh_lock:
        publish_refresh_started(
            directory=directory, source="watcher", refresh_id=refresh_id
        )
        try:
            result = await run_refresh(directory, allowed=allowed, replace=False)
        except Exception as exc:
            publish_refresh_failed(
                exc, directory=directory, source="watcher", refresh_id=refresh_id
            )
            raise
    publish_refresh(
        result, directory=directory, source="watcher", refresh_id=refresh_id
    )
    return result
