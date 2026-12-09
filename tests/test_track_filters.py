import pytest
from sqlalchemy import select

from src.api.v1 import Album, Artist, Track, TrackArtist
from src.lib.importer import import_metadata

COLLECTION = [
    {
        "artist": "Adele",
        "album": "25",
        "title": "Hello",
        "filepath": "/m/hello.mp3",
        "genre": "Pop",
    },
    {
        "artist": "Adele",
        "album": "25",
        "title": "Water Under the Bridge",
        "filepath": "/m/water.mp3",
        "genre": "Pop",
    },
    {
        "artist": "Drake",
        "album": "Views",
        "title": "One Dance",
        "filepath": "/m/one-dance.mp3",
        "genre": "Rap",
    },
]


@pytest.mark.asyncio
async def test_track_search_composes_with_genre_and_artist(client, session):
    await import_metadata(COLLECTION, session, commit=True)

    r = await client.get("/tracks", params={"genre": "Pop", "search": "Water"})
    assert r.status_code == 200
    assert [t["title"] for t in r.json()] == ["Water Under the Bridge"]

    r = await client.get("/tracks", params={"artist": "Adele", "search": "Hello"})
    assert r.status_code == 200
    assert [t["title"] for t in r.json()] == ["Hello"]


@pytest.mark.asyncio
async def test_track_filters_compose(client, session):
    await import_metadata(COLLECTION, session, commit=True)
    album_id = await session.scalar(select(Album.id).where(Album.title == "25"))

    r = await client.get(
        "/tracks",
        params={
            "artist": "Adele",
            "genre": "Pop",
            "album_id": str(album_id),
            "search": "Hello",
        },
    )

    assert r.status_code == 200
    assert [t["title"] for t in r.json()] == ["Hello"]


@pytest.mark.asyncio
async def test_artist_filter_does_not_duplicate_tracks(client, session):
    await import_metadata(COLLECTION, session, commit=True)
    hello_id = await session.scalar(select(Track.id).where(Track.title == "Hello"))

    tribute = Artist(name="Adele Tribute")
    session.add(tribute)
    await session.flush()
    session.add(
        TrackArtist(
            track_id=hello_id,
            artist_id=tribute.id,
            role="featured",
            position=2,
        )
    )
    await session.commit()

    r = await client.get("/tracks", params={"artist": "Adele", "limit": 2})

    assert r.status_code == 200
    titles = [t["title"] for t in r.json()]
    assert len(titles) == 2
    assert set(titles) == {"Hello", "Water Under the Bridge"}


@pytest.mark.asyncio
async def test_track_list_is_ordered_by_title(client, session):
    await import_metadata(
        [
            {"artist": "X", "title": "Zeta", "filepath": "/m/z.mp3"},
            {"artist": "X", "title": "Alpha", "filepath": "/m/a.mp3"},
            {"artist": "X", "title": "Mu", "filepath": "/m/m.mp3"},
        ],
        session,
        commit=True,
    )

    r = await client.get("/tracks")

    assert r.status_code == 200
    assert [t["title"] for t in r.json()] == ["Alpha", "Mu", "Zeta"]


@pytest.mark.asyncio
async def test_track_search_treats_wildcards_literally(client, session):
    await import_metadata(
        [
            {"artist": "X", "title": "100% Pure", "filepath": "/m/a.mp3"},
            {"artist": "X", "title": "100 Pure", "filepath": "/m/b.mp3"},
        ],
        session,
        commit=True,
    )

    r = await client.get("/tracks", params={"search": "100%"})

    assert r.status_code == 200
    assert [t["title"] for t in r.json()] == ["100% Pure"]
