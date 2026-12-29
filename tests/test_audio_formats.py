import json
from types import SimpleNamespace

from src.lib import audio_formats
from src.lib.audio_formats import (
    AUDIO_EXTENSIONS,
    AudioProbe,
    direct_media_type,
    fallback_media_type,
    is_audio_file,
    probe_audio,
)


def test_registry_covers_common_and_archival_audio_extensions():
    for extension in (
        ".mp3",
        ".flac",
        ".ogg",
        ".opus",
        ".m4a",
        ".m4b",
        ".aac",
        ".wav",
        ".aiff",
        ".wma",
        ".ape",
        ".wv",
        ".dsf",
        ".dff",
        ".tak",
        ".tta",
        ".mpc",
        ".caf",
        ".amr",
    ):
        assert extension in AUDIO_EXTENSIONS
        assert is_audio_file(f"song{extension.upper()}")


def test_registry_ignores_playlists_and_text_files():
    assert not is_audio_file("playlist.m3u")
    assert not is_audio_file("notes.txt")
    assert not is_audio_file("cover.jpg")


def test_direct_mp3_and_flac_do_not_need_probe(monkeypatch):
    def fail(path):
        raise AssertionError("probe should not be called")

    monkeypatch.setattr(audio_formats, "probe_audio", fail)
    assert direct_media_type("song.mp3") == "audio/mpeg"
    assert direct_media_type("song.FLAC") == "audio/flac"


def test_m4a_aac_is_direct_but_alac_is_transcoded(monkeypatch):
    def probe(path):
        codec = "alac" if "alac" in str(path) else "aac"
        return AudioProbe(
            audio_codec=codec,
            format_names=frozenset({"mp4", "m4a", "mov"}),
            has_audio=True,
        )

    monkeypatch.setattr(audio_formats, "probe_audio", probe)
    assert direct_media_type("aac.m4a") == "audio/mp4"
    assert direct_media_type("book.m4b") == "audio/mp4"
    assert direct_media_type("alac.m4a") is None


def test_wav_pcm_is_direct_but_adpcm_is_transcoded(monkeypatch):
    def probe(path):
        codec = "adpcm_ms" if "adpcm" in str(path) else "pcm_s24le"
        return AudioProbe(
            audio_codec=codec,
            format_names=frozenset({"wav"}),
            has_audio=True,
        )

    monkeypatch.setattr(audio_formats, "probe_audio", probe)
    assert direct_media_type("pcm.wav") == "audio/wav"
    assert direct_media_type("adpcm.wav") is None


def test_ogg_and_exotic_formats_are_transcoded(monkeypatch):
    monkeypatch.setattr(audio_formats, "probe_audio", lambda path: None)
    for path in ("song.ogg", "song.opus", "song.wma", "song.ape", "song.dsf"):
        assert direct_media_type(path) is None


def test_fallback_media_type_covers_ogg_family_only():
    for path in ("song.ogg", "song.oga", "song.opus", "SONG.OGG"):
        assert fallback_media_type(path) == "audio/ogg"
    for path in ("song.wma", "song.ape", "song.mp3"):
        assert fallback_media_type(path) is None


def test_ambiguous_direct_format_falls_back_when_probe_fails(monkeypatch):
    monkeypatch.setattr(audio_formats, "probe_audio", lambda path: None)
    assert direct_media_type("song.m4a") == "audio/mp4"
    assert direct_media_type("song.wav") == "audio/wav"


def test_probe_parses_ffprobe_output_and_caches_it(tmp_path, monkeypatch):
    audio_formats.clear_probe_cache()
    path = tmp_path / "song.m4a"
    path.write_bytes(b"audio")
    payload = {
        "streams": [
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "tags": {
                    "album_artist": "Adele",
                    "title": "Stream-level title",
                },
            },
            {
                "codec_type": "video",
                "codec_name": "mjpeg",
                "disposition": {"attached_pic": 1},
            },
        ],
        "format": {
            "format_name": "mov,mp4,m4a",
            "duration": "215.5",
            "tags": {"artist": "Adele", "title": "Hello"},
        },
    }
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")

    monkeypatch.setattr(audio_formats.shutil, "which", lambda name: "/usr/bin/ffprobe")
    monkeypatch.setattr(audio_formats.subprocess, "run", fake_run)

    first = probe_audio(path)
    second = probe_audio(path)

    assert first is second
    assert first.audio_codec == "aac"
    assert first.has_audio is True
    assert first.has_attached_picture is True
    assert first.duration == 215.5
    # Stream-level tags are merged, but container tags win on conflicts.
    assert first.tags == {
        "album_artist": "Adele",
        "artist": "Adele",
        "title": "Hello",
    }
    assert len(calls) == 1
    assert calls[0][0] == "/usr/bin/ffprobe"
    assert calls[0][-1] == str(path)
    audio_formats.clear_probe_cache()


def test_probe_returns_none_when_ffprobe_is_unavailable(tmp_path, monkeypatch):
    audio_formats.clear_probe_cache()
    path = tmp_path / "song.wma"
    path.write_bytes(b"audio")
    monkeypatch.setattr(audio_formats.shutil, "which", lambda name: None)
    assert probe_audio(path) is None
    audio_formats.clear_probe_cache()
