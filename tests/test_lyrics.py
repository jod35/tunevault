import uuid

import pytest

from src.api.v1.tracks.schemas import TrackCreate
from src.api.v1.tracks.service import _LOAD as TRACK_LOAD
from src.api.v1.tracks.service import TrackService
from src.core.config import settings
from src.lib.lyrics import _extract_id3, _extract_vorbis, extract_lyrics


class _FakeTags(dict):
    """Minimal stand-in for a mutagen tag object."""


def _fake_audio(tags, id3=False):
    class _FakeTags(dict):
        __module__ = "mutagen.id3" if id3 else "tests.test_lyrics"

    fake_tags = _FakeTags(tags)

    class _FakeAudio:
        def __init__(self, tags):
            self.tags = tags

    return _FakeAudio(fake_tags)


class TestExtract:
    def test_id3_uslt_preferred(self):
        from mutagen.id3 import SYLT, USLT

        tags = _FakeTags()
        tags["USLT::eng"] = USLT(encoding=3, lang="eng", desc="", text="Line one\nLine two")
        tags["SYLT::eng"] = SYLT(
            encoding=3, lang="eng", desc="", format=2, type=1,
            text=[("hi", 1000)],
        )

        text, synced = _extract_id3(tags)
        assert text == "Line one\nLine two"
        assert synced is False

    def test_id3_sylt_fallback(self):
        from mutagen.id3 import SYLT

        tags = _FakeTags()
        tags["SYLT::eng"] = SYLT(
            encoding=3, lang="eng", desc="", format=2, type=1,
            text=[("hi", 1000), ("there", 2000)],
        )

        text, synced = _extract_id3(tags)
        assert text == "hi\nthere"
        assert synced is True

    def test_id3_uses_first_nonempty_uslt(self):
        from mutagen.id3 import USLT

        tags = _FakeTags()
        tags["USLT::eng"] = USLT(encoding=3, lang="eng", desc="", text="")
        tags["USLT:desc:eng"] = USLT(encoding=3, lang="eng", desc="desc", text="Real lyrics")

        text, synced = _extract_id3(tags)
        assert text == "Real lyrics"
        assert synced is False

    def test_vorbis_lyrics(self):
        tags = _FakeTags(lyrics=["One\nTwo\r\n", "ignored"])
        text, synced = _extract_vorbis(tags)
        assert text == "One\nTwo"
        assert synced is False

    def test_vorbis_synced_flag(self):
        tags = _FakeTags(syncedlyrics=["line"])
        text, synced = _extract_vorbis(tags)
        assert text == "line"
        assert synced is True

    def test_vorbis_prefers_lyrics(self):
        tags = _FakeTags(lyrics=["plain"], unsyncedlyrics=["unsynced"], syncedlyrics=["synced"])
        text, synced = _extract_vorbis(tags)
        assert text == "plain"
        assert synced is False

    def test_returns_none_when_empty(self, monkeypatch):
        monkeypatch.setattr(
            "src.lib.lyrics.File", lambda *a, **k: _fake_audio(_FakeTags())
        )
        assert extract_lyrics("/tmp/none.mp3") == (None, False)

    def test_dispatches_id3(self, monkeypatch):
        from mutagen.id3 import USLT

        tags = _FakeTags()
        tags["USLT::eng"] = USLT(encoding=3, lang="eng", desc="", text="Hello")
        monkeypatch.setattr(
            "src.lib.lyrics.File", lambda *a, **k: _fake_audio(tags, id3=True)
        )
        assert extract_lyrics("/tmp/a.mp3") == ("Hello", False)

    def test_dispatches_vorbis(self, monkeypatch):
        tags = _FakeTags(lyrics=["Vorbis lyrics"])
        monkeypatch.setattr("src.lib.lyrics.File", lambda *a, **k: _fake_audio(tags))
        assert extract_lyrics("/tmp/a.flac") == ("Vorbis lyrics", False)


@pytest.mark.asyncio
async def test_lyrics_endpoint(client, session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MUSIC_DIR", str(tmp_path))
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"ID3\x00\x00FAKE")

    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="song", file_path=str(audio)).model_dump(), auto_commit=True
    )

    monkeypatch.setattr(
        "src.api.v1.tracks.routes.extract_lyrics",
        lambda p: ("The lyrics body", False),
    )

    response = await client.get(f"/tracks/{track.id}/lyrics")
    assert response.status_code == 200
    assert response.json() == {"lyrics": "The lyrics body", "synced": False}


@pytest.mark.asyncio
async def test_lyrics_404_no_lyrics(client, session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MUSIC_DIR", str(tmp_path))
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"ID3\x00\x00FAKE")

    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="song", file_path=str(audio)).model_dump(), auto_commit=True
    )

    monkeypatch.setattr(
        "src.api.v1.tracks.routes.extract_lyrics", lambda p: (None, False)
    )

    response = await client.get(f"/tracks/{track.id}/lyrics")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_lyrics_404_missing_file(client, session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MUSIC_DIR", str(tmp_path))
    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="song", file_path=str(tmp_path / "missing.mp3")).model_dump(),
        auto_commit=True,
    )

    response = await client.get(f"/tracks/{track.id}/lyrics")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_lyrics_403_outside_music_dir(client, session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MUSIC_DIR", str(tmp_path))
    outside = tmp_path.parent / "outside.mp3"
    outside.write_bytes(b"FAKE")

    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="song", file_path=str(outside)).model_dump(),
        auto_commit=True,
    )

    response = await client.get(f"/tracks/{track.id}/lyrics")
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_lyrics_404_unknown_track(client):
    response = await client.get(f"/tracks/{uuid.uuid4()}/lyrics")
    assert response.status_code == 404
