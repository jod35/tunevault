import pytest
from sqlalchemy import func, select

from src.api.v1 import Genre, TrackGenre
from src.lib.importer import import_metadata

GENRE_COLLECTION = [
    {"artist": "Adele", "album": "25", "title": "Hello", "filepath": "/m/h.mp3", "genre": "Pop"},
    {
        "artist": "Adele",
        "album": "25",
        "title": "Water Under the Bridge",
        "filepath": "/m/w.mp3",
        "genre": "Pop",
    },
    {
        "artist": "Drake",
        "album": "WATTBA",
        "title": "Jumpman",
        "filepath": "/m/j.mp3",
        "genre": "Rap",
    },
]


async def _count(session, model):
    return await session.scalar(select(func.count()).select_from(model))


@pytest.mark.asyncio
async def test_import_populates_genres(session):
    result = await import_metadata(GENRE_COLLECTION, session, commit=True)

    assert result.genres_created == 2
    assert await _count(session, Genre) == 2
    assert await _count(session, TrackGenre) == 3

    # Re-import is idempotent — no new genres or associations.
    second = await import_metadata(GENRE_COLLECTION, session, commit=True)
    assert second.genres_created == 0
    assert await _count(session, Genre) == 2
    assert await _count(session, TrackGenre) == 3


@pytest.mark.asyncio
async def test_genres_endpoint_with_counts(client, session):
    await import_metadata(GENRE_COLLECTION, session, commit=True)

    response = await client.get("/genres")
    assert response.status_code == 200
    by_name = {genre["name"]: genre for genre in response.json()}
    assert by_name["Pop"]["track_count"] == 2
    assert by_name["Rap"]["track_count"] == 1


@pytest.mark.asyncio
async def test_filter_tracks_by_genre(client, session):
    await import_metadata(GENRE_COLLECTION, session, commit=True)

    response = await client.get("/tracks", params={"genre": "Pop"})
    assert response.status_code == 200
    tracks = response.json()
    assert {t["title"] for t in tracks} == {"Hello", "Water Under the Bridge"}
    assert all(
        "Pop" in [g["name"] for g in t["genres"]] for t in tracks
    )
