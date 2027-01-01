from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.v1.library.events import library_event_stream
from src.api.v1.library.serializers import (
    folders_to_read,
    overview_to_read,
    refresh_to_read,
    settings_to_read,
)
from src.api.v1.library.service import LibraryService
from src.api.v1.library.utils import retarget_watcher
from src.db.setup import alchemy

from .schemas import (
    LibraryFolderListing,
    LibraryFolderUpdate,
    LibraryOverview,
    LibraryRefreshRead,
    LibraryRefreshRequest,
    LibrarySettingsRead,
)

router = APIRouter(prefix="/library", tags=["library"])

library_session = alchemy.provide_session()

LibrarySessionDep = Annotated[AsyncSession, Depends(library_session)]


def get_library_service(service_session: LibrarySessionDep) -> LibraryService:
    return LibraryService(service_session)


LibraryServiceDep = Annotated[LibraryService, Depends(get_library_service)]


@router.get("/overview", response_model=LibraryOverview)
async def get_library_overview(service: LibraryServiceDep) -> LibraryOverview:
    """Return the home-page summary: counts, shelves, and genres."""
    return overview_to_read(await service.get_overview())


@router.get("/settings", response_model=LibrarySettingsRead)
async def get_library_settings(
    service: LibraryServiceDep,
) -> LibrarySettingsRead:
    """Return the active music folder and whether it was saved or from env."""
    return settings_to_read(await service.get_settings())


@router.put("/settings", response_model=LibrarySettingsRead)
async def update_library_settings(
    data: LibraryFolderUpdate,
    service: LibraryServiceDep,
    request: Request,
) -> LibrarySettingsRead:
    """Persist a music folder chosen from the web UI."""
    settings = await service.update_settings(data.directory)
    await retarget_watcher(request, settings.music_dir)
    return settings_to_read(settings)


@router.get("/folders", response_model=LibraryFolderListing)
async def list_library_folders(
    service: LibraryServiceDep,
    path: str | None = None,
) -> LibraryFolderListing:
    """List subdirectories available to the folder picker modal."""
    return folders_to_read(await service.list_folders(path))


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
    service: LibraryServiceDep,
    request: Request,
    payload: Annotated[LibraryRefreshRequest | None, Body()] = None,
) -> LibraryRefreshRead:
    """Import new, changed, or removed tracks from the active music folder.

    When ``directory`` is supplied, it is saved as the active folder first.
    Switching to a different folder replaces the library with the contents of
    the new folder.
    """
    directory = payload.directory if payload is not None else None
    data = await service.refresh_library(directory, source="manual")
    if data.watch_directory is not None:
        await retarget_watcher(request, data.watch_directory)
    return refresh_to_read(data)
