import logging

from fastapi import Request

logger = logging.getLogger(__name__)


async def retarget_watcher(request: Request, directory: str | None) -> None:
    """Point the background watcher at ``directory`` if one is running."""
    watcher = getattr(request.app.state, "library_watcher", None)
    if watcher is None:
        return
    try:
        await watcher.retarget(directory)
    except Exception:
        logger.warning("Failed to retarget library watcher", exc_info=True)
