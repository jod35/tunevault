"""In-process pub/sub for library-refresh events (SSE).

When a refresh starts or finishes — from the Refresh button or the filesystem
watcher — events are published to every connected subscriber so open browser
tabs can show the sidebar activity icon and reload their views. This is
intentionally just an in-memory bus for the single-process server:
subscribers are ``asyncio.Queue`` objects fed by the ``publish_*`` helpers.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import asdict

from src.lib.importer import ImportResult

LIBRARY_REFRESHED_EVENT = "library-refreshed"
LIBRARY_REFRESH_STARTED_EVENT = "library-refresh-started"
LIBRARY_REFRESH_FAILED_EVENT = "library-refresh-failed"

_subscribers: set[asyncio.Queue] = set()


def new_refresh_id() -> str:
    """Return a fresh refresh identifier shared by its start/finish events."""
    return uuid.uuid4().hex


@asynccontextmanager
async def subscribe() -> AsyncGenerator[asyncio.Queue]:
    """Register a subscriber queue; always unregister on exit."""
    queue: asyncio.Queue = asyncio.Queue(maxsize=16)
    _subscribers.add(queue)
    try:
        yield queue
    finally:
        _subscribers.discard(queue)


def _broadcast(payload: dict) -> None:
    for queue in list(_subscribers):
        try:
            queue.put_nowait(payload)
        except asyncio.QueueFull:
            # Slow consumer: drop the oldest event to make room for the newest.
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                continue
            queue.put_nowait(payload)


def publish_refresh_started(
    *,
    directory: str | None = None,
    source: str = "manual",
    refresh_id: str,
) -> None:
    """Notify subscribers that a library refresh has started."""
    _broadcast(
        {
            "type": LIBRARY_REFRESH_STARTED_EVENT,
            "refresh_id": refresh_id,
            "source": source,
            "directory": directory,
        }
    )


def publish_refresh(
    result: ImportResult,
    *,
    directory: str | None = None,
    source: str = "manual",
    refresh_id: str | None = None,
) -> str:
    """Notify subscribers that the library was just refreshed.

    Returns the event's ``refresh_id`` so the caller that triggered the
    refresh (the originating tab) can ignore its own event.
    """
    refresh_id = refresh_id or new_refresh_id()
    _broadcast(
        {
            "type": LIBRARY_REFRESHED_EVENT,
            "refresh_id": refresh_id,
            "source": source,
            "directory": directory,
            "result": asdict(result),
        }
    )
    return refresh_id


def publish_refresh_failed(
    error: BaseException,
    *,
    directory: str | None = None,
    source: str = "manual",
    refresh_id: str,
) -> None:
    """Notify subscribers that a library refresh failed."""
    _broadcast(
        {
            "type": LIBRARY_REFRESH_FAILED_EVENT,
            "refresh_id": refresh_id,
            "source": source,
            "directory": directory,
            "error": str(error),
        }
    )


async def library_event_stream(
    keepalive_seconds: float = 15.0,
) -> AsyncGenerator[str]:
    """Yield SSE chunks for one connected client."""
    async with subscribe() as queue:
        yield ": connected\n\n"
        while True:
            try:
                payload = await asyncio.wait_for(
                    queue.get(), timeout=keepalive_seconds
                )
            except TimeoutError:
                yield ": keepalive\n\n"
                continue
            yield f"event: {payload['type']}\ndata: {json.dumps(payload)}\n\n"
