import asyncio

import pytest

from src.core.config import settings
from src.lib import importer as importer_module
from src.lib import scanner
from src.lib.importer import ImportResult


@pytest.mark.asyncio
async def test_refresh_imports_tracks_from_music_directory(
    client, config, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "MUSIC_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "ARTWORK_DIR", str(tmp_path / "artwork"))
    monkeypatch.setattr(importer_module, "sqlal_config", config)

    song = tmp_path / "hello.mp3"
    song.write_bytes(b"audio")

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

    response = await client.post("/library/refresh")
    assert response.status_code == 200
    result = response.json()
    assert result["tracks_scanned"] == 1
    assert result["tracks_created"] == 1
    assert result["tracks_updated"] == 0
    assert result["albums_created"] == 1
    assert result["artists_created"] == 1
    assert result["genres_created"] == 1

    tracks_response = await client.get("/tracks")
    assert tracks_response.status_code == 200
    tracks = tracks_response.json()
    assert [track["title"] for track in tracks] == ["Hello"]
    assert tracks[0]["album"]["title"] == "25"

    # Refreshing again is idempotent and reports the existing track as updated.
    second = await client.post("/library/refresh")
    assert second.status_code == 200
    assert second.json()["tracks_created"] == 0
    assert second.json()["tracks_updated"] == 1


@pytest.mark.asyncio
async def test_refresh_rejects_missing_music_directory(client, tmp_path, monkeypatch):
    missing = tmp_path / "missing"
    monkeypatch.setattr(settings, "MUSIC_DIR", str(missing))

    response = await client.post("/library/refresh")

    assert response.status_code == 400
    assert "Music directory not found" in response.json()["detail"]


@pytest.mark.asyncio
async def test_refresh_conflicts_while_one_is_already_running(
    client, tmp_path, monkeypatch
):
    from src.api.v1.library import service as library_service

    started = asyncio.Event()
    release = asyncio.Event()

    async def slow_refresh(directory, *, allowed=None, replace=False):
        started.set()
        await release.wait()
        return ImportResult(tracks_scanned=1)

    monkeypatch.setattr(settings, "MUSIC_DIR", str(tmp_path))
    monkeypatch.setattr(library_service, "run_refresh_request", slow_refresh)

    first_task = asyncio.create_task(client.post("/library/refresh"))
    try:
        await asyncio.wait_for(started.wait(), timeout=1)
        second = await client.post("/library/refresh")
        assert second.status_code == 409
        assert "already in progress" in second.json()["detail"]
    finally:
        release.set()
        first = await first_task

    assert first.status_code == 200
    assert first.json()["tracks_scanned"] == 1
