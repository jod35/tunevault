import uuid

import pytest

from src.api.v1 import Artist, Track, TrackArtist
from src.api.v1.tracks.schemas import TrackCreate
from src.api.v1.tracks.service import _LOAD as TRACK_LOAD
from src.api.v1.tracks.service import TrackService
from src.core.config import settings
from src.lib import lrclib
from src.lib.lrclib import fetch_synced_lyrics
from src.lib.lyrics import (
    LyricLine,
    Lyrics,
    _extract_id3,
    _extract_vorbis,
    _parse_lrc,
    extract_lyrics,
)


class _FakeTags(dict):
    """Minimal stand-in for a mutagen tag object."""


def _fake_audio(tags):
    class _FakeAudio:
        def __init__(self, tags):
            self.tags = tags

    return _FakeAudio(tags)


class TestExtract:
    def test_id3_uslt_plain(self):
        from mutagen.id3 import USLT

        tags = _FakeTags()
        tags["USLT::eng"] = USLT(
            encoding=3, lang="eng", desc="", text="Line one\nLine two"
        )

        result = _extract_id3(tags)
        assert result == Lyrics(text="Line one\nLine two", synced=False)

    def test_id3_uslt_with_lrc_timestamps(self):
        from mutagen.id3 import USLT

        tags = _FakeTags()
        tags["USLT::eng"] = USLT(
            encoding=3,
            lang="eng",
            desc="",
            text="[00:01.00]Hello\n[00:02.50]World",
        )

        result = _extract_id3(tags)
        assert result.synced is True
        assert result.lines == (
            LyricLine(time=1.0, text="Hello"),
            LyricLine(time=2.5, text="World"),
        )

    def test_id3_prefers_timed_sylt_over_uslt(self):
        from mutagen.id3 import SYLT, USLT

        tags = _FakeTags()
        tags["USLT::eng"] = USLT(
            encoding=3, lang="eng", desc="", text="Plain lyrics"
        )
        tags["SYLT::eng"] = SYLT(
            encoding=3,
            lang="eng",
            desc="",
            format=2,
            type=1,
            text=[("hi", 1000), ("there", 2000)],
        )

        result = _extract_id3(tags)
        assert result.synced is True
        assert result.text == "hi\nthere"
        assert result.lines == (
            LyricLine(time=1.0, text="hi"),
            LyricLine(time=2.0, text="there"),
        )

    def test_id3_sylt_multiline_entry(self):
        from mutagen.id3 import SYLT

        tags = _FakeTags()
        tags["SYLT::eng"] = SYLT(
            encoding=3,
            lang="eng",
            desc="",
            format=2,
            type=1,
            text=[("first\nsecond", 1500)],
        )

        result = _extract_id3(tags)
        assert result.synced is True
        assert result.lines == (
            LyricLine(time=1.5, text="first"),
            LyricLine(time=1.5, text="second"),
        )

    def test_id3_uses_first_nonempty_uslt(self):
        from mutagen.id3 import USLT

        tags = _FakeTags()
        tags["USLT::eng"] = USLT(
            encoding=3, lang="eng", desc="", text=""
        )
        tags["USLT:desc:eng"] = USLT(
            encoding=3, lang="eng", desc="desc", text="Real lyrics"
        )

        result = _extract_id3(tags)
        assert result.text == "Real lyrics"
        assert result.synced is False
        assert result.lines == ()

    def test_vorbis_lyrics(self):
        tags = _FakeTags(lyrics=["One\nTwo\r\n", "ignored"])
        result = _extract_vorbis(tags)
        assert result.text == "One\nTwo"
        assert result.synced is False
        assert result.lines == ()

    def test_vorbis_lrc_syncedlines(self):
        tags = _FakeTags(
            syncedlyrics=["[ar:Artist]\n[00:01.50]Hello\n[00:03.00]World"]
        )
        result = _extract_vorbis(tags)
        assert result.synced is True
        assert result.text == "Hello\nWorld"
        assert result.lines == (
            LyricLine(time=1.5, text="Hello"),
            LyricLine(time=3.0, text="World"),
        )

    def test_vorbis_prefers_timed_over_plain(self):
        tags = _FakeTags(
            lyrics=["Plain lyrics"],
            syncedlyrics=["[00:02.25]Timed lyrics"],
        )
        result = _extract_vorbis(tags)
        assert result.synced is True
        assert result.text == "Timed lyrics"
        assert result.lines == (LyricLine(time=2.25, text="Timed lyrics"),)

    def test_vorbis_detects_lrc_in_lyrics_tag(self):
        tags = _FakeTags(lyrics=["[00:04.00]LRC in lyrics tag"])
        result = _extract_vorbis(tags)
        assert result.synced is True
        assert result.lines == (LyricLine(time=4.0, text="LRC in lyrics tag"),)

    def test_vorbis_prefers_first_plain_tag_when_no_timed(self):
        tags = _FakeTags(
            lyrics=["plain"], unsyncedlyrics=["unsynced"], syncedlyrics=["synced"]
        )
        result = _extract_vorbis(tags)
        assert result.text == "plain"
        assert result.synced is False

    def test_vorbis_syncedlyrics_without_timestamps_is_plain(self):
        tags = _FakeTags(syncedlyrics=["line"])
        result = _extract_vorbis(tags)
        assert result.text == "line"
        assert result.synced is False

    def test_lrc_multiple_timestamps_and_offset(self):
        lines = _parse_lrc(
            "[offset:500]\n[00:01.00][00:05.50]Chorus\n[00:03.00]Verse"
        )
        assert lines == (
            LyricLine(time=1.5, text="Chorus"),
            LyricLine(time=3.5, text="Verse"),
            LyricLine(time=6.0, text="Chorus"),
        )

    def test_mp4_lyrics_atom(self):
        tags = _FakeTags({"\xa9lyr": ["Line one\nLine two"]})
        result = _extract_vorbis(tags)
        assert result == Lyrics(text="Line one\nLine two", synced=False)

    def test_mp4_lyrics_atom_with_lrc_timestamps(self):
        tags = _FakeTags({"\xa9lyr": ["[00:01.50]Hello\n[00:03.00]World"]})
        result = _extract_vorbis(tags)
        assert result.synced is True
        assert result.text == "Hello\nWorld"
        assert result.lines == (
            LyricLine(time=1.5, text="Hello"),
            LyricLine(time=3.0, text="World"),
        )

    def test_apple_freeform_lyrics_tag(self):
        tags = _FakeTags(
            {"----:com.apple.iTunes:LYRICS": [b"[00:02.00]Freeform"]}
        )
        result = _extract_vorbis(tags)
        assert result.synced is True
        assert result.lines == (LyricLine(time=2.0, text="Freeform"),)

    def test_wma_lyrics_field(self):
        tags = _FakeTags({"WM/Lyrics": ["WMA lyrics"]})
        result = _extract_vorbis(tags)
        assert result == Lyrics(text="WMA lyrics", synced=False)

    def test_returns_none_when_empty(self, monkeypatch):
        monkeypatch.setattr(
            "src.lib.lyrics.File", lambda *a, **k: _fake_audio(_FakeTags())
        )
        assert extract_lyrics("/tmp/none.mp3") == Lyrics(
            text=None, synced=False
        )

    def test_dispatches_id3(self, monkeypatch):
        from mutagen.id3 import ID3, USLT

        tags = ID3()
        tags.add(USLT(encoding=3, lang="eng", desc="", text="Hello"))
        monkeypatch.setattr(
            "src.lib.lyrics.File", lambda *a, **k: _fake_audio(tags)
        )
        assert extract_lyrics("/tmp/a.mp3") == Lyrics(text="Hello", synced=False)

    @pytest.mark.parametrize(
        "tag_class",
        [
            pytest.param(
                "mutagen.wave._WaveID3", id="wav"
            ),
            pytest.param(
                "mutagen.aiff._IFFID3", id="aiff"
            ),
        ],
    )
    def test_dispatches_id3_subclasses_for_wav_and_aiff(
        self, monkeypatch, tag_class
    ):
        import importlib

        from mutagen.id3 import USLT

        module_name, class_name = tag_class.rsplit(".", 1)
        tag_cls = getattr(importlib.import_module(module_name), class_name)
        tags = tag_cls()
        tags.add(
            USLT(encoding=3, lang="eng", desc="", text="Wave or AIFF lyrics")
        )
        monkeypatch.setattr(
            "src.lib.lyrics.File", lambda *a, **k: _fake_audio(tags)
        )
        assert extract_lyrics("/tmp/a.wav") == Lyrics(
            text="Wave or AIFF lyrics", synced=False
        )

    def test_dispatches_vorbis(self, monkeypatch):
        tags = _FakeTags(lyrics=["Vorbis lyrics"])
        monkeypatch.setattr("src.lib.lyrics.File", lambda *a, **k: _fake_audio(tags))
        assert extract_lyrics("/tmp/a.flac") == Lyrics(
            text="Vorbis lyrics", synced=False
        )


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
        lambda p: Lyrics(text="The lyrics body", synced=False),
    )

    response = await client.get(f"/tracks/{track.id}/lyrics")
    assert response.status_code == 200
    assert response.json() == {
        "lyrics": "The lyrics body",
        "synced": False,
        "lines": [],
    }


@pytest.mark.asyncio
async def test_lyrics_endpoint_synced(client, session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MUSIC_DIR", str(tmp_path))
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"ID3\x00\x00FAKE")

    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="song", file_path=str(audio)).model_dump(), auto_commit=True
    )

    timed = (
        LyricLine(time=1.0, text="Hello"),
        LyricLine(time=2.5, text="World"),
    )
    monkeypatch.setattr(
        "src.api.v1.tracks.routes.extract_lyrics",
        lambda p: Lyrics(text="Hello\nWorld", synced=True, lines=timed),
    )

    response = await client.get(f"/tracks/{track.id}/lyrics")
    assert response.status_code == 200
    assert response.json() == {
        "lyrics": "Hello\nWorld",
        "synced": True,
        "lines": [
            {"time": 1.0, "text": "Hello"},
            {"time": 2.5, "text": "World"},
        ],
    }


class TestLrclib:
    def test_fetches_and_caches_synced_lyrics(self, tmp_path, monkeypatch):
        monkeypatch.setattr(settings, "LYRICS_CACHE_DIR", str(tmp_path))
        monkeypatch.setattr(settings, "FETCH_SYNCED_LYRICS", True)
        calls = []

        def fake_request(path, params):
            calls.append((path, params))
            return "ok", {
                "syncedLyrics": "[00:01.00]Hello\n[00:02.50]World",
                "plainLyrics": "Hello\nWorld",
            }

        monkeypatch.setattr(lrclib, "_request_json", fake_request)
        result = fetch_synced_lyrics(
            "track-1",
            title="Song",
            artist="Artist",
            album="Album",
            duration=123.4,
        )
        assert result is not None
        assert result.synced is True
        assert result.lines == (
            LyricLine(time=1.0, text="Hello"),
            LyricLine(time=2.5, text="World"),
        )
        assert calls[0][0] == "/get"
        assert calls[0][1]["duration"] == 123
        assert list(tmp_path.glob("track-1.json"))

        monkeypatch.setattr(
            lrclib,
            "_request_json",
            lambda *a, **k: (_ for _ in ()).throw(AssertionError("network used")),
        )
        cached = fetch_synced_lyrics(
            "track-1",
            title="Song",
            artist="Artist",
            album="Album",
            duration=123.4,
        )
        assert cached is not None
        assert cached.lines == result.lines

    def test_cache_miss_for_changed_metadata(self, tmp_path, monkeypatch):
        monkeypatch.setattr(settings, "LYRICS_CACHE_DIR", str(tmp_path))
        monkeypatch.setattr(settings, "FETCH_SYNCED_LYRICS", True)
        calls = []

        def fake_request(path, params):
            calls.append((path, params))
            return "ok", {
                "syncedLyrics": "[00:01.00]A",
                "plainLyrics": "A",
            }

        monkeypatch.setattr(lrclib, "_request_json", fake_request)
        fetch_synced_lyrics("t", title="Old", artist="Artist")
        fetch_synced_lyrics("t", title="New", artist="Artist")
        assert len(calls) == 2

    def test_not_found_is_cached(self, tmp_path, monkeypatch):
        monkeypatch.setattr(settings, "LYRICS_CACHE_DIR", str(tmp_path))
        monkeypatch.setattr(settings, "FETCH_SYNCED_LYRICS", True)
        calls = []

        def fake_request(path, params):
            calls.append(path)
            if path == "/get":
                return "not_found", None
            return "ok", []

        monkeypatch.setattr(lrclib, "_request_json", fake_request)
        assert fetch_synced_lyrics("t", title="Song", artist="Artist") is None
        assert fetch_synced_lyrics("t", title="Song", artist="Artist") is None
        assert calls == ["/get", "/search"]

    def test_network_error_not_cached(self, tmp_path, monkeypatch):
        monkeypatch.setattr(settings, "LYRICS_CACHE_DIR", str(tmp_path))
        monkeypatch.setattr(settings, "FETCH_SYNCED_LYRICS", True)
        calls = []

        def fake_request(path, params):
            calls.append(path)
            return "error", None

        monkeypatch.setattr(lrclib, "_request_json", fake_request)
        assert fetch_synced_lyrics("t", title="Song", artist="Artist") is None
        assert fetch_synced_lyrics("t", title="Song", artist="Artist") is None
        assert len(calls) == 2
        assert not list(tmp_path.glob("*.json"))

    def test_search_fallback_picks_closest_duration(self, tmp_path, monkeypatch):
        monkeypatch.setattr(settings, "LYRICS_CACHE_DIR", str(tmp_path))
        monkeypatch.setattr(settings, "FETCH_SYNCED_LYRICS", True)

        def fake_request(path, params):
            if path == "/get":
                return "not_found", None
            return "ok", [
                {"duration": 220, "syncedLyrics": "[00:01.00]Wrong"},
                {"duration": 121, "syncedLyrics": "[00:01.00]Right"},
                {"duration": 120, "plainLyrics": "No timing"},
            ]

        monkeypatch.setattr(lrclib, "_request_json", fake_request)
        result = fetch_synced_lyrics(
            "t", title="Song", artist="Artist", duration=120.0
        )
        assert result is not None
        assert result.synced is True
        assert result.lines == (LyricLine(time=1.0, text="Right"),)

    def test_tries_artist_candidates_until_synced(self, tmp_path, monkeypatch):
        monkeypatch.setattr(settings, "LYRICS_CACHE_DIR", str(tmp_path))
        monkeypatch.setattr(settings, "FETCH_SYNCED_LYRICS", True)
        queried = []

        def fake_request(path, params):
            if path == "/get":
                queried.append(params["artist_name"])
                if params["artist_name"] == "Beyond":
                    return "ok", {
                        "syncedLyrics": "[00:01.00]Found",
                        "plainLyrics": "Found",
                    }
                return "not_found", None
            return "ok", []

        monkeypatch.setattr(lrclib, "_request_json", fake_request)
        result = fetch_synced_lyrics(
            "t", title="Always", artist=["Above & Beyond", "Above", "Beyond"]
        )
        assert result is not None
        assert result.lines == (LyricLine(time=1.0, text="Found"),)
        assert queried == ["Above & Beyond", "Above", "Beyond"]

        monkeypatch.setattr(
            lrclib,
            "_request_json",
            lambda *a, **k: (_ for _ in ()).throw(AssertionError("network used")),
        )
        cached = fetch_synced_lyrics(
            "t", title="Always", artist=["Above & Beyond", "Above", "Beyond"]
        )
        assert cached is not None
        assert cached.lines == result.lines

    def test_disabled_skips_network(self, tmp_path, monkeypatch):
        monkeypatch.setattr(settings, "LYRICS_CACHE_DIR", str(tmp_path))
        monkeypatch.setattr(settings, "FETCH_SYNCED_LYRICS", False)
        monkeypatch.setattr(
            lrclib,
            "_request_json",
            lambda *a, **k: (_ for _ in ()).throw(AssertionError("network used")),
        )
        assert fetch_synced_lyrics("t", title="Song", artist="Artist") is None


@pytest.mark.asyncio
async def test_lyrics_endpoint_fetches_synced_fallback(
    client, session, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "MUSIC_DIR", str(tmp_path))
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"ID3\x00\x00FAKE")

    artist = Artist(name="Artist")
    track = Track(title="Song", file_path=str(audio))
    session.add_all([artist, track])
    await session.flush()
    session.add(TrackArtist(track_id=track.id, artist_id=artist.id))
    await session.commit()

    monkeypatch.setattr(
        "src.api.v1.tracks.routes.extract_lyrics",
        lambda p: Lyrics(text="Plain embedded lyrics", synced=False),
    )
    timed = (LyricLine(time=2.0, text="Synced line"),)
    monkeypatch.setattr(
        "src.api.v1.tracks.routes.fetch_synced_lyrics",
        lambda *a, **k: Lyrics(text="Synced line", synced=True, lines=timed),
    )

    response = await client.get(f"/tracks/{track.id}/lyrics")
    assert response.status_code == 200
    assert response.json() == {
        "lyrics": "Synced line",
        "synced": True,
        "lines": [{"time": 2.0, "text": "Synced line"}],
    }


@pytest.mark.asyncio
async def test_lyrics_endpoint_keeps_embedded_when_fetch_empty(
    client, session, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "MUSIC_DIR", str(tmp_path))
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"ID3\x00\x00FAKE")

    artist = Artist(name="Artist")
    track = Track(title="Song", file_path=str(audio))
    session.add_all([artist, track])
    await session.flush()
    session.add(TrackArtist(track_id=track.id, artist_id=artist.id))
    await session.commit()

    monkeypatch.setattr(
        "src.api.v1.tracks.routes.extract_lyrics",
        lambda p: Lyrics(text="Plain embedded lyrics", synced=False),
    )
    monkeypatch.setattr(
        "src.api.v1.tracks.routes.fetch_synced_lyrics",
        lambda *a, **k: None,
    )

    response = await client.get(f"/tracks/{track.id}/lyrics")
    assert response.status_code == 200
    assert response.json()["lyrics"] == "Plain embedded lyrics"
    assert response.json()["synced"] is False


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
        "src.api.v1.tracks.routes.extract_lyrics",
        lambda p: Lyrics(text=None, synced=False),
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
