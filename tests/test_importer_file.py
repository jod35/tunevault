import json

import pytest
from sqlalchemy import func, select

from src.api.v1 import Album, Artist, Track
from src.lib.importer import import_from_metadata_file

TRACKS = [
    {
        "artist": "Adele",
        "album": "25",
        "title": "Hello",
        "filepath": "/m/hello.mp3",
        "tracknumber": "1/11",
    },
    {"artist": "Adele", "album": "25", "title": "Send My Love", "filepath": "/m/sml.mp3"},
    {"artist": None, "album": None, "title": None, "filepath": "/m/nometa.flac"},
]


def _write_metadata(path, tracks):
    path.write_text(
        json.dumps(
            {"music_folder": "/m", "total_tracks": len(tracks), "tracks": tracks}
        ),
        encoding="utf-8",
    )


async def _count(session, model):
    return await session.scalar(select(func.count()).select_from(model))


@pytest.mark.asyncio
async def test_import_from_metadata_file(session, tmp_path):
    metadata_file = tmp_path / "library.json"
    _write_metadata(metadata_file, TRACKS)

    result = await import_from_metadata_file(path=str(metadata_file), session=session, commit=True)

    assert result.tracks_scanned == 3
    assert result.artists_created == 1
    assert result.albums_created == 1
    assert result.tracks_created == 3

    assert await _count(session, Artist) == 1
    assert await _count(session, Album) == 1
    assert await _count(session, Track) == 3


@pytest.mark.asyncio
async def test_reimport_from_file_is_idempotent(session, tmp_path):
    metadata_file = tmp_path / "library.json"
    _write_metadata(metadata_file, TRACKS)

    await import_from_metadata_file(path=str(metadata_file), session=session, commit=True)
    result = await import_from_metadata_file(path=str(metadata_file), session=session, commit=True)

    assert result.artists_created == 0
    assert result.albums_created == 0
    assert result.tracks_created == 0
    assert result.tracks_updated == 3

    assert await _count(session, Artist) == 1
    assert await _count(session, Album) == 1
    assert await _count(session, Track) == 3


@pytest.mark.asyncio
async def test_missing_metadata_file_raises(session, tmp_path):
    with pytest.raises(FileNotFoundError):
        await import_from_metadata_file(
            path=str(tmp_path / "does-not-exist.json"), session=session, commit=True
        )
