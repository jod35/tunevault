from src.lib import scanner


class FakeAudio:
    def __init__(self, tags):
        self.tags = tags

    def get(self, key, default=None):
        return self.tags.get(key, default)


def test_extract_metadata_uses_easy_tags(monkeypatch):
    calls = []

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
                "organization": ["XL Recordings"],
                "copyright": ["(c) 2015 XL Recordings"],
                "date": ["2015-11-20"],
            }
        )

    monkeypatch.setattr(scanner, "File", fake_file)

    metadata = scanner.extract_metadata_from_file("/m/hello.flac")

    assert calls == [("/m/hello.flac", True)]
    assert metadata == {
        "artist": "Adele",
        "albumartist": "Adele",
        "album": "25",
        "genre": "Pop",
        "title": "Hello",
        "tracknumber": "1/11",
        "publisher": "XL Recordings",
        "copyright": "(c) 2015 XL Recordings",
        "release_date": "2015-11-20",
        "filepath": "/m/hello.flac",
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
