import asyncio
from types import SimpleNamespace

import pytest

from src.api.v1.library.refresh import RefreshInProgress
from src.core.config import settings
from src.lib import importer as importer_module
from src.lib import scanner
from src.lib.importer import ImportResult
from src.lib.library_watcher import LibraryWatcher


def test_audio_path_filter_recognizes_extended_formats():
    from src.lib.library_watcher import _is_audio_path

    assert _is_audio_path("/music/song.M4A")
    assert _is_audio_path("/music/song.wma")
    assert _is_audio_path("/music/song.dsf")
    assert not _is_audio_path("/music/song.m3u")
    assert not _is_audio_path("/music/cover.jpg")


def _fake_watcher(tmp_path, callback, **kwargs):
    kwargs.setdefault("debounce_seconds", 0.2)
    kwargs.setdefault("poll_interval_seconds", 0.2)
    kwargs.setdefault("retry_seconds", 0.05)
    return LibraryWatcher(refresh_callback=callback, **kwargs)


@pytest.mark.asyncio
async def test_watcher_imports_new_audio_file_automatically(
    client, config, session_factory, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "MUSIC_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "ARTWORK_DIR", str(tmp_path / "artwork"))
    monkeypatch.setattr(importer_module, "sqlal_config", config)

    def fake_extract(filepath):
        return {
            "artist": "Adele",
            "albumartist": "Adele",
            "album": "25",
            "genres": ["Pop"],
            "title": "Hello",
            "tracknumber": "1",
            "discnumber": "1",
            "release_date": "2015-11-20",
            "duration": 295.0,
            "file_size": 5,
            "filepath": filepath,
        }

    monkeypatch.setattr(scanner, "extract_metadata_from_file", fake_extract)

    watcher = LibraryWatcher(
        session_maker=session_factory,
        debounce_seconds=0.2,
        poll_interval_seconds=0.2,
    )
    await watcher.start(str(tmp_path))
    try:
        (tmp_path / "hello.mp3").write_bytes(b"audio")

        titles = []
        for _ in range(50):
            tracks = (await client.get("/tracks")).json()
            titles = [track["title"] for track in tracks]
            if titles:
                break
            await asyncio.sleep(0.2)
    finally:
        await watcher.stop()

    assert titles == ["Hello"]


@pytest.mark.asyncio
async def test_watcher_debounces_burst_of_changes_into_one_refresh(tmp_path):
    calls = 0

    async def fake_refresh():
        nonlocal calls
        calls += 1
        return ImportResult(tracks_scanned=1)

    watcher = _fake_watcher(tmp_path, fake_refresh)
    await watcher.start(str(tmp_path))
    try:
        for _ in range(5):
            watcher.notify()
            await asyncio.sleep(0.05)
        await asyncio.sleep(1.0)
    finally:
        await watcher.stop()

    assert calls == 1


@pytest.mark.asyncio
async def test_watcher_retries_when_refresh_already_in_progress(tmp_path):
    calls = 0

    async def fake_refresh():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RefreshInProgress("busy")
        return ImportResult(tracks_scanned=1)

    watcher = _fake_watcher(tmp_path, fake_refresh)
    await watcher.start(str(tmp_path))
    try:
        watcher.notify()
        await asyncio.sleep(1.5)
    finally:
        await watcher.stop()

    assert calls == 2


@pytest.mark.asyncio
async def test_watcher_retargets_to_new_directory(tmp_path):
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    dir_a.mkdir()
    dir_b.mkdir()
    calls = 0

    async def fake_refresh():
        nonlocal calls
        calls += 1
        return ImportResult(tracks_scanned=1)

    watcher = _fake_watcher(tmp_path, fake_refresh)
    await watcher.start(str(dir_a))
    try:
        await watcher.retarget(str(dir_b))
        assert watcher.directory == str(dir_b.resolve())

        (dir_b / "song.mp3").write_bytes(b"audio")
        await asyncio.sleep(2.0)
        assert calls == 1

        (dir_a / "other.mp3").write_bytes(b"audio")
        await asyncio.sleep(2.0)
        assert calls == 1
    finally:
        await watcher.stop()


@pytest.mark.asyncio
async def test_watcher_ignores_non_audio_files(tmp_path):
    calls = 0

    async def fake_refresh():
        nonlocal calls
        calls += 1
        return ImportResult()

    watcher = _fake_watcher(tmp_path, fake_refresh)
    await watcher.start(str(tmp_path))
    try:
        (tmp_path / "notes.txt").write_bytes(b"text")
        (tmp_path / "cover.jpg").write_bytes(b"image")
        await asyncio.sleep(2.0)
    finally:
        await watcher.stop()

    assert calls == 0


@pytest.mark.asyncio
async def test_route_retarget_helper_moves_watcher(tmp_path):
    from src.api.v1.library.utils import retarget_watcher

    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    dir_a.mkdir()
    dir_b.mkdir()

    async def fake_refresh():
        return ImportResult()

    watcher = _fake_watcher(tmp_path, fake_refresh)
    await watcher.start(str(dir_a))
    try:
        request = SimpleNamespace(
            app=SimpleNamespace(
                state=SimpleNamespace(library_watcher=watcher)
            )
        )
        await retarget_watcher(request, str(dir_b))
        assert watcher.directory == str(dir_b.resolve())
    finally:
        await watcher.stop()
