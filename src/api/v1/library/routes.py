import asyncio
from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, HTTPException, status

from src.config import settings
from src.lib.importer import ImportResult, run_importer

from .schemas import LibraryRefreshRead

router = APIRouter(prefix="/library", tags=["library"])

_refresh_lock = asyncio.Lock()


async def _run_refresh() -> ImportResult:
    directory = Path(settings.MUSIC_DIR)
    if not directory.is_dir():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Music directory not found: {directory}",
        )
    return await run_importer(directory=str(directory))


@router.post("/refresh", response_model=LibraryRefreshRead)
async def refresh_library() -> LibraryRefreshRead:
    """Rescan the music directory and import new, changed, or removed tracks."""
    if _refresh_lock.locked():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A library refresh is already in progress.",
        )
    async with _refresh_lock:
        result = await _run_refresh()
    return LibraryRefreshRead(**asdict(result))
