import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.api.v1.tracks.schemas import TrackCreate
from src.api.v1.tracks.service import _LOAD as TRACK_LOAD
from src.api.v1.tracks.service import TrackService
from src.core.config import settings
from src.lib import transcoding
from src.lib.transcoding import (
    PlaybackUnavailableError,
    TranscodeError,
    prune_cached_transcodes,
    remove_cached_transcodes,
    resolve_playback,
)

TRACK_ID = "11111111-1111-1111-1111-111111111111"
OTHER_TRACK_ID = "22222222-2222-2222-2222-222222222222"
FINGERPRINT = "0123456789abcdef"
OTHER_FINGERPRINT = "fedcba9876543210"


def _fake_ffmpeg(monkeypatch, *, output=b"transcoded audio", returncode=0):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if returncode == 0:
            Path(command[-1]).write_bytes(output)
        return SimpleNamespace(returncode=returncode, stderr="ffmpeg failed")

    monkeypatch.setattr(transcoding, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(transcoding.shutil, "which", lambda name: "/usr/bin/ffmpeg")
    monkeypatch.setattr(transcoding.subprocess, "run", fake_run)
    return calls


def _wma_source(tmp_path):
    source = tmp_path / "song.wma"
    source.write_bytes(b"source audio")
    return source


def test_transcodes_to_cached_aac_m4a_and_reuses_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_DIR", str(tmp_path / "cache"))
    source = _wma_source(tmp_path)
    calls = _fake_ffmpeg(monkeypatch)

    first = resolve_playback(TRACK_ID, source)
    second = resolve_playback(TRACK_ID, source)

    assert first.transcoded is True
    assert first.media_type == "audio/mp4"
    assert first.path == second.path
    assert first.path.suffix == ".m4a"
    assert first.path.read_bytes() == b"transcoded audio"
    assert len(calls) == 1

    command = calls[0]
    assert command[0] == "/usr/bin/ffmpeg"
    assert command[command.index("-i") + 1] == str(source)
    assert command[command.index("-c:a") + 1] == "aac"
    assert command[command.index("-map") + 1] == "0:a:0"
    assert command[command.index("-ac") + 1] == "2"
    assert "+faststart" in command
    assert command[-1].endswith(".part")
    assert not command[-1].endswith(".m4a")


def test_cache_invalidates_and_removes_old_version_when_source_changes(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_DIR", str(tmp_path / "cache"))
    source = _wma_source(tmp_path)
    _fake_ffmpeg(monkeypatch)

    first = resolve_playback(TRACK_ID, source)
    source.write_bytes(b"changed source audio")
    stat = source.stat()
    os.utime(source, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    second = resolve_playback(TRACK_ID, source)

    assert second.path != first.path
    assert second.path.is_file()
    assert not first.path.exists()


def test_concurrent_requests_share_one_transcode(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_DIR", str(tmp_path / "cache"))
    source = _wma_source(tmp_path)
    started = threading.Event()
    release = threading.Event()
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        started.set()
        release.wait(timeout=3)
        Path(command[-1]).write_bytes(b"result")
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(transcoding, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(transcoding.shutil, "which", lambda name: "/usr/bin/ffmpeg")
    monkeypatch.setattr(transcoding.subprocess, "run", fake_run)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(resolve_playback, TRACK_ID, source)
        assert started.wait(timeout=2)
        second = pool.submit(resolve_playback, TRACK_ID, source)
        time.sleep(0.05)
        release.set()
        results = [first.result(timeout=3), second.result(timeout=3)]

    assert results[0].path == results[1].path
    assert len(calls) == 1


def test_missing_ffmpeg_raises_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_DIR", str(tmp_path / "cache"))
    source = _wma_source(tmp_path)
    monkeypatch.setattr(transcoding, "ffmpeg_available", lambda: False)
    with pytest.raises(PlaybackUnavailableError):
        resolve_playback(TRACK_ID, source)


def test_missing_ffmpeg_falls_back_to_direct_ogg_playback(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(transcoding, "ffmpeg_available", lambda: False)
    for filename in ("song.ogg", "song.oga", "song.opus"):
        source = tmp_path / filename
        source.write_bytes(b"ogg audio")
        playback = resolve_playback(TRACK_ID, source)
        assert playback.path == source
        assert playback.media_type == "audio/ogg"
        assert playback.transcoded is False


def test_ffmpeg_failure_raises_transcode_error_and_leaves_no_file(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_DIR", str(tmp_path / "cache"))
    source = _wma_source(tmp_path)
    _fake_ffmpeg(monkeypatch, returncode=1)

    with pytest.raises(TranscodeError):
        resolve_playback(TRACK_ID, source)

    cache = tmp_path / "cache"
    assert list(cache.iterdir()) == []


def test_cache_size_limit_evicts_oldest_derivative(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_DIR", str(cache))
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_MAX_BYTES", 15)
    _fake_ffmpeg(monkeypatch, output=b"0123456789")

    first_source = _wma_source(tmp_path)
    second_source = tmp_path / "other.wma"
    second_source.write_bytes(b"other source audio")

    first = resolve_playback(TRACK_ID, first_source)
    os.utime(first.path, (1, 1))
    second = resolve_playback(OTHER_TRACK_ID, second_source)

    assert second.path.is_file()
    assert not first.path.exists()


def test_cache_cleanup_and_eviction_ignore_in_progress_temp_files(
    tmp_path, monkeypatch
):
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_DIR", str(cache))
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_MAX_BYTES", 15)
    _fake_ffmpeg(monkeypatch, output=b"0123456789")

    temp = cache / f".{TRACK_ID}-{FINGERPRINT}.m4a.{'a' * 32}.part"
    temp.write_bytes(b"x" * 100)

    source = _wma_source(tmp_path)
    playback = resolve_playback(TRACK_ID, source)
    assert playback.path.is_file()
    assert temp.exists()

    remove_cached_transcodes(TRACK_ID)
    assert temp.exists()

    playback = resolve_playback(TRACK_ID, source)
    prune_cached_transcodes({OTHER_TRACK_ID})
    assert not playback.path.exists()
    assert temp.exists()


def test_cache_cleanup_helpers(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_DIR", str(cache))
    track_cache = cache / f"{TRACK_ID}-{FINGERPRINT}.m4a"
    other_cache = cache / f"{OTHER_TRACK_ID}-{OTHER_FINGERPRINT}.m4a"
    track_cache.write_bytes(b"one")
    other_cache.write_bytes(b"two")

    remove_cached_transcodes(TRACK_ID)
    assert not track_cache.exists()
    assert other_cache.exists()

    prune_cached_transcodes({TRACK_ID})
    assert list(cache.glob("*.m4a")) == []

    track_cache.write_bytes(b"one")
    prune_cached_transcodes({TRACK_ID})
    assert track_cache.exists()

    prune_cached_transcodes(set())
    assert list(cache.glob("*.m4a")) == []


def test_resolve_playback_handles_stat_race_on_cached_target(
    tmp_path, monkeypatch
):
    cache = tmp_path / "cache"
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_DIR", str(cache))
    source = _wma_source(tmp_path)
    _fake_ffmpeg(monkeypatch, output=b"transcoded audio")
    target = transcoding._cache_target(TRACK_ID, source)
    target.write_bytes(b"stale")

    original_is_file = Path.is_file
    original_stat = Path.stat

    def fake_is_file(path, *args, **kwargs):
        if path == target:
            return True
        return original_is_file(path, *args, **kwargs)

    def fake_stat(path, *args, **kwargs):
        if path == target:
            raise OSError("file disappeared")
        return original_stat(path, *args, **kwargs)

    monkeypatch.setattr(Path, "is_file", fake_is_file)
    monkeypatch.setattr(Path, "stat", fake_stat)

    playback = resolve_playback(TRACK_ID, source)

    assert playback.path == target
    assert target.read_bytes() == b"transcoded audio"


@pytest.mark.asyncio
async def test_stream_endpoint_serves_transcoded_file_and_range(
    client, session, tmp_path, monkeypatch
):
    music = tmp_path / "music"
    music.mkdir()
    monkeypatch.setattr(settings, "MUSIC_DIR", str(music))
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_DIR", str(tmp_path / "cache"))
    source = music / "song.wma"
    source.write_bytes(b"source")
    _fake_ffmpeg(monkeypatch, output=b"0123456789")

    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="song", file_path=str(source)).model_dump(),
        auto_commit=True,
    )

    response = await client.get(f"/tracks/{track.id}/stream")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/mp4")
    assert response.content == b"0123456789"

    ranged = await client.get(
        f"/tracks/{track.id}/stream", headers={"Range": "bytes=2-5"}
    )
    assert ranged.status_code == 206
    assert ranged.content == b"2345"


@pytest.mark.asyncio
async def test_stream_endpoint_reports_missing_ffmpeg(
    client, session, tmp_path, monkeypatch
):
    music = tmp_path / "music"
    music.mkdir()
    monkeypatch.setattr(settings, "MUSIC_DIR", str(music))
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_DIR", str(tmp_path / "cache"))
    source = music / "song.wma"
    source.write_bytes(b"source")
    monkeypatch.setattr(transcoding, "ffmpeg_available", lambda: False)

    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="song", file_path=str(source)).model_dump(),
        auto_commit=True,
    )

    response = await client.get(f"/tracks/{track.id}/stream")
    assert response.status_code == 503
    assert "ffmpeg" in response.json()["detail"]


@pytest.mark.asyncio
async def test_stream_endpoint_serves_ogg_when_ffmpeg_is_missing(
    client, session, tmp_path, monkeypatch
):
    music = tmp_path / "music"
    music.mkdir()
    monkeypatch.setattr(settings, "MUSIC_DIR", str(music))
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_DIR", str(tmp_path / "cache"))
    source = music / "song.ogg"
    source.write_bytes(b"ogg source")
    monkeypatch.setattr(transcoding, "ffmpeg_available", lambda: False)

    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="song", file_path=str(source)).model_dump(),
        auto_commit=True,
    )

    response = await client.get(f"/tracks/{track.id}/stream")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/ogg")
    assert response.content == b"ogg source"


@pytest.mark.asyncio
async def test_stream_endpoint_reports_transcode_failure(
    client, session, tmp_path, monkeypatch
):
    music = tmp_path / "music"
    music.mkdir()
    monkeypatch.setattr(settings, "MUSIC_DIR", str(music))
    monkeypatch.setattr(settings, "TRANSCODE_CACHE_DIR", str(tmp_path / "cache"))
    source = music / "song.wma"
    source.write_bytes(b"source")
    _fake_ffmpeg(monkeypatch, returncode=1)

    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="song", file_path=str(source)).model_dump(),
        auto_commit=True,
    )

    response = await client.get(f"/tracks/{track.id}/stream")
    assert response.status_code == 422
    assert "could not be prepared" in response.json()["detail"]
