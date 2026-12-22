import pytest

from src.lib.importer import import_metadata

COLLECTION = [
    {
        "artist": "Adele",
        "album": "25",
        "title": "Hello",
        "filepath": "/m/hello.mp3",
        "genre": "Pop",
        "duration": 295,
    },
    {
        "artist": "Adele",
        "album": "25",
        "title": "Send My Love",
        "filepath": "/m/send.mp3",
        "genre": "Pop",
        "duration": 223,
    },
    {
        "artist": "Drake",
        "album": "Views",
        "title": "Hotline Bling",
        "filepath": "/m/hotline.mp3",
        "genre": "Rap",
        "duration": 267,
    },
]


@pytest.mark.asyncio
async def test_library_overview_empty(client):
    response = await client.get("/library/overview")
    assert response.status_code == 200
    body = response.json()
    assert body["counts"] == {
        "tracks": 0,
        "albums": 0,
        "artists": 0,
        "genres": 0,
        "playlists": 0,
        "total_duration": 0.0,
    }
    assert body["slider_albums"] == []
    assert body["recent_albums"] == []
    assert body["album_picks"] == []
    assert body["top_genres"] == []
    assert body["playlists"] == []
    assert "featured_album" not in body
    assert "top_artists" not in body


@pytest.mark.asyncio
async def test_library_overview_populated(client, session):
    await import_metadata(COLLECTION, session, commit=True)

    tracks = (await client.get("/tracks")).json()
    by_title = {track["title"]: track for track in tracks}
    playlist = await client.post(
        "/playlists",
        json={
            "name": "Mix",
            "description": "Test mix",
            "track_ids": [
                by_title["Hello"]["id"],
                by_title["Hotline Bling"]["id"],
                by_title["Send My Love"]["id"],
            ],
        },
    )
    assert playlist.status_code == 201

    response = await client.get("/library/overview")
    assert response.status_code == 200
    body = response.json()

    assert body["counts"]["tracks"] == 3
    assert body["counts"]["albums"] == 2
    assert body["counts"]["artists"] == 2
    assert body["counts"]["genres"] == 2
    assert body["counts"]["playlists"] == 1
    assert body["counts"]["total_duration"] == pytest.approx(785.0)

    # Recent albums are playable albums with their track counts and artists.
    albums_by_title = {album["title"]: album for album in body["recent_albums"]}
    assert set(albums_by_title) == {"25", "Views"}
    assert albums_by_title["25"]["track_count"] == 2
    assert albums_by_title["25"]["release_type"] == "album"
    assert [a["name"] for a in albums_by_title["25"]["artists"]] == ["Adele"]
    # The hero slider contains random playable albums.
    slider_by_title = {album["title"]: album for album in body["slider_albums"]}
    assert set(slider_by_title) == {"25", "Views"}
    assert slider_by_title["25"]["track_count"] == 2
    assert [a["name"] for a in slider_by_title["25"]["artists"]] == ["Adele"]
    # Both albums are recent, so there are no separate picks yet.
    assert body["album_picks"] == []
    assert "featured_album" not in body
    assert "top_artists" not in body

    assert [(g["name"], g["track_count"]) for g in body["top_genres"]] == [
        ("Pop", 2),
        ("Rap", 1),
    ]

    assert len(body["playlists"]) == 1
    summary = body["playlists"][0]
    assert summary["name"] == "Mix"
    assert summary["description"] == "Test mix"
    assert summary["track_count"] == 3
    assert summary["cover_album_id"] == by_title["Hello"]["album_id"]
    assert "tracks" not in summary


@pytest.mark.asyncio
async def test_library_overview_album_picks_use_older_albums(client, session):
    # Create nine albums so the newest eight are "recent" and at least one
    # album remains available for the random picks shelf.
    collection = [
        {
            "artist": f"Artist {index}",
            "album": f"Album {index}",
            "title": f"Track {index}",
            "filepath": f"/m/track{index}.mp3",
            "duration": 60,
        }
        for index in range(9)
    ]
    await import_metadata(collection, session, commit=True)

    response = await client.get("/library/overview")
    assert response.status_code == 200
    body = response.json()

    recent_ids = {album["id"] for album in body["recent_albums"]}
    pick_ids = {album["id"] for album in body["album_picks"]}
    slider_ids = {album["id"] for album in body["slider_albums"]}
    assert len(recent_ids) == 8
    assert len(pick_ids) == 1
    assert recent_ids.isdisjoint(pick_ids)
    assert len(slider_ids) == 8
    assert slider_ids.issubset(recent_ids | pick_ids)
    assert body["counts"]["albums"] == 9
    assert body["counts"]["tracks"] == 9
    assert "featured_album" not in body
    assert "top_artists" not in body
    assert len(body["top_genres"]) == 0
