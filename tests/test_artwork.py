from pathlib import Path

import pytest
from sqlalchemy import select

from src.api.v1 import Album
from src.lib import importer as importer_module
from src.lib.importer import import_metadata

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32

COLLECTION = [
    {"artist": "Adele", "album": "25", "title": "Hello", "filepath": "/m/hello.mp3"},
    {"artist": "Adele", "album": "25", "title": "W", "filepath": "/m/w.mp3"},
]


async def _get_album(session):
    return (await session.execute(select(Album))).scalar_one()


@pytest.mark.asyncio
async def test_importer_writes_embedded_art(session, tmp_path, monkeypatch):
    from src.config import settings

    monkeypatch.setattr(settings, "ARTWORK_DIR", str(tmp_path / "artwork"))
    monkeypatch.setattr(
        importer_module, "_extract_embedded_art", lambda path: (PNG_BYTES, "image/png")
    )

    result = await import_metadata(COLLECTION, session, commit=True)
    assert result.albums_created == 1

    album = await _get_album(session)
    assert album.artwork_path
    assert Path(album.artwork_path).is_file()
    assert Path(album.artwork_path).read_bytes() == PNG_BYTES
    assert Path(album.artwork_path).suffix == ".png"


@pytest.mark.asyncio
async def test_artwork_endpoint_serves_image(client, session, tmp_path, monkeypatch):
    from src.config import settings

    monkeypatch.setattr(settings, "ARTWORK_DIR", str(tmp_path / "artwork"))
    monkeypatch.setattr(
        importer_module, "_extract_embedded_art", lambda path: (PNG_BYTES, "image/png")
    )

    await import_metadata(COLLECTION, session, commit=True)
    album = await _get_album(session)

    response = await client.get(f"/albums/{album.id}/artwork")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/")
    assert response.content == PNG_BYTES


@pytest.mark.asyncio
async def test_artwork_endpoint_404_when_none(client, session, tmp_path, monkeypatch):
    from src.config import settings

    monkeypatch.setattr(settings, "ARTWORK_DIR", str(tmp_path / "artwork"))
    monkeypatch.setattr(importer_module, "_extract_embedded_art", lambda path: None)

    await import_metadata(COLLECTION, session, commit=True)
    album = await _get_album(session)

    assert album.artwork_path is None
    response = await client.get(f"/albums/{album.id}/artwork")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_artwork_endpoint_rejects_files_outside_artwork_dir(
    client, tmp_path, monkeypatch
):
    from src.config import settings

    monkeypatch.setattr(settings, "ARTWORK_DIR", str(tmp_path / "artwork"))
    secret = tmp_path / "secret.png"
    secret.write_bytes(PNG_BYTES)

    response = await client.post(
        "/albums", json={"title": "Leak", "artwork_path": str(secret)}
    )
    assert response.status_code == 201
    album_id = response.json()["id"]

    response = await client.get(f"/albums/{album_id}/artwork")
    assert response.status_code == 403
    assert response.content != PNG_BYTES


def test_artwork_extraction_failures_are_logged(monkeypatch, caplog):
    def boom(path):
        raise OSError("corrupt file")

    monkeypatch.setattr(importer_module.mutagen, "File", boom)

    with caplog.at_level("WARNING"):
        assert importer_module._extract_embedded_art("/m/bad.mp3") is None

    assert "Could not extract artwork from /m/bad.mp3" in caplog.text
