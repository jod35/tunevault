import uuid

import pytest

from src.api.v1.tracks.schemas import TrackCreate
from src.api.v1.tracks.service import _LOAD as TRACK_LOAD
from src.api.v1.tracks.service import TrackService
from src.core.config import settings
from src.lib import audio_formats
from src.lib.audio_formats import AudioProbe

AUDIO_BYTES = b"ID3\x00\x00THIS IS FAKE AUDIO DATA"


@pytest.mark.asyncio
async def test_stream_serves_file(client, session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MUSIC_DIR", str(tmp_path))
    audio = tmp_path / "song.mp3"
    audio.write_bytes(AUDIO_BYTES)

    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="song", file_path=str(audio)).model_dump(), auto_commit=True
    )

    response = await client.get(f"/tracks/{track.id}/stream")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/")
    assert response.content == AUDIO_BYTES


@pytest.mark.asyncio
async def test_stream_supports_range(client, session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MUSIC_DIR", str(tmp_path))
    audio = tmp_path / "song.mp3"
    data = b"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09"
    audio.write_bytes(data)

    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="song", file_path=str(audio)).model_dump(), auto_commit=True
    )

    response = await client.get(
        f"/tracks/{track.id}/stream", headers={"Range": "bytes=0-4"}
    )
    assert response.status_code == 206
    assert response.content == data[:5]


@pytest.mark.asyncio
async def test_stream_missing_file_404(client, session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MUSIC_DIR", str(tmp_path))
    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="ghost", file_path=str(tmp_path / "ghost.mp3")).model_dump(),
        auto_commit=True,
    )

    response = await client.get(f"/tracks/{track.id}/stream")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_stream_rejects_files_outside_music_dir(client, session, tmp_path, monkeypatch):
    music = tmp_path / "music"
    music.mkdir()
    outside = tmp_path / "secret.mp3"
    outside.write_bytes(b"secret")
    monkeypatch.setattr(settings, "MUSIC_DIR", str(music))

    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="leak", file_path=str(outside)).model_dump(),
        auto_commit=True,
    )

    response = await client.get(f"/tracks/{track.id}/stream")
    assert response.status_code == 403
    assert response.content != b"secret"


@pytest.mark.asyncio
async def test_stream_unknown_track_404(client):
    response = await client.get(f"/tracks/{uuid.uuid4()}/stream")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_stream_serves_aac_m4a_directly(
    client, session, tmp_path, monkeypatch
):
    music = tmp_path / "music"
    music.mkdir()
    monkeypatch.setattr(settings, "MUSIC_DIR", str(music))
    audio = music / "song.m4a"
    audio.write_bytes(AUDIO_BYTES)
    monkeypatch.setattr(
        audio_formats,
        "probe_audio",
        lambda path: AudioProbe(
            audio_codec="aac",
            format_names=frozenset({"mp4", "m4a", "mov"}),
            has_audio=True,
        ),
    )

    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="song", file_path=str(audio)).model_dump(), auto_commit=True
    )

    response = await client.get(f"/tracks/{track.id}/stream")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/mp4")
    assert response.content == AUDIO_BYTES
