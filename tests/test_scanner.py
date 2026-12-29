from src.lib import scanner
from src.lib.audio_formats import AudioProbe


class FakeAudio:
    def __init__(self, tags, info=None):
        self.tags = tags
        self.info = info

    def get(self, key, default=None):
        return (self.tags or {}).get(key, default)


class FakeInfo:
    length = 215.4


def test_extract_metadata_uses_easy_tags(monkeypatch, tmp_path):
    calls = []
    audio_path = tmp_path / "hello.flac"
    audio_path.write_bytes(b"12345")

    def fake_file(path, *, easy=False):
        calls.append((path, easy))
        return FakeAudio(
            {
                "artist": ["Adele"],
                "albumartist": ["Adele"],
                "album": ["25"],
                "genre": ["Pop"],
                "title": ["Hello"],
                "tracknumber": ["1/11"],
                "discnumber": ["1/2"],
                "date": ["2015-11-20"],
            },
            info=FakeInfo(),
        )

    monkeypatch.setattr(scanner, "File", fake_file)

    metadata = scanner.extract_metadata_from_file(str(audio_path))

    assert calls == [(str(audio_path), True)]
    assert metadata == {
        "artist": "Adele",
        "albumartist": "Adele",
        "album": "25",
        "genres": ["Pop"],
        "title": "Hello",
        "tracknumber": "1/11",
        "discnumber": "1/2",
        "release_date": "2015-11-20",
        "duration": 215.4,
        "file_size": 5,
        "filepath": str(audio_path),
    }


def test_iter_scanned_tracks_skips_unreadable_files(tmp_path, monkeypatch):
    good = tmp_path / "good.flac"
    bad = tmp_path / "bad.mp3"
    good.write_bytes(b"")
    bad.write_bytes(b"")

    def fake_extract(filepath):
        if filepath.endswith("bad.mp3"):
            raise OSError("corrupt file")
        return {"filepath": filepath, "title": "Good"}

    monkeypatch.setattr(scanner, "extract_metadata_from_file", fake_extract)

    tracks = list(scanner.iter_scanned_tracks(str(tmp_path)))

    assert tracks == [{"filepath": str(good), "title": "Good"}]


def test_extract_metadata_collects_all_genre_tags(monkeypatch, tmp_path):
    audio_path = tmp_path / "multi.mp3"
    audio_path.write_bytes(b"12345")

    def fake_file(path, *, easy=False):
        return FakeAudio({"genre": ["Pop", "Rock / Indie"]}, info=FakeInfo())

    monkeypatch.setattr(scanner, "File", fake_file)

    metadata = scanner.extract_metadata_from_file(str(audio_path))

    assert metadata["genres"] == ["Pop", "Rock / Indie"]


def test_iter_scanned_tracks_includes_m4a_files(tmp_path, monkeypatch):
    (tmp_path / "lower.m4a").write_bytes(b"audio")
    (tmp_path / "UPPER.M4A").write_bytes(b"audio")
    (tmp_path / "notes.txt").write_bytes(b"text")

    monkeypatch.setattr(
        scanner,
        "extract_metadata_from_file",
        lambda filepath: {"filepath": filepath, "title": "M4A"},
    )

    tracks = list(scanner.iter_scanned_tracks(str(tmp_path)))

    assert sorted(track["filepath"] for track in tracks) == sorted(
        [str(tmp_path / "lower.m4a"), str(tmp_path / "UPPER.M4A")]
    )


def test_native_tags_not_mapped_by_easy_interface_fall_back_to_ffprobe(
    monkeypatch, tmp_path
):
    audio_path = tmp_path / "song.wma"
    audio_path.write_bytes(b"12345")

    def fake_file(path, *, easy=False):
        return FakeAudio({"Author": ["Artist"]}, info=FakeInfo())

    monkeypatch.setattr(scanner, "File", fake_file)
    monkeypatch.setattr(
        scanner,
        "probe_audio",
        lambda path: AudioProbe(
            audio_codec="wmav2",
            format_names=frozenset({"asf"}),
            duration=99.0,
            tags={
                "artist": "Probe Artist",
                "album_artist": "Probe Album Artist",
                "album": "Probe Album",
                "title": "Probe Title",
                "genre": "Rock; Indie",
                "track": "2/10",
                "disc": "1/2",
                "date": "2010-05-01",
            },
            has_audio=True,
        ),
    )

    metadata = scanner.extract_metadata_from_file(str(audio_path))

    assert metadata["artist"] == "Probe Artist"
    assert metadata["albumartist"] == "Probe Album Artist"
    assert metadata["album"] == "Probe Album"
    assert metadata["title"] == "Probe Title"
    assert metadata["genres"] == ["Rock; Indie"]
    assert metadata["tracknumber"] == "2/10"
    assert metadata["discnumber"] == "1/2"
    assert metadata["release_date"] == "2010-05-01"
    assert metadata["duration"] == 215.4


def test_wav_chunk_tags_fall_back_to_ffprobe(monkeypatch, tmp_path):
    audio_path = tmp_path / "song.wav"
    audio_path.write_bytes(b"12345")

    monkeypatch.setattr(
        scanner,
        "File",
        lambda path, *, easy=False: FakeAudio(None, info=FakeInfo()),
    )
    monkeypatch.setattr(
        scanner,
        "probe_audio",
        lambda path: AudioProbe(
            audio_codec="pcm_s16le",
            format_names=frozenset({"wav"}),
            tags={"title": "Wave Song", "artist": "Wave Artist"},
            has_audio=True,
        ),
    )

    metadata = scanner.extract_metadata_from_file(str(audio_path))

    assert metadata["title"] == "Wave Song"
    assert metadata["artist"] == "Wave Artist"
