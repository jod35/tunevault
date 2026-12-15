import uuid

import pytest

from src.api.v1.tracks.schemas import TrackCreate
from src.api.v1.tracks.service import _LOAD as TRACK_LOAD
from src.api.v1.tracks.service import TrackService


async def _create_track(session, title, path, album_id=None):
    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title=title, file_path=path, album_id=album_id).model_dump(),
        auto_commit=True,
    )
    return track


@pytest.mark.asyncio
async def test_create_playlist_with_ordered_tracks(client, session):
    a = await _create_track(session, "A", "/m/a.mp3")
    b = await _create_track(session, "B", "/m/b.mp3")

    r = await client.post(
        "/playlists",
        json={"name": "Workout", "track_ids": [str(a.id), str(b.id)]},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["name"] == "Workout"
    assert body["track_count"] == 2
    assert [t["title"] for t in body["tracks"]] == ["A", "B"]


@pytest.mark.asyncio
async def test_list_playlists_with_counts(client, session):
    first_album = (await client.post("/albums", json={"title": "First"})).json()
    second_album = (await client.post("/albums", json={"title": "Second"})).json()
    a = await _create_track(session, "A", "/m/a.mp3", album_id=first_album["id"])
    b = await _create_track(session, "B", "/m/b.mp3", album_id=second_album["id"])
    await client.post(
        "/playlists", json={"name": "Mix", "track_ids": [str(b.id), str(a.id)]}
    )
    await client.post("/playlists", json={"name": "Empty"})

    r = await client.get("/playlists")
    assert r.status_code == 200
    body = r.json()
    assert [p["name"] for p in body] == ["Empty", "Mix"]
    by_name = {p["name"]: p for p in body}
    assert by_name["Mix"]["track_count"] == 2
    assert by_name["Empty"]["track_count"] == 0
    # The first track's album supplies the playlist cover.
    assert by_name["Mix"]["cover_album_id"] == second_album["id"]
    assert by_name["Empty"]["cover_album_id"] is None
    assert "tracks" not in by_name["Mix"]


@pytest.mark.asyncio
async def test_get_playlist_detail(client, session):
    a = await _create_track(session, "A", "/m/a.mp3")
    playlist = (await client.post("/playlists", json={"name": "Mix", "track_ids": [str(a.id)]})).json()

    r = await client.get(f"/playlists/{playlist['id']}")
    assert r.status_code == 200
    body = r.json()
    assert [t["title"] for t in body["tracks"]] == ["A"]
    assert body["tracks"][0]["id"] == str(a.id)


@pytest.mark.asyncio
async def test_update_and_delete_playlist(client, session):
    playlist = (await client.post("/playlists", json={"name": "Old"})).json()

    r = await client.patch(
        f"/playlists/{playlist['id']}", json={"name": "New", "description": "d"}
    )
    assert r.status_code == 200
    assert r.json()["name"] == "New"
    assert r.json()["description"] == "d"

    r = await client.delete(f"/playlists/{playlist['id']}")
    assert r.status_code == 204
    assert (await client.get(f"/playlists/{playlist['id']}")).status_code == 404


@pytest.mark.asyncio
async def test_add_tracks_skips_duplicates(client, session):
    a = await _create_track(session, "A", "/m/a.mp3")
    b = await _create_track(session, "B", "/m/b.mp3")
    playlist = (await client.post("/playlists", json={"name": "Mix", "track_ids": [str(a.id)]})).json()

    r = await client.post(
        f"/playlists/{playlist['id']}/tracks",
        json={"track_ids": [str(a.id), str(b.id)]},
    )
    assert r.status_code == 200
    assert r.json()["track_count"] == 2


@pytest.mark.asyncio
async def test_add_single_track_is_idempotent(client, session):
    a = await _create_track(session, "A", "/m/a.mp3")
    b = await _create_track(session, "B", "/m/b.mp3")
    playlist = (
        await client.post("/playlists", json={"name": "Mix", "track_ids": [str(a.id)]})
    ).json()

    r = await client.post(
        f"/playlists/{playlist['id']}/tracks",
        json={"track_ids": [str(b.id)]},
    )
    assert r.status_code == 200
    assert r.json()["track_count"] == 2

    # Adding the same single track again does not duplicate it.
    r = await client.post(
        f"/playlists/{playlist['id']}/tracks",
        json={"track_ids": [str(b.id)]},
    )
    assert r.status_code == 200
    assert r.json()["track_count"] == 2


@pytest.mark.asyncio
async def test_remove_track_and_reorder(client, session):
    a = await _create_track(session, "A", "/m/a.mp3")
    b = await _create_track(session, "B", "/m/b.mp3")
    c = await _create_track(session, "C", "/m/c.mp3")
    playlist = (
        await client.post(
            "/playlists",
            json={"name": "Mix", "track_ids": [str(a.id), str(b.id), str(c.id)]},
        )
    ).json()

    r = await client.put(
        f"/playlists/{playlist['id']}/tracks",
        json={"track_ids": [str(c.id), str(a.id), str(b.id)]},
    )
    assert r.status_code == 200
    assert [t["title"] for t in (await client.get(f"/playlists/{playlist['id']}")).json()["tracks"]] == ["C", "A", "B"]

    r = await client.delete(f"/playlists/{playlist['id']}/tracks/{a.id}")
    assert r.status_code == 204
    body = (await client.get(f"/playlists/{playlist['id']}")).json()
    assert [t["title"] for t in body["tracks"]] == ["C", "B"]
    assert body["track_count"] == 2


@pytest.mark.asyncio
async def test_deleting_track_cleans_playlist(client, session, session_factory):
    a = await _create_track(session, "A", "/m/a.mp3")
    playlist = (await client.post("/playlists", json={"name": "Mix", "track_ids": [str(a.id)]})).json()

    service = TrackService(session, load=list(TRACK_LOAD))
    await service.delete(a.id, auto_commit=True)

    body = (await client.get(f"/playlists/{playlist['id']}")).json()
    assert body["track_count"] == 0
    assert body["tracks"] == []


@pytest.mark.asyncio
async def test_playlist_detail_serializes_tracks_with_genres(client, session):
    """Tracks with genres must serialize without lazy-load errors (greenlet)."""
    from src.lib.importer import import_metadata

    await import_metadata(
        [
            {
                "artist": "Adele",
                "album": "25",
                "title": "Hello",
                "filepath": "/m/h.mp3",
                "genre": "Pop",
            }
        ],
        session,
        commit=True,
    )
    track = (
        await client.get("/tracks", params={"search": "Hello"})
    ).json()[0]

    r = await client.post(
        "/playlists", json={"name": "Mix", "track_ids": [track["id"]]}
    )
    assert r.status_code == 201

    detail = (await client.get(f"/playlists/{r.json()['id']}")).json()
    assert detail["track_count"] == 1
    assert detail["tracks"][0]["title"] == "Hello"
    assert [g["name"] for g in detail["tracks"][0]["genres"]] == ["Pop"]


@pytest.mark.asyncio
async def test_playlist_not_found(client):
    missing = str(uuid.uuid4())
    assert (await client.get(f"/playlists/{missing}")).status_code == 404
    assert (await client.patch(f"/playlists/{missing}", json={"name": "x"})).status_code == 404
    assert (await client.delete(f"/playlists/{missing}")).status_code == 404
    assert (await client.post(f"/playlists/{missing}/tracks", json={"track_ids": []})).status_code == 404
