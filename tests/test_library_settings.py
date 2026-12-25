import pytest

from src.api.v1.library.service import save_music_dir
from src.api.v1.tracks.schemas import TrackCreate
from src.api.v1.tracks.service import _LOAD as TRACK_LOAD
from src.api.v1.tracks.service import TrackService
from src.core.config import settings
from src.lib import importer as importer_module
from src.lib import scanner


def _metadata(filepath, *, title, artist, album, genre):
    return {
        "artist": artist,
        "albumartist": artist,
        "album": album,
        "genres": [genre],
        "title": title,
        "tracknumber": "1",
        "discnumber": "1",
        "release_date": "2020-01-01",
        "duration": 120.0,
        "file_size": 5,
        "filepath": filepath,
    }


def _patch_importer(monkeypatch, config, tmp_path, metadata_by_name):
    monkeypatch.setattr(settings, "MUSIC_DIR", None)
    monkeypatch.setattr(settings, "ARTWORK_DIR", str(tmp_path / "artwork"))
    monkeypatch.setattr(importer_module, "sqlal_config", config)

    def fake_extract(filepath):
        from pathlib import Path

        return metadata_by_name[Path(filepath).name]

    monkeypatch.setattr(scanner, "extract_metadata_from_file", fake_extract)


@pytest.mark.asyncio
async def test_music_dir_is_optional_and_refresh_requires_a_folder(client, monkeypatch):
    monkeypatch.setattr(settings, "MUSIC_DIR", None)

    response = await client.get("/library/settings")
    assert response.status_code == 200
    assert response.json() == {"music_dir": None, "source": None, "exists": False}

    refresh = await client.post("/library/refresh")
    assert refresh.status_code == 400
    assert "No music folder configured" in refresh.json()["detail"]


@pytest.mark.asyncio
async def test_refresh_with_directory_saves_folder_and_imports(
    client, config, tmp_path, monkeypatch
):
    music = tmp_path / "music"
    music.mkdir()
    song = music / "hello.mp3"
    song.write_bytes(b"audio")
    _patch_importer(
        monkeypatch,
        config,
        tmp_path,
        {
            "hello.mp3": _metadata(
                str(song),
                title="Hello",
                artist="Adele",
                album="25",
                genre="Pop",
            )
        },
    )

    response = await client.post("/library/refresh", json={"directory": str(music)})
    assert response.status_code == 200
    result = response.json()
    assert result["tracks_scanned"] == 1
    assert result["tracks_created"] == 1

    saved = await client.get("/library/settings")
    assert saved.status_code == 200
    assert saved.json() == {
        "music_dir": str(music.resolve()),
        "source": "saved",
        "exists": True,
    }

    tracks = (await client.get("/tracks")).json()
    assert [track["title"] for track in tracks] == ["Hello"]


@pytest.mark.asyncio
async def test_saved_folder_overrides_music_dir_env_value(
    client, tmp_path, monkeypatch
):
    env_dir = tmp_path / "env-music"
    selected_dir = tmp_path / "selected-music"
    env_dir.mkdir()
    selected_dir.mkdir()
    monkeypatch.setattr(settings, "MUSIC_DIR", str(env_dir))

    before = await client.get("/library/settings")
    assert before.json()["music_dir"] == str(env_dir.resolve())
    assert before.json()["source"] == "env"

    saved = await client.put("/library/settings", json={"directory": str(selected_dir)})
    assert saved.status_code == 200
    assert saved.json() == {
        "music_dir": str(selected_dir.resolve()),
        "source": "saved",
        "exists": True,
    }

    after = await client.get("/library/settings")
    assert after.json()["music_dir"] == str(selected_dir.resolve())
    assert after.json()["source"] == "saved"


@pytest.mark.asyncio
async def test_update_settings_rejects_missing_directory(client, tmp_path):
    missing = tmp_path / "missing"
    response = await client.put("/library/settings", json={"directory": str(missing)})
    assert response.status_code == 400
    assert "Music directory not found" in response.json()["detail"]

    empty = await client.put("/library/settings", json={"directory": "  "})
    assert empty.status_code == 400


@pytest.mark.asyncio
async def test_folder_listing_browses_directories_only(client, tmp_path):
    music = tmp_path / "music"
    rock = music / "Rock"
    jazz = music / "jazz"
    rock.mkdir(parents=True)
    jazz.mkdir()
    (music / "cover.jpg").write_text("art")
    (music / ".hidden").mkdir()

    response = await client.get("/library/folders", params={"path": str(music)})
    assert response.status_code == 200
    body = response.json()
    assert body["path"] == str(music.resolve())
    assert body["parent"] == str(tmp_path.resolve())
    assert [entry["name"] for entry in body["directories"]] == ["jazz", "Rock"]
    assert [entry["path"] for entry in body["directories"]] == [
        str(jazz),
        str(rock),
    ]


@pytest.mark.asyncio
async def test_folder_listing_defaults_to_active_folder(client, tmp_path, monkeypatch):
    music = tmp_path / "music"
    music.mkdir()
    (music / "rock").mkdir()
    monkeypatch.setattr(settings, "MUSIC_DIR", str(music))

    response = await client.get("/library/folders")
    assert response.status_code == 200
    body = response.json()
    assert body["path"] == str(music.resolve())
    assert [entry["name"] for entry in body["directories"]] == ["rock"]


@pytest.mark.asyncio
async def test_folder_listing_errors_for_missing_or_file_path(client, tmp_path):
    missing = await client.get(
        "/library/folders", params={"path": str(tmp_path / "missing")}
    )
    assert missing.status_code == 404

    file = tmp_path / "not-a-dir.txt"
    file.write_text("x")
    not_dir = await client.get("/library/folders", params={"path": str(file)})
    assert not_dir.status_code == 400


@pytest.mark.asyncio
async def test_switching_music_folder_replaces_library(
    client, config, tmp_path, monkeypatch
):
    old_dir = tmp_path / "old"
    new_dir = tmp_path / "new"
    old_dir.mkdir()
    new_dir.mkdir()
    old_song = old_dir / "old.mp3"
    new_song = new_dir / "new.mp3"
    old_song.write_bytes(b"audio")
    new_song.write_bytes(b"audio")

    metadata = {
        "old.mp3": _metadata(
            str(old_song),
            title="Old Song",
            artist="Old Artist",
            album="Old Album",
            genre="Old Genre",
        ),
        "new.mp3": _metadata(
            str(new_song),
            title="New Song",
            artist="New Artist",
            album="New Album",
            genre="New Genre",
        ),
    }
    _patch_importer(monkeypatch, config, tmp_path, metadata)

    first = await client.post("/library/refresh", json={"directory": str(old_dir)})
    assert first.status_code == 200
    assert first.json()["tracks_created"] == 1
    assert [t["title"] for t in (await client.get("/tracks")).json()] == ["Old Song"]

    second = await client.post("/library/refresh", json={"directory": str(new_dir)})
    assert second.status_code == 200
    body = second.json()
    assert body["tracks_created"] == 1
    assert body["tracks_deleted"] == 1
    assert body["albums_deleted"] == 1
    assert body["artists_deleted"] == 1
    assert body["genres_deleted"] == 1

    tracks = (await client.get("/tracks")).json()
    assert [track["title"] for track in tracks] == ["New Song"]
    albums = (await client.get("/albums")).json()
    assert [album["title"] for album in albums] == ["New Album"]

    # Refreshing the same folder updates in place without deleting anything.
    third = await client.post("/library/refresh")
    assert third.status_code == 200
    assert third.json()["tracks_deleted"] == 0
    assert third.json()["tracks_updated"] == 1


@pytest.mark.asyncio
async def test_stream_uses_saved_folder_over_music_dir_env(
    client, session, tmp_path, monkeypatch
):
    saved_dir = tmp_path / "saved"
    env_dir = tmp_path / "env"
    saved_dir.mkdir()
    env_dir.mkdir()
    audio = saved_dir / "song.mp3"
    audio.write_bytes(b"saved audio")
    monkeypatch.setattr(settings, "MUSIC_DIR", str(env_dir))

    await save_music_dir(session, str(saved_dir))
    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="song", file_path=str(audio)).model_dump(),
        auto_commit=True,
    )

    response = await client.get(f"/tracks/{track.id}/stream")
    assert response.status_code == 200
    assert response.content == b"saved audio"


@pytest.mark.asyncio
async def test_stream_requires_a_configured_folder(
    client, session, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "MUSIC_DIR", None)
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"audio")
    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="song", file_path=str(audio)).model_dump(),
        auto_commit=True,
    )

    response = await client.get(f"/tracks/{track.id}/stream")
    assert response.status_code == 400
    assert "No music folder configured" in response.json()["detail"]


@pytest.mark.asyncio
async def test_folder_listing_is_confined_to_host_root(client, tmp_path, monkeypatch):
    host_home = tmp_path / "home"
    music = host_home / "Music"
    music.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.setattr(settings, "HOST_ROOT", str(host_home))
    monkeypatch.setattr(settings, "MUSIC_DIR", None)

    # With no folder chosen yet, browsing starts at the host root.
    response = await client.get("/library/folders")
    assert response.status_code == 200
    body = response.json()
    assert body["path"] == str(host_home.resolve())
    assert body["parent"] is None
    assert [entry["name"] for entry in body["directories"]] == ["Music"]
    roots = body["roots"]
    assert roots == [{"name": "Home", "path": str(host_home.resolve())}]

    inside = await client.get("/library/folders", params={"path": str(music)})
    assert inside.status_code == 200
    assert inside.json()["parent"] == str(host_home.resolve())

    escaped = await client.get("/library/folders", params={"path": str(outside)})
    assert escaped.status_code == 403

    # Selecting a folder outside the host root is rejected too.
    select = await client.put(
        "/library/settings", json={"directory": str(outside)}
    )
    assert select.status_code == 403
    refresh = await client.post(
        "/library/refresh", json={"directory": str(outside)}
    )
    assert refresh.status_code == 403

    # Selecting a folder inside the host root works and is browsable.
    saved = await client.put("/library/settings", json={"directory": str(music)})
    assert saved.status_code == 200
    saved_body = saved.json()
    assert saved_body["music_dir"] == str(music.resolve())
    browse = await client.get("/library/folders")
    assert browse.json()["path"] == str(music.resolve())


@pytest.mark.asyncio
async def test_folder_listing_exposes_mounted_library_root(
    client, tmp_path, monkeypatch
):
    host_home = tmp_path / "home"
    host_home.mkdir()
    mounted = tmp_path / "mounted-music"
    mounted.mkdir()
    (mounted / "Album").mkdir()
    monkeypatch.setattr(settings, "HOST_ROOT", str(host_home))
    monkeypatch.setattr(settings, "MUSIC_DIR", str(mounted))

    # The env-provided mount opens as an extra root, but browsing defaults to home.
    response = await client.get("/library/folders")
    body = response.json()
    assert body["path"] == str(host_home.resolve())
    assert body["roots"] == [
        {"name": "Home", "path": str(host_home.resolve())},
        {"name": "Mounted library", "path": str(mounted.resolve())},
    ]

    listed = await client.get("/library/folders", params={"path": str(mounted)})
    assert listed.status_code == 200
    listed_body = listed.json()
    assert listed_body["parent"] is None
    assert [entry["name"] for entry in listed_body["directories"]] == ["Album"]

    select = await client.put(
        "/library/settings", json={"directory": str(mounted)}
    )
    assert select.status_code == 200
