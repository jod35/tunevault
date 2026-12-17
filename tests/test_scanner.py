from src.lib import scanner


class FakeAudio:
    def __init__(self, tags, info=None):
        self.tags = tags
        self.info = info

    def get(self, key, default=None):
        return self.tags.get(key, default)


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
