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


@pytest.mark.asyncio
async def test_combined_genre_tag_splits_into_multiple_genres(session):
    collection = [
        {
            "artist": "Adele",
            "album": "25",
            "title": "Hello",
            "filepath": "/m/h.mp3",
            "genre": "Pop / Soul; pop",
        }
    ]

    result = await import_metadata(collection, session, commit=True)

    assert result.genres_created == 2
    assert await _count(session, Genre) == 2
    assert await _count(session, TrackGenre) == 2
    names = sorted(g.name for g in (await session.scalars(select(Genre))).all())
    assert names == ["Pop", "Soul"]


@pytest.mark.asyncio
async def test_genre_tag_list_imports_all_genres(session):
    collection = [
        {
            "artist": "Adele",
            "album": "25",
            "title": "Hello",
            "filepath": "/m/h.mp3",
            "genres": ["Pop", "Soul / Funk"],
        }
    ]

    result = await import_metadata(collection, session, commit=True)

    assert result.genres_created == 3
    assert await _count(session, TrackGenre) == 3


@pytest.mark.asyncio
async def test_reimport_reconciles_genres_and_removes_orphans(session):
    first = [
        {
            "artist": "Adele",
            "album": "25",
            "title": "Hello",
            "filepath": "/m/h.mp3",
            "genre": "Pop / Soul",
        },
        {
            "artist": "Drake",
            "album": "WATTBA",
            "title": "Jumpman",
            "filepath": "/m/j.mp3",
            "genre": "Pop",
        },
    ]
    await import_metadata(first, session, commit=True)

    second = [
        {
            "artist": "Adele",
            "album": "25",
            "title": "Hello",
            "filepath": "/m/h.mp3",
            "genre": "Pop / Rock",
        },
        {
            "artist": "Drake",
            "album": "WATTBA",
            "title": "Jumpman",
            "filepath": "/m/j.mp3",
            "genre": "Pop",
        },
    ]
    result = await import_metadata(second, session, commit=True)

    # Soul is no longer used; Rock is new; Pop and the shared association stay.
    assert result.genres_created == 1
    assert result.genres_deleted == 1
    assert result.associations_created == 1
    names = sorted(g.name for g in (await session.scalars(select(Genre))).all())
    assert names == ["Pop", "Rock"]
    assert await _count(session, TrackGenre) == 3


@pytest.mark.asyncio
async def test_existing_combined_genres_are_split_preserving_associations(session):
    from src.api.v1 import Track

    # Seed legacy data with combined genres and an existing split genre.
    synthwave = Genre(name="Synthwave")
    legacy = Genre(name="Synthwave/Darkwave/French Electro")
    complextro = Genre(name="Complextro/French Electro")
    session.add_all([synthwave, legacy, complextro])
    await session.flush()

    tracks = [
        Track(title="One", file_path="/m/one.mp3"),
        Track(title="Two", file_path="/m/two.mp3"),
    ]
    session.add_all(tracks)
    await session.flush()
    session.add_all(
        [
            TrackGenre(track_id=tracks[0].id, genre_id=legacy.id),
            TrackGenre(track_id=tracks[1].id, genre_id=legacy.id),
            TrackGenre(track_id=tracks[0].id, genre_id=complextro.id),
            TrackGenre(track_id=tracks[0].id, genre_id=synthwave.id),
        ]
    )
    await session.commit()
    synthwave_id = synthwave.id

    result = await import_metadata([], session, commit=True)

    assert result.genres_deleted == 2
    # Synthwave already existed; Darkwave, French Electro and Complextro are new.
    assert result.genres_created == 3
    assert result.associations_created == 6

    genres = {
        g.name: g for g in (await session.scalars(select(Genre))).all()
    }
    assert set(genres) == {
        "Synthwave",
        "Darkwave",
        "French Electro",
        "Complextro",
    }
    assert genres["Synthwave"].id == synthwave_id

    result_rows = (
        await session.execute(
            select(Track.title, Genre.name)
            .join(TrackGenre, TrackGenre.track_id == Track.id)
            .join(Genre, Genre.id == TrackGenre.genre_id)
        )
    ).all()
    associations = {(title, genre) for title, genre in result_rows}
    assert associations == {
        ("One", "Synthwave"),
        ("One", "Darkwave"),
        ("One", "French Electro"),
        ("One", "Complextro"),
        ("Two", "Synthwave"),
        ("Two", "Darkwave"),
        ("Two", "French Electro"),
    }
    assert len(result_rows) == 7
