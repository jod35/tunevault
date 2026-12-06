import pytest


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
async def test_not_found_responses(client):
    missing = str(__import__("uuid").uuid4())
    assert (await client.get(f"/albums/{missing}")).status_code == 404
    assert (await client.get(f"/tracks/{missing}")).status_code == 404
    assert (await client.patch(f"/albums/{missing}", json={"title": "x"})).status_code == 404
