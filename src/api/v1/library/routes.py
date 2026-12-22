import asyncio
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.v1.library.overview import build_library_overview
from src.api.v1.library.service import (
    normalize_music_dir,
    resolve_music_dir_with_source,
    save_music_dir,
)
from src.db.setup import alchemy
from src.lib.host_fs import (
    allowed_roots,
    available_roots,
    configured_host_root,
    is_allowed,
    is_within,
)
from src.lib.importer import ImportResult, run_importer

from .schemas import (
    LibraryFolder,
    LibraryFolderListing,
    LibraryFolderUpdate,
    LibraryOverview,
    LibraryRefreshRead,
    LibraryRefreshRequest,
    LibrarySettingsRead,
)

router = APIRouter(prefix="/library", tags=["library"])

_refresh_lock = asyncio.Lock()


library_session = alchemy.provide_session()

LibrarySessionDep = Annotated[AsyncSession, Depends(library_session)]


async def _active_allowed_roots(session: AsyncSession) -> list[Path] | None:
    active, _source = await resolve_music_dir_with_source(session)
    return await run_in_threadpool(allowed_roots, active)


def _resolve_path(raw: str) -> Path:
    return Path(raw).expanduser().resolve()


async def _resolve_directory_or_400(
    directory: str, allowed: list[Path] | None = None
) -> Path:
    raw = directory.strip()
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Music directory cannot be empty.",
        )
    try:
        path = await run_in_threadpool(_resolve_path, raw)
    except (OSError, RuntimeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid music directory: {raw}",
        ) from exc
    if not is_allowed(path, allowed):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Music directory is outside the available folders.",
        )
    if not await run_in_threadpool(path.is_dir):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Music directory not found: {path}",
        )
    return path


async def _settings_response(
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


async def _run_refresh(
    directory: str,
    *,
    allowed: list[Path] | None = None,
    replace: bool = False,
) -> ImportResult:
    root = await _resolve_directory_or_400(directory, allowed)
    return await run_importer(directory=str(root), replace=replace)


@router.get("/overview", response_model=LibraryOverview)
async def get_library_overview(session: LibrarySessionDep) -> LibraryOverview:
    """Return the home-page summary: counts, shelves, and genres."""
    return await build_library_overview(session)


@router.get("/settings", response_model=LibrarySettingsRead)
async def get_library_settings(
    session: LibrarySessionDep,
) -> LibrarySettingsRead:
    """Return the active music folder and whether it was saved or from env."""
    directory, source = await resolve_music_dir_with_source(session)
    return await _settings_response(directory, source)


@router.put("/settings", response_model=LibrarySettingsRead)
async def update_library_settings(
    data: LibraryFolderUpdate,
    session: LibrarySessionDep,
) -> LibrarySettingsRead:
    """Persist a music folder chosen from the web UI."""
    allowed = await _active_allowed_roots(session)
    path = await _resolve_directory_or_400(data.directory, allowed)
    saved = await save_music_dir(session, str(path))
    await session.commit()
    return await _settings_response(saved, "saved")


def _default_folder(
    active: str | None,
    source: str | None,
    allowed: list[Path] | None,
    host_root: Path | None,
) -> Path:
    if active and Path(active).is_dir():
        active_path = Path(active).expanduser().resolve()
        if is_allowed(active_path, allowed) and (
            host_root is None
            or source == "saved"
            or is_within(active_path, host_root)
        ):
            return active_path
    if host_root is not None:
        return host_root
    return Path.home().resolve()


def _ensure_folder(current: Path) -> None:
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


def _list_directories(current: Path) -> list[LibraryFolder]:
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


@router.get("/folders", response_model=LibraryFolderListing)
async def list_library_folders(
    session: LibrarySessionDep,
    path: str | None = None,
) -> LibraryFolderListing:
    """List subdirectories available to the folder picker modal."""
    active, _source = await resolve_music_dir_with_source(session)
    roots = await run_in_threadpool(available_roots, active)
    allowed = await run_in_threadpool(allowed_roots, active)
    host_root = await run_in_threadpool(configured_host_root)

    if path is not None and path.strip():
        try:
            current = await run_in_threadpool(_resolve_path, path)
        except (OSError, RuntimeError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid folder: {path}",
            ) from exc
        if not is_allowed(current, allowed):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Folder is outside the available folders.",
            )
    else:
        current = await run_in_threadpool(
            _default_folder, active, _source, allowed, host_root
        )

    await run_in_threadpool(_ensure_folder, current)
    directories = await run_in_threadpool(_list_directories, current)

    if allowed is not None and current in allowed:
        parent = None
    else:
        parent = str(current.parent) if current.parent != current else None

    root_entries = (
        [LibraryFolder(name=root.name, path=str(root.path)) for root in roots]
        if roots
        else []
    )
    return LibraryFolderListing(
        path=str(current),
        parent=parent,
        directories=directories,
        roots=root_entries,
    )


@router.post("/refresh", response_model=LibraryRefreshRead)
async def refresh_library(
    session: LibrarySessionDep,
    payload: Annotated[LibraryRefreshRequest | None, Body()] = None,
) -> LibraryRefreshRead:
    """Import new, changed, or removed tracks from the active music folder.

    When ``directory`` is supplied, it is saved as the active folder first.
    Switching to a different folder replaces the library with the contents of
    the new folder.
    """
    if _refresh_lock.locked():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A library refresh is already in progress.",
        )
    async with _refresh_lock:
        allowed = await _active_allowed_roots(session)
        if payload is not None and payload.directory is not None:
            path = await _resolve_directory_or_400(payload.directory, allowed)
            normalized = await run_in_threadpool(normalize_music_dir, str(path))
            previous, _source = await resolve_music_dir_with_source(session)
            saved = await save_music_dir(session, normalized)
            await session.commit()
            directory = saved
            replace = previous is not None and previous != saved
        else:
            directory, _source = await resolve_music_dir_with_source(session)
            if not directory:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=("No music folder configured. Choose a folder in Settings."),
                )
            replace = False
        result = await _run_refresh(directory, allowed=allowed, replace=replace)
    return LibraryRefreshRead(**asdict(result))
