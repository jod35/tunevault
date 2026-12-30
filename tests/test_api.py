import uuid

import pytest

from src.api.v1 import (
    Album,
    AlbumArtist,
    Artist,
    Track,
    TrackArtist,
)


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
async def test_artist_list_filter_by_letter(client):
    for name in ["Adele", "Alicia Keys", "Beyonce", "Zeta"]:
        assert (await client.post("/artists", json={"name": name})).status_code == 201

    # Prefix match is case-insensitive and combined with the total count.
    r = await client.get("/artists", params={"letter": "A"})
    assert r.status_code == 200
    names = [a["name"] for a in r.json()]
    assert names == ["Adele", "Alicia Keys"]
    assert r.headers["x-total-count"] == "2"

    r = await client.get("/artists", params={"letter": "z"})
    assert r.status_code == 200
    assert [a["name"] for a in r.json()] == ["Zeta"]
    assert r.headers["x-total-count"] == "1"

    r = await client.get("/artists", params={"letter": "a", "search": "alicia"})
    assert r.status_code == 200
    assert [a["name"] for a in r.json()] == ["Alicia Keys"]


@pytest.mark.asyncio
async def test_album_list_filter_by_letter(client):
    for title in ["Abbey Road", "After Hours", "Ziggy Stardust"]:
        assert (await client.post("/albums", json={"title": title})).status_code == 201

    r = await client.get("/albums", params={"letter": "A"})
    assert r.status_code == 200
    assert [a["title"] for a in r.json()] == ["Abbey Road", "After Hours"]
    assert r.headers["x-total-count"] == "2"

    r = await client.get("/albums", params={"letter": "z"})
    assert r.status_code == 200
    assert [a["title"] for a in r.json()] == ["Ziggy Stardust"]
    assert r.headers["x-total-count"] == "1"

    r = await client.get("/albums", params={"letter": "a", "search": "abbey"})
    assert r.status_code == 200
    assert [a["title"] for a in r.json()] == ["Abbey Road"]


@pytest.mark.asyncio
async def test_track_list_filter_by_letter(client):
    for title, path in [
        ("Hello", "/m/hello.mp3"),
        ("Halo", "/m/halo.mp3"),
        ("Water Under the Bridge", "/m/water.mp3"),
    ]:
        assert (
            await client.post("/tracks", json={"title": title, "file_path": path})
        ).status_code == 201

    r = await client.get("/tracks", params={"letter": "H"})
    assert r.status_code == 200
    assert [t["title"] for t in r.json()] == ["Halo", "Hello"]
    assert r.headers["x-total-count"] == "2"

    r = await client.get("/tracks", params={"letter": "w"})
    assert r.status_code == 200
    assert [t["title"] for t in r.json()] == ["Water Under the Bridge"]
    assert r.headers["x-total-count"] == "1"

    r = await client.get("/tracks", params={"letter": "h", "search": "hal"})
    assert r.status_code == 200
    assert [t["title"] for t in r.json()] == ["Halo"]


@pytest.mark.parametrize("path", ["/artists", "/albums", "/tracks"])
@pytest.mark.asyncio
async def test_list_endpoints_reject_invalid_letter(client, path):
    for letter in ["AB", "1", "%", "ä", "A1"]:
        response = await client.get(path, params={"letter": letter})
        assert response.status_code == 422, f"{path}?letter={letter}"


@pytest.mark.asyncio
async def test_artist_detail_includes_albums_and_tracks(client, session):
    artist = Artist(name="Adele")
    album = Album(title="25", release_type="album")
    single = Album(title="Easy On Me", release_type="single")
    session.add_all([artist, album, single])
    await session.flush()

    session.add_all(
        [
            AlbumArtist(album_id=album.id, artist_id=artist.id),
            AlbumArtist(album_id=single.id, artist_id=artist.id),
        ]
    )
    album_track = Track(
        title="Hello",
        file_path="/m/hello.mp3",
        album_id=album.id,
        format="FLAC",
    )
    single_track = Track(
        title="Easy On Me", file_path="/m/easy-on-me.mp3", album_id=single.id
    )
    session.add_all([album_track, single_track])
    await session.flush()
    session.add_all(
        [
            TrackArtist(track_id=album_track.id, artist_id=artist.id),
            TrackArtist(track_id=single_track.id, artist_id=artist.id),
        ]
    )
    await session.commit()

    response = await client.get(f"/artists/{artist.id}")
    assert response.status_code == 200
    body = response.json()

    assert {release["title"] for release in body["albums"]} == {
        "25",
        "Easy On Me",
    }
    assert {track["title"] for track in body["tracks"]} == {
        "Hello",
        "Easy On Me",
    }
    # Track briefs expose album ids so the frontend can resolve artwork.
    assert {track["album_id"] for track in body["tracks"]} == {
        str(album.id),
        str(single.id),
    }
    # Track briefs also expose file type and an album brief.
    hello = next(track for track in body["tracks"] if track["title"] == "Hello")
    assert hello["format"] == "FLAC"
    assert all(track["album"]["id"] == track["album_id"] for track in body["tracks"])
    assert {track["album"]["title"] for track in body["tracks"]} == {
        "25",
        "Easy On Me",
    }


@pytest.mark.asyncio
async def test_album_track_relationship_api(client):
    r = await client.post("/albums", json={"title": "25", "release_type": "album"})
    album = r.json()
    assert r.status_code == 201

    r = await client.post(
        "/tracks",
        json={
            "title": "Hello",
            "file_path": "/m/hello.mp3",
            "album_id": album["id"],
            "format": "MP3",
        },
    )
    track = r.json()
    assert r.status_code == 201
    assert track["album_id"] == album["id"]
    assert track["format"] == "MP3"

    r = await client.get(f"/albums/{album['id']}")
    assert r.status_code == 200
    album_tracks = r.json()["tracks"]
    assert [t["title"] for t in album_tracks] == ["Hello"]
    assert album_tracks[0]["format"] == "MP3"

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
async def test_album_and_album_track_list_sort_by_disc_then_track(client):
    album = (await client.post("/albums", json={"title": "Double LP"})).json()
    entries = [
        ("Disc 2 Track 1", 2, 1),
        ("Disc 1 Track 2", 1, 2),
        ("Disc 1 Track 1", 1, 1),
        ("Disc 1 Bonus", 1, None),
        ("Disc 2 Track 2", 2, 2),
    ]
    for index, (title, disc_number, track_number) in enumerate(entries):
        response = await client.post(
            "/tracks",
            json={
                "title": title,
                "file_path": f"/m/multi-{index}.mp3",
                "album_id": album["id"],
                "disc_number": disc_number,
                "track_number": track_number,
            },
        )
        assert response.status_code == 201

    expected = [
        ("Disc 1 Track 1", 1, 1),
        ("Disc 1 Track 2", 1, 2),
        ("Disc 1 Bonus", 1, None),
        ("Disc 2 Track 1", 2, 1),
        ("Disc 2 Track 2", 2, 2),
    ]

    response = await client.get(f"/albums/{album['id']}")
    assert response.status_code == 200
    assert [
        (track["title"], track["disc_number"], track["track_number"])
        for track in response.json()["tracks"]
    ] == expected

    response = await client.get("/tracks", params={"album_id": album["id"]})
    assert response.status_code == 200
    assert [
        (track["title"], track["disc_number"], track["track_number"])
        for track in response.json()
    ] == expected


@pytest.mark.asyncio
async def test_single_disc_album_sorting_ignores_missing_disc_numbers(client):
    album = (await client.post("/albums", json={"title": "Single LP"})).json()
    for index, track_number in enumerate([3, 1, 2]):
        response = await client.post(
            "/tracks",
            json={
                "title": f"Track {track_number}",
                "file_path": f"/m/single-{index}.mp3",
                "album_id": album["id"],
                "track_number": track_number,
            },
        )
        assert response.status_code == 201

    response = await client.get(f"/albums/{album['id']}")
    assert response.status_code == 200
    assert [track["title"] for track in response.json()["tracks"]] == [
        "Track 1",
        "Track 2",
        "Track 3",
    ]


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
async def test_album_detail_includes_total_duration(client):
    empty_album = (await client.post("/albums", json={"title": "Empty"})).json()
    assert empty_album["total_duration"] == 0.0

    album = (await client.post("/albums", json={"title": "25"})).json()
    for index, duration in enumerate([200.5, 120.25, None]):
        response = await client.post(
            "/tracks",
            json={
                "title": f"Track {index}",
                "file_path": f"/m/total-{index}.mp3",
                "album_id": album["id"],
                "duration": duration,
            },
        )
        assert response.status_code == 201

    r = await client.get(f"/albums/{album['id']}")

    assert r.status_code == 200
    assert r.json()["total_duration"] == pytest.approx(320.75)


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
async def test_invalid_album_release_type_returns_validation_error(client):
    r = await client.post("/albums", json={"title": "25", "release_type": "mixtape"})

    assert r.status_code == 422


@pytest.mark.asyncio
async def test_invalid_release_type_filter_returns_validation_error(client):
    r = await client.get("/albums", params={"release_type": "mixtape"})

    assert r.status_code == 422


@pytest.mark.asyncio
async def test_responses_do_not_expose_filesystem_paths(client):
    album = (
        await client.post(
            "/albums", json={"title": "25", "artwork_path": "/art/25.jpg"}
        )
    ).json()
    track = (
        await client.post(
            "/tracks", json={"title": "Hello", "file_path": "/m/hello.mp3"}
        )
    ).json()

    assert "artwork_path" not in album
    assert "file_path" not in track


@pytest.mark.asyncio
async def test_list_endpoints_are_ordered_by_name(client):
    for title in ["Zeta", "Alpha"]:
        assert (await client.post("/albums", json={"title": title})).status_code == 201
    for name in ["Zeta", "Alpha"]:
        assert (await client.post("/artists", json={"name": name})).status_code == 201

    albums = (await client.get("/albums")).json()
    artists = (await client.get("/artists")).json()

    assert [a["title"] for a in albums] == ["Alpha", "Zeta"]
    assert [a["name"] for a in artists] == ["Alpha", "Zeta"]


@pytest.mark.parametrize("path", ["/tracks", "/albums", "/artists"])
@pytest.mark.parametrize(
    "params", [{"limit": -1}, {"limit": 0}, {"limit": 101}, {"offset": -1}]
)
@pytest.mark.asyncio
async def test_list_endpoints_reject_invalid_pagination(client, path, params):
    response = await client.get(path, params=params)

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_list_endpoints_expose_total_count(client):
    for i in range(3):
        assert (
            await client.post(
                "/tracks", json={"title": f"T{i}", "file_path": f"/m/{i}.mp3"}
            )
        ).status_code == 201
        assert (
            await client.post("/albums", json={"title": f"A{i}"})
        ).status_code == 201
        assert (
            await client.post("/artists", json={"name": f"N{i}"})
        ).status_code == 201

    for path in ("/tracks", "/albums", "/artists"):
        response = await client.get(path, params={"limit": 1})

        assert response.status_code == 200
        assert response.headers["x-total-count"] == "3"
        assert len(response.json()) == 1


@pytest.mark.asyncio
async def test_list_search_treats_wildcards_literally(client):
    await client.post("/albums", json={"title": "100% Hits"})
    await client.post("/albums", json={"title": "100 Hits"})
    await client.post("/artists", json={"name": "100% Artists"})
    await client.post("/artists", json={"name": "100 Artists"})

    albums = (await client.get("/albums", params={"search": "100%"})).json()
    artists = (await client.get("/artists", params={"search": "100%"})).json()

    assert [a["title"] for a in albums] == ["100% Hits"]
    assert [a["name"] for a in artists] == ["100% Artists"]
