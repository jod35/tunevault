import asyncio
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.v1.library.overview import build_library_overview
from src.api.v1.library.service import (
    normalize_music_dir,
    resolve_music_dir_with_source,
    save_music_dir,
)
from src.db.setup import sqlal_config
from src.lib.importer import ImportResult, run_importer

from .schemas import (
    LibraryFolderListing,
    LibraryFolderRead,
    LibraryFolderUpdate,
    LibraryOverview,
    LibraryRefreshRead,
    LibraryRefreshRequest,
    LibrarySettingsRead,
)

router = APIRouter(prefix="/library", tags=["library"])

_refresh_lock = asyncio.Lock()


async def get_library_session():
    """Yield a database session for library settings and folder selection."""
    session_maker = sqlal_config.create_session_maker()
    async with session_maker() as session:
        yield session


LibrarySessionDep = Annotated[AsyncSession, Depends(get_library_session)]


def _resolve_directory_or_400(directory: str) -> Path:
    raw = directory.strip()
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Music directory cannot be empty.",
        )
    try:
        path = Path(raw).expanduser().resolve()
    except (OSError, RuntimeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid music directory: {raw}",
        ) from exc
    if not path.is_dir():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Music directory not found: {path}",
        )
    return path


def _settings_response(
    directory: str | None, source: str | None
) -> LibrarySettingsRead:
    return LibrarySettingsRead(
        music_dir=directory,
        source=source,
        exists=bool(directory and Path(directory).is_dir()),
    )


async def _run_refresh(directory: str, *, replace: bool = False) -> ImportResult:
    root = _resolve_directory_or_400(directory)
    return await run_importer(directory=str(root), replace=replace)


@router.get("/overview", response_model=LibraryOverview)
async def get_library_overview(session: LibrarySessionDep) -> LibraryOverview:
    """Return the home-page summary: counts, shelves, and top artists/genres."""
    return await build_library_overview(session)


@router.get("/settings", response_model=LibrarySettingsRead)
async def get_library_settings(
    session: LibrarySessionDep,
) -> LibrarySettingsRead:
    """Return the active music folder and whether it was saved or from env."""
    directory, source = await resolve_music_dir_with_source(session)
    return _settings_response(directory, source)


@router.put("/settings", response_model=LibrarySettingsRead)
async def update_library_settings(
    data: LibraryFolderUpdate,
    session: LibrarySessionDep,
) -> LibrarySettingsRead:
    """Persist a music folder chosen from the web UI."""
    path = _resolve_directory_or_400(data.directory)
    saved = await save_music_dir(session, str(path))
    await session.commit()
    return _settings_response(saved, "saved")


@router.get("/folders", response_model=LibraryFolderListing)
async def list_library_folders(
    session: LibrarySessionDep,
    path: str | None = None,
) -> LibraryFolderListing:
    """List subdirectories on the server machine for the folder picker modal."""
    if path is not None and path.strip():
        try:
            current = Path(path).expanduser().resolve()
        except (OSError, RuntimeError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid folder: {path}",
            ) from exc
    else:
        active, _source = await resolve_music_dir_with_source(session)
        if active and Path(active).is_dir():
            current = Path(active)
        else:
            current = Path.home().resolve()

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
    try:
        entries = sorted(current.iterdir(), key=lambda entry: entry.name.casefold())
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission denied: {current}",
        ) from exc

    directories: list[LibraryFolderRead] = []
    for entry in entries:
        if entry.name.startswith("."):
            continue
        try:
            is_dir = entry.is_dir()
        except OSError:
            continue
        if is_dir:
            directories.append(LibraryFolderRead(name=entry.name, path=str(entry)))

    parent = str(current.parent) if current.parent != current else None
    return LibraryFolderListing(
        path=str(current),
        parent=parent,
        directories=directories,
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
        if payload is not None and payload.directory is not None:
            path = _resolve_directory_or_400(payload.directory)
            normalized = normalize_music_dir(str(path))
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
        result = await _run_refresh(directory, replace=replace)
    return LibraryRefreshRead(**asdict(result))
