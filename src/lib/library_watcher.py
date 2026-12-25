"""Watch the music directory and refresh the library when audio files change.

Uses watchdog's ``PollingObserver`` (a periodic directory snapshot comparison,
not OS events) so changes are detected reliably even through Docker bind
mounts on macOS/Windows, where inotify/FSEvents events from the host often
never reach the container.

Events are debounced: a burst of filesystem changes (e.g. copying an album)
collapses into a single refresh once things go quiet for
``debounce_seconds``. The refresh itself is the same shared logic the
``POST /library/refresh`` endpoint uses.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi.concurrency import run_in_threadpool
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers.polling import PollingObserver

from src.api.v1.library.refresh import (
    InvalidMusicDirectory,
    RefreshInProgress,
    refresh_active_library,
)
from src.lib.importer import ImportResult
from src.lib.paths import resolve_path
from src.lib.scanner import AUDIO_EXTENSIONS

logger = logging.getLogger(__name__)

RefreshCallback = Callable[[], Awaitable[ImportResult]]


def _is_audio_path(path: str) -> bool:
    return Path(path).suffix.lower() in AUDIO_EXTENSIONS


class _AudioFileHandler(FileSystemEventHandler):
    """Forward relevant watchdog events to the watcher (observer thread)."""

    def __init__(self, watcher: LibraryWatcher) -> None:
        self._watcher = watcher

    def on_any_event(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        paths = [event.src_path]
        dest = getattr(event, "dest_path", None)
        if dest:
            paths.append(dest)
        if any(_is_audio_path(path) for path in paths):
            self._watcher._signal_from_thread()


class LibraryWatcher:
    """Background watcher: debounced audio-file changes -> library refresh."""

    def __init__(
        self,
        *,
        session_maker=None,
        debounce_seconds: float = 2.0,
        poll_interval_seconds: float = 1.0,
        retry_seconds: float = 2.0,
        max_retries: int = 30,
        refresh_callback: RefreshCallback | None = None,
    ) -> None:
        self._session_maker = session_maker
        self._debounce_seconds = debounce_seconds
        self._poll_interval = poll_interval_seconds
        self._retry_seconds = retry_seconds
        self._max_retries = max_retries
        self._refresh_callback = refresh_callback

        self.directory: str | None = None
        self._observer: PollingObserver | None = None
        self._queue: asyncio.Queue | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._task: asyncio.Task | None = None
        self._stopped = True

    # -- lifecycle ---------------------------------------------------------

    async def start(self, directory: str | Path | None = None) -> None:
        """Start watching ``directory`` (resolves the active folder if None)."""
        if self._task is not None and not self._task.done():
            await self.retarget(directory)
            return
        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue()
        self._stopped = False
        if directory is None:
            directory = await self._resolve_active_directory()
        await self._start_observer(directory)
        self._task = asyncio.create_task(self._run())
        logger.info("Library watcher started for %s", self.directory)

    async def stop(self) -> None:
        """Stop the observer and the background task."""
        self._stopped = True
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        await self._stop_observer()
        self.directory = None

    async def retarget(self, directory: str | Path | None) -> None:
        """Switch watching to ``directory`` (or stop watching if None)."""
        if directory is not None:
            directory = str(resolve_path(directory))
        if self._stopped or self._task is None:
            # Not started yet; just remember the folder for a later start is
            # unnecessary -- start() resolves the configured folder itself.
            logger.debug("Watcher retarget ignored before start: %s", directory)
            return
        if directory == self.directory:
            return
        await self._stop_observer()
        await self._start_observer(directory)
        logger.info("Library watcher now watching %s", self.directory)

    # -- observer management ------------------------------------------------

    async def _resolve_active_directory(self) -> str | None:
        from src.api.v1.library.service import resolve_music_dir_with_source
        from src.db.setup import sqlal_config

        maker = self._session_maker or sqlal_config.create_session_maker()
        async with maker() as session:
            directory, _source = await resolve_music_dir_with_source(session)
        return directory

    async def _start_observer(self, directory: str | Path | None) -> None:
        await self._stop_observer()
        self.directory = None
        if not directory:
            return
        path = str(resolve_path(directory))
        if not await run_in_threadpool(Path(path).is_dir):
            logger.warning("Library watcher: %s is not a directory", path)
            return
        observer = PollingObserver(timeout=self._poll_interval)
        observer.schedule(_AudioFileHandler(self), path, recursive=True)
        await run_in_threadpool(observer.start)
        self._observer = observer
        self.directory = path

    async def _stop_observer(self) -> None:
        observer, self._observer = self._observer, None
        if observer is None:
            return

        def _shutdown() -> None:
            observer.stop()
            observer.join(timeout=5)

        await run_in_threadpool(_shutdown)

    # -- event plumbing ------------------------------------------------------

    def _signal_from_thread(self) -> None:
        """Called from the observer thread; hand off to the event loop."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(self._enqueue)
        except RuntimeError:
            logger.debug("Library watcher signal dropped (loop closed)")

    def _enqueue(self) -> None:
        if self._queue is not None and not self._stopped:
            self._queue.put_nowait(True)

    def notify(self) -> None:
        """Signal a pending refresh (used by tests)."""
        self._enqueue()

    # -- background loop ------------------------------------------------------

    async def _run(self) -> None:
        assert self._queue is not None
        while not self._stopped:
            await self._queue.get()
            # Debounce: wait for a quiet period, resetting the timer whenever
            # another change arrives (e.g. while a copy is in progress).
            while True:
                try:
                    await asyncio.wait_for(
                        self._queue.get(), timeout=self._debounce_seconds
                    )
                except TimeoutError:
                    break
                except asyncio.CancelledError:
                    return
            await self._refresh_with_retries()

    async def _refresh_with_retries(self) -> None:
        for attempt in range(1, self._max_retries + 1):
            try:
                if self._refresh_callback is not None:
                    result = await self._refresh_callback()
                else:
                    result = await refresh_active_library(self._session_maker)
            except RefreshInProgress:
                if attempt >= self._max_retries:
                    logger.warning(
                        "Library watcher gave up: refresh still in progress"
                    )
                    return
                logger.info(
                    "Library watcher: refresh already in progress, retrying"
                )
                await asyncio.sleep(self._retry_seconds)
                continue
            except InvalidMusicDirectory as exc:
                logger.warning("Library watcher skipped refresh: %s", exc.detail)
                return
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("Library watcher refresh failed", exc_info=True)
                return
            logger.info(
                "Library watcher refreshed library: %s tracks created, "
                "%s updated, %s deleted",
                result.tracks_created,
                result.tracks_updated,
                result.tracks_deleted,
            )
            return
