import asyncio
import json

import pytest

from src.api.v1.library import events as library_events
from src.api.v1.library.events import (
    library_event_stream,
    new_refresh_id,
    publish_refresh,
    publish_refresh_failed,
    publish_refresh_started,
    subscribe,
)
from src.lib.importer import ImportResult


@pytest.mark.asyncio
async def test_publish_refresh_notifies_subscribers():
    async with subscribe() as queue:
        refresh_id = publish_refresh(
            ImportResult(tracks_scanned=3, tracks_created=1),
            directory="/music",
            source="watcher",
        )

        payload = await asyncio.wait_for(queue.get(), timeout=1)

    assert payload["type"] == "library-refreshed"
    assert payload["refresh_id"] == refresh_id
    assert payload["source"] == "watcher"
    assert payload["directory"] == "/music"
    assert payload["result"]["tracks_scanned"] == 3
    assert payload["result"]["tracks_created"] == 1


@pytest.mark.asyncio
async def test_unsubscribed_queue_stops_receiving_events():
    async with subscribe() as first, subscribe() as second:
        publish_refresh(ImportResult(tracks_scanned=1))
        assert (await asyncio.wait_for(first.get(), timeout=1))["result"][
            "tracks_scanned"
        ] == 1
        assert (await asyncio.wait_for(second.get(), timeout=1))["result"][
            "tracks_scanned"
        ] == 1

    # ``first``/``second`` queues are unregistered after the context exits.
    assert not library_events._subscribers


@pytest.mark.asyncio
async def test_event_stream_yields_connected_then_event():
    stream = library_event_stream(keepalive_seconds=5)
    try:
        first = await asyncio.wait_for(anext(stream), timeout=1)
        assert first == ": connected\n\n"

        refresh_id = publish_refresh(
            ImportResult(tracks_scanned=2), source="watcher"
        )

        chunk = await asyncio.wait_for(anext(stream), timeout=1)
        assert chunk.startswith("event: library-refreshed\n")
        data_line = chunk.splitlines()[1]
        assert data_line.startswith("data: ")
        payload = json.loads(data_line.removeprefix("data: "))
        assert payload["refresh_id"] == refresh_id
        assert payload["result"]["tracks_scanned"] == 2
    finally:
        await stream.aclose()

    assert not library_events._subscribers


@pytest.mark.asyncio
async def test_manual_refresh_returns_refresh_id_and_publishes_event(
    client, tmp_path, monkeypatch
):
    from src.api.v1.library import service as library_service
    from src.core.config import settings

    async def fake_run_refresh(directory, *, allowed=None, replace=False):
        return ImportResult(tracks_scanned=1, tracks_created=1)

    monkeypatch.setattr(settings, "MUSIC_DIR", str(tmp_path))
    monkeypatch.setattr(library_service, "run_refresh_request", fake_run_refresh)

    async with subscribe() as queue:
        response = await client.post("/library/refresh")
        assert response.status_code == 200
        body = response.json()
        assert body["refresh_id"]

        started = await asyncio.wait_for(queue.get(), timeout=1)
        payload = await asyncio.wait_for(queue.get(), timeout=1)

    assert started["type"] == "library-refresh-started"
    assert started["refresh_id"] == body["refresh_id"]
    assert started["source"] == "manual"
    assert payload["type"] == "library-refreshed"
    assert payload["refresh_id"] == body["refresh_id"]
    assert payload["source"] == "manual"
    assert payload["directory"] == str(tmp_path.resolve())
    assert payload["result"]["tracks_created"] == 1


@pytest.mark.asyncio
async def test_event_stream_formats_started_and_failed_events():
    stream = library_event_stream(keepalive_seconds=5)
    try:
        await asyncio.wait_for(anext(stream), timeout=1)

        refresh_id = new_refresh_id()
        publish_refresh_started(
            directory="/music", source="watcher", refresh_id=refresh_id
        )
        started_chunk = await asyncio.wait_for(anext(stream), timeout=1)
        assert started_chunk.startswith("event: library-refresh-started\n")
        started_payload = json.loads(
            started_chunk.splitlines()[1].removeprefix("data: ")
        )
        assert started_payload == {
            "type": "library-refresh-started",
            "refresh_id": refresh_id,
            "source": "watcher",
            "directory": "/music",
        }

        publish_refresh_failed(
            RuntimeError("boom"),
            directory="/music",
            source="watcher",
            refresh_id=refresh_id,
        )
        failed_chunk = await asyncio.wait_for(anext(stream), timeout=1)
        assert failed_chunk.startswith("event: library-refresh-failed\n")
        failed_payload = json.loads(
            failed_chunk.splitlines()[1].removeprefix("data: ")
        )
        assert failed_payload["refresh_id"] == refresh_id
        assert failed_payload["error"] == "boom"
    finally:
        await stream.aclose()

    assert not library_events._subscribers


@pytest.mark.asyncio
async def test_failed_manual_refresh_publishes_started_and_failed(
    client, tmp_path, monkeypatch
):
    from src.api.v1.library import service as library_service
    from src.core.config import settings

    async def failing_refresh(directory, *, allowed=None, replace=False):
        raise RuntimeError("import exploded")

    monkeypatch.setattr(settings, "MUSIC_DIR", str(tmp_path))
    monkeypatch.setattr(library_service, "run_refresh_request", failing_refresh)

    async with subscribe() as queue:
        with pytest.raises(RuntimeError, match="import exploded"):
            await client.post("/library/refresh")

        started = await asyncio.wait_for(queue.get(), timeout=1)
        failed = await asyncio.wait_for(queue.get(), timeout=1)

    assert started["type"] == "library-refresh-started"
    assert failed["type"] == "library-refresh-failed"
    assert failed["refresh_id"] == started["refresh_id"]
    assert failed["source"] == "manual"
    assert failed["directory"] == str(tmp_path.resolve())
    assert failed["error"] == "import exploded"
