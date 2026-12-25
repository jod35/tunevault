import logging
from pathlib import Path

from fastapi import HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.v1.library.refresh import (
    InvalidMusicDirectory,
    resolve_directory,
)
from src.api.v1.library.refresh import (
    run_refresh as shared_run_refresh,
)
from src.api.v1.library.service import resolve_music_dir_with_source
from src.lib.host_fs import allowed_roots, is_allowed
from src.lib.importer import ImportResult
from src.lib.paths import is_within, resolve_path

from .schemas import LibraryFolder, LibrarySettingsRead

logger = logging.getLogger(__name__)


async def active_allowed_roots(session: AsyncSession) -> list[Path] | None:
    active, _source = await resolve_music_dir_with_source(session)
    return await run_in_threadpool(allowed_roots, active)


async def resolve_directory_or_400(
    directory: str, allowed: list[Path] | None = None
) -> Path:
    try:
        return await resolve_directory(directory, allowed)
    except InvalidMusicDirectory as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
        ) from exc


async def retarget_watcher(request: Request, directory: str | None) -> None:
    """Point the background watcher at ``directory`` if one is running."""
    watcher = getattr(request.app.state, "library_watcher", None)
    if watcher is None:
        return
    try:
        await watcher.retarget(directory)
    except Exception:
        logger.warning("Failed to retarget library watcher", exc_info=True)


async def settings_response(
    directory: str | None, source: str | None
) -> LibrarySettingsRead:
    exists = False
    if directory:
        exists = await run_in_threadpool(Path(directory).is_dir)
    return LibrarySettingsRead(
        music_dir=directory,
        source=source,
        exists=exists,
    )


async def run_refresh_request(
    directory: str,
    *,
    allowed: list[Path] | None = None,
    replace: bool = False,
) -> ImportResult:
    root = await resolve_directory_or_400(directory, allowed)
    try:
        return await shared_run_refresh(
            str(root), allowed=allowed, replace=replace
        )
    except InvalidMusicDirectory as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
        ) from exc


def default_folder(
    active: str | None,
    source: str | None,
    allowed: list[Path] | None,
    host_root: Path | None,
) -> Path:
    if active and Path(active).is_dir():
        active_path = resolve_path(active)
        if is_allowed(active_path, allowed) and (
            host_root is None
            or source == "saved"
            or is_within(active_path, host_root)
        ):
            return active_path
    if host_root is not None:
        return host_root
    return Path.home().resolve()


def ensure_folder(current: Path) -> None:
    if not current.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Folder not found: {current}",
        )
    if not current.is_dir():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Not a folder: {current}",
        )


def list_directories(current: Path) -> list[LibraryFolder]:
    try:
        entries = sorted(current.iterdir(), key=lambda entry: entry.name.casefold())
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission denied: {current}",
        ) from exc

    directories: list[LibraryFolder] = []
    for entry in entries:
        if entry.name.startswith("."):
            continue
        try:
            is_dir = entry.is_dir()
        except OSError:
            continue
        if is_dir:
            directories.append(LibraryFolder(name=entry.name, path=str(entry)))
    return directories
