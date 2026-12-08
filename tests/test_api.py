import uuid

import pytest

from src.api.v1 import Artist, TrackArtist


@pytest.mark.asyncio
async def test_artist_api_full_lifecycle(client):
    r = await client.post("/artists", json={"name": "Adele", "biography": "Singer"})
    assert r.status_code == 201
    artist = r.json()
    assert artist["name"] == "Adele"
    assert artist["albums"] == []
    assert artist["tracks"] == []

    r = await client.get(f"/artists/{artist['id']}")
    assert r.status_code == 200
    assert r.json()["name"] == "Adele"

    r = await client.patch(
        f"/artists/{artist['id']}", json={"biography": "Grammy winner"}
    )
    assert r.status_code == 200
    assert r.json()["biography"] == "Grammy winner"

    r = await client.delete(f"/artists/{artist['id']}")
    assert r.status_code == 204

    r = await client.get(f"/artists/{artist['id']}")
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_artist_list_search_and_pagination(client):
    for name in ["Adele", "Alicia Keys", "Beyonce"]:
        assert (await client.post("/artists", json={"name": name})).status_code == 201

    r = await client.get("/artists", params={"search": "A"})
    assert r.status_code == 200
    assert len(r.json()) == 2

    r = await client.get("/artists", params={"offset": 1, "limit": 1})
    assert r.status_code == 200
    assert len(r.json()) == 1


@pytest.mark.asyncio
async def test_album_track_relationship_api(client):
    r = await client.post("/albums", json={"title": "25", "release_type": "album"})
    album = r.json()
    assert r.status_code == 201

    r = await client.post(
        "/tracks",
        json={"title": "Hello", "file_path": "/m/hello.mp3", "album_id": album["id"]},
    )
    track = r.json()
    assert r.status_code == 201
    assert track["album_id"] == album["id"]

    r = await client.get(f"/albums/{album['id']}")
    assert r.status_code == 200
    assert [t["title"] for t in r.json()["tracks"]] == ["Hello"]

    r = await client.get(f"/tracks/{track['id']}")
    assert r.status_code == 200
    assert r.json()["album"]["id"] == album["id"]


@pytest.mark.asyncio
async def test_track_list_filter_by_album(client):
    r = await client.post("/albums", json={"title": "25"})
    album = r.json()
    await client.post(
        "/tracks", json={"title": "Hello", "file_path": "/m/hello.mp3", "album_id": album["id"]}
    )
    await client.post("/tracks", json={"title": "World", "file_path": "/m/world.mp3"})

    r = await client.get("/tracks", params={"album_id": album["id"]})
    assert r.status_code == 200
    assert [t["title"] for t in r.json()] == ["Hello"]

    r = await client.get("/tracks", params={"search": "Wor"})
    assert r.status_code == 200
    assert [t["title"] for t in r.json()] == ["World"]


@pytest.mark.asyncio
async def test_album_detail_includes_track_artists(client, session):
    album = (await client.post("/albums", json={"title": "25"})).json()
    track = (
        await client.post(
            "/tracks",
            json={
                "title": "Hello",
                "file_path": "/m/hello.mp3",
                "album_id": album["id"],
            },
        )
    ).json()

    artist = Artist(name="Adele")
    session.add(artist)
    await session.flush()
    session.add(
        TrackArtist(
            track_id=uuid.UUID(track["id"]),
            artist_id=artist.id,
            role="primary",
            position=1,
        )
    )
    await session.commit()

    r = await client.get(f"/albums/{album['id']}")

    assert r.status_code == 200
    [album_track] = r.json()["tracks"]
    assert [a["name"] for a in album_track["artists"]] == ["Adele"]


@pytest.mark.asyncio
async def test_not_found_responses(client):
    missing = str(uuid.uuid4())
    assert (await client.get(f"/albums/{missing}")).status_code == 404
    assert (await client.get(f"/albums/{missing}/artwork")).status_code == 404
    assert (await client.get(f"/tracks/{missing}")).status_code == 404
    assert (await client.get(f"/tracks/{missing}/stream")).status_code == 404
    assert (await client.patch(f"/albums/{missing}", json={"title": "x"})).status_code == 404
    assert (await client.patch(f"/tracks/{missing}", json={"title": "x"})).status_code == 404
    assert (await client.get(f"/artists/{missing}")).status_code == 404
    assert (await client.patch(f"/artists/{missing}", json={"name": "x"})).status_code == 404
    assert (await client.delete(f"/artists/{missing}")).status_code == 404


@pytest.mark.asyncio
async def test_duplicate_artist_name_returns_conflict(client):
    assert (await client.post("/artists", json={"name": "Adele"})).status_code == 201

    r = await client.post("/artists", json={"name": "Adele"})

    assert r.status_code == 409
    assert r.json()["detail"]


@pytest.mark.asyncio
async def test_duplicate_track_file_path_returns_conflict(client):
    track = {"title": "Hello", "file_path": "/m/hello.mp3"}
    assert (await client.post("/tracks", json=track)).status_code == 201

    r = await client.post(
        "/tracks", json={"title": "Hello (Live)", "file_path": "/m/hello.mp3"}
    )

    assert r.status_code == 409
    assert r.json()["detail"]


@pytest.mark.asyncio
async def test_invalid_album_release_type_returns_conflict(client):
    r = await client.post("/albums", json={"title": "25", "release_type": "mixtape"})

    assert r.status_code == 409
    assert r.json()["detail"]
