from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.v1.library.events import (
    library_event_stream,
    new_refresh_id,
    publish_refresh,
    publish_refresh_failed,
    publish_refresh_started,
)
from src.api.v1.library.overview import build_library_overview
from src.api.v1.library.refresh import refresh_lock
from src.api.v1.library.service import (
    resolve_music_dir_with_source,
    save_music_dir,
)
from src.db.setup import alchemy
from src.lib.host_fs import (
    allowed_roots,
    available_roots,
    configured_host_root,
    is_allowed,
)
from src.lib.paths import resolve_path

from .schemas import (
    LibraryFolder,
    LibraryFolderListing,
    LibraryFolderUpdate,
    LibraryOverview,
    LibraryRefreshRead,
    LibraryRefreshRequest,
    LibrarySettingsRead,
)
from .utils import (
    active_allowed_roots,
    default_folder,
    ensure_folder,
    list_directories,
    resolve_directory_or_400,
    retarget_watcher,
    run_refresh_request,
    settings_response,
)

router = APIRouter(prefix="/library", tags=["library"])

# Shared with the filesystem watcher; see ``refresh.py``.
_refresh_lock = refresh_lock


library_session = alchemy.provide_session()

LibrarySessionDep = Annotated[AsyncSession, Depends(library_session)]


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
    return await settings_response(directory, source)


@router.put("/settings", response_model=LibrarySettingsRead)
async def update_library_settings(
    data: LibraryFolderUpdate,
    session: LibrarySessionDep,
    request: Request,
) -> LibrarySettingsRead:
    """Persist a music folder chosen from the web UI."""
    allowed = await active_allowed_roots(session)
    path = await resolve_directory_or_400(data.directory, allowed)
    saved = await save_music_dir(session, str(path))
    await session.commit()
    await retarget_watcher(request, saved)
    return await settings_response(saved, "saved")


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
            current = await run_in_threadpool(resolve_path, path)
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
            default_folder, active, _source, allowed, host_root
        )

    await run_in_threadpool(ensure_folder, current)
    directories = await run_in_threadpool(list_directories, current)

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


@router.get("/events")
async def library_events() -> StreamingResponse:
    """Stream library-refreshed events so open tabs live-update (SSE)."""
    return StreamingResponse(
        library_event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/refresh", response_model=LibraryRefreshRead)
async def refresh_library(
    session: LibrarySessionDep,
    request: Request,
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
    watch_directory: str | None = None
    async with _refresh_lock:
        allowed = await active_allowed_roots(session)
        if payload is not None and payload.directory is not None:
            path = await resolve_directory_or_400(payload.directory, allowed)
            normalized = str(await run_in_threadpool(resolve_path, path))
            previous, _source = await resolve_music_dir_with_source(session)
            saved = await save_music_dir(session, normalized)
            await session.commit()
            directory = saved
            watch_directory = saved
            replace = previous is not None and previous != saved
        else:
            directory, _source = await resolve_music_dir_with_source(session)
            if not directory:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=("No music folder configured. Choose a folder in Settings."),
                )
            replace = False
        refresh_id = new_refresh_id()
        publish_refresh_started(
            directory=directory, source="manual", refresh_id=refresh_id
        )
        try:
            result = await run_refresh_request(
                directory, allowed=allowed, replace=replace
            )
        except Exception as exc:
            publish_refresh_failed(
                exc, directory=directory, source="manual", refresh_id=refresh_id
            )
            raise
    if watch_directory is not None:
        await retarget_watcher(request, watch_directory)
    publish_refresh(
        result, directory=directory, source="manual", refresh_id=refresh_id
    )
    return LibraryRefreshRead(**asdict(result), refresh_id=refresh_id)
