import os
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


async def _import_artwork(session, tmp_path, monkeypatch):
    from src.core.config import settings

    monkeypatch.setattr(settings, "ARTWORK_DIR", str(tmp_path / "artwork"))
    monkeypatch.setattr(
        importer_module, "_extract_embedded_art", lambda path: (PNG_BYTES, "image/png")
    )
    await import_metadata(COLLECTION, session, commit=True)
    return await _get_album(session)


@pytest.mark.asyncio
async def test_importer_writes_embedded_art(session, tmp_path, monkeypatch):
    from src.core.config import settings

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
    from src.core.config import settings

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
async def test_artwork_cache_headers_and_etag_revalidation(
    client, session, tmp_path, monkeypatch
):
    album = await _import_artwork(session, tmp_path, monkeypatch)

    response = await client.get(f"/albums/{album.id}/artwork")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=86400, must-revalidate"
    etag = response.headers["etag"]
    last_modified = response.headers["last-modified"]
    assert etag.startswith('"')
    assert last_modified

    revalidated = await client.get(
        f"/albums/{album.id}/artwork", headers={"If-None-Match": etag}
    )
    assert revalidated.status_code == 304
    assert revalidated.content == b""
    assert revalidated.headers["etag"] == etag
    assert revalidated.headers["last-modified"] == last_modified
    assert revalidated.headers["cache-control"] == response.headers["cache-control"]

    weak_or_listed = await client.get(
        f"/albums/{album.id}/artwork",
        headers={"If-None-Match": f'"other", W/{etag}'},
    )
    assert weak_or_listed.status_code == 304

    wildcard = await client.get(
        f"/albums/{album.id}/artwork", headers={"If-None-Match": "*"}
    )
    assert wildcard.status_code == 304

    mismatched = await client.get(
        f"/albums/{album.id}/artwork", headers={"If-None-Match": '"other"'}
    )
    assert mismatched.status_code == 200
    assert mismatched.content == PNG_BYTES


@pytest.mark.asyncio
async def test_artwork_if_modified_since_revalidation(
    client, session, tmp_path, monkeypatch
):
    album = await _import_artwork(session, tmp_path, monkeypatch)
    response = await client.get(f"/albums/{album.id}/artwork")
    last_modified = response.headers["last-modified"]

    revalidated = await client.get(
        f"/albums/{album.id}/artwork",
        headers={"If-Modified-Since": last_modified},
    )
    assert revalidated.status_code == 304
    assert revalidated.content == b""

    stale = await client.get(
        f"/albums/{album.id}/artwork",
        headers={"If-Modified-Since": "Thu, 01 Jan 1970 00:00:00 GMT"},
    )
    assert stale.status_code == 200
    assert stale.content == PNG_BYTES

    invalid = await client.get(
        f"/albums/{album.id}/artwork",
        headers={"If-Modified-Since": "not a date"},
    )
    assert invalid.status_code == 200

    # If-None-Match takes precedence over If-Modified-Since.
    precedence = await client.get(
        f"/albums/{album.id}/artwork",
        headers={
            "If-None-Match": '"other"',
            "If-Modified-Since": last_modified,
        },
    )
    assert precedence.status_code == 200


@pytest.mark.asyncio
async def test_artwork_replacement_changes_etag_and_returns_new_content(
    client, session, tmp_path, monkeypatch
):
    album = await _import_artwork(session, tmp_path, monkeypatch)
    path = Path(album.artwork_path)
    response = await client.get(f"/albums/{album.id}/artwork")
    old_etag = response.headers["etag"]
    old_modified = response.headers["last-modified"]
    stat_result = path.stat()

    new_bytes = PNG_BYTES + b"updated"
    path.write_bytes(new_bytes)
    os.utime(
        path,
        ns=(stat_result.st_atime_ns, stat_result.st_mtime_ns + 10_000_000_000),
    )

    response = await client.get(
        f"/albums/{album.id}/artwork", headers={"If-None-Match": old_etag}
    )
    assert response.status_code == 200
    assert response.content == new_bytes
    assert response.headers["etag"] != old_etag
    assert response.headers["last-modified"] != old_modified

    response = await client.get(
        f"/albums/{album.id}/artwork", headers={"If-Modified-Since": old_modified}
    )
    assert response.status_code == 200
    assert response.content == new_bytes


@pytest.mark.asyncio
async def test_artwork_endpoint_404_when_none(client, session, tmp_path, monkeypatch):
    from src.core.config import settings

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
    from src.core.config import settings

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
