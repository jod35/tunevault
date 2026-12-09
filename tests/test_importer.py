import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from src.api.v1 import Album, AlbumArtist, Artist, Track, TrackArtist
from src.lib import importer as importer_module
from src.lib.importer import import_metadata

COLLECTION = [
    {
        "artist": "Adele",
        "album": "25",
        "title": "Hello",
        "filepath": "/m/hello.mp3",
        "tracknumber": "1/11",
    },
    {
        "artist": "Adele",
        "album": "25",
        "title": "Water Under the Bridge",
        "filepath": "/m/wutb.mp3",
        "tracknumber": "3/11",
        "release_date": "2015-11-20",
    },
    {
        "artist": "Drake feat Future",
        "album": "What a Time to Be Alive",
        "title": "Jumpman",
        "filepath": "/m/jumpman.mp3",
        "tracknumber": "5/14",
    },
    {
        "artist": None,
        "album": None,
        "title": None,
        "filepath": "/m/nometa.flac",
    },
]


async def _count(session, model):
    return await session.scalar(select(func.count()).select_from(model))


async def _tracks_by_path(session):
    result = await session.execute(
        select(Track).options(selectinload(Track.artist_credits))
    )
    return {t.file_path: t for t in result.scalars()}


@pytest.mark.asyncio
async def test_import_collection(session):
    result = await import_metadata(COLLECTION, session, commit=True)

    assert result.tracks_scanned == 4
    assert result.artists_created == 2
    assert result.albums_created == 2
    assert result.tracks_created == 4
    assert result.associations_created == 5  # 2 album-artist + 3 track-artist

    assert await _count(session, Artist) == 2
    assert await _count(session, Album) == 2
    assert await _count(session, Track) == 4
    assert await _count(session, TrackArtist) == 3
    assert await _count(session, AlbumArtist) == 2


@pytest.mark.asyncio
async def test_reimport_is_idempotent(session):
    await import_metadata(COLLECTION, session, commit=True)
    result = await import_metadata(COLLECTION, session, commit=True)

    assert result.artists_created == 0
    assert result.albums_created == 0
    assert result.tracks_created == 0
    assert result.associations_created == 0
    assert result.tracks_updated == 4

    assert await _count(session, Artist) == 2
    assert await _count(session, Album) == 2
    assert await _count(session, Track) == 4
    assert await _count(session, TrackArtist) == 3
    assert await _count(session, AlbumArtist) == 2


@pytest.mark.asyncio
async def test_import_populates_track_technical_metadata(session):
    collection = [
        {
            "artist": "X",
            "album": "LP",
            "title": "T",
            "filepath": "/m/t.mp3",
            "duration": 200.5,
            "file_size": 1024,
            "discnumber": "2/3",
            "tracknumber": "4/10",
        }
    ]

    await import_metadata(collection, session, commit=True)

    track = (await session.execute(select(Track))).scalar_one()
    assert float(track.duration) == pytest.approx(200.5)
    assert track.file_size == 1024
    assert track.disc_number == 2
    assert track.track_number == 4


@pytest.mark.asyncio
async def test_missing_metadata_handled_gracefully(session):
    await import_metadata(COLLECTION, session, commit=True)

    tracks = await _tracks_by_path(session)
    track = tracks["/m/nometa.flac"]
    # Title falls back to the filename stem; no album/artist are invented.
    assert track.title == "nometa"
    assert track.album_id is None
    assert len(track.artist_credits) == 0


@pytest.mark.asyncio
async def test_tracks_reuse_existing_artists_and_albums(session):
    first = COLLECTION[:2]  # Adele / 25
    await import_metadata(first, session, commit=True)

    second = [
        {
            "artist": "Adele",
            "album": "25",
            "title": "Send My Love",
            "filepath": "/m/sml.mp3",
            "tracknumber": "4/11",
        }
    ]
    result = await import_metadata(second, session, commit=True)

    assert result.artists_created == 0  # Adele already exists
    assert result.albums_created == 0  # 25 already exists
    assert result.tracks_created == 1
    assert result.associations_created == 1  # only the new track-artist credit

    assert await _count(session, Artist) == 1
    assert await _count(session, Album) == 1


@pytest.mark.asyncio
async def test_single_detection(session):
    singles = [
        {"artist": "X", "album": "Single A", "title": "S1", "filepath": "/m/s1.mp3"},
        {"artist": "X", "album": "Single B", "title": "S2", "filepath": "/m/s2.mp3"},
    ]
    await import_metadata(singles, session, commit=True)

    albums = (await session.execute(select(Album))).scalars().all()
    types = {a.title: a.release_type for a in albums}
    assert types == {"Single A": "single", "Single B": "single"}

    # A two-track album stays an album.
    multi = [
        {"artist": "Y", "album": "LP", "title": "T1", "filepath": "/m/t1.mp3"},
        {"artist": "Y", "album": "LP", "title": "T2", "filepath": "/m/t2.mp3"},
    ]
    await import_metadata(multi, session, commit=True)
    lp = (await session.execute(select(Album).where(Album.title == "LP"))).scalar_one()
    assert lp.release_type == "album"


@pytest.mark.asyncio
async def test_reimport_preserves_existing_release_type(session):
    collection = [
        {"artist": "X", "album": "EP", "title": "T1", "filepath": "/m/t1.mp3"}
    ]
    await import_metadata(collection, session, commit=True)
    album = (await session.execute(select(Album))).scalar_one()
    assert album.release_type == "single"

    album.release_type = "ep"
    await session.commit()

    await import_metadata(collection, session, commit=True)
    await session.refresh(album)

    assert album.release_type == "ep"


@pytest.mark.asyncio
async def test_compilation_tracks_share_one_album(session):
    compilation = [
        {
            "artist": "Artist A",
            "albumartist": "Various Artists",
            "album": "Compilation",
            "title": "One",
            "filepath": "/m/one.mp3",
        },
        {
            "artist": "Artist B",
            "albumartist": "Various Artists",
            "album": "Compilation",
            "title": "Two",
            "filepath": "/m/two.mp3",
        },
    ]

    result = await import_metadata(compilation, session, commit=True)

    assert result.albums_created == 1
    assert result.artists_created == 3

    albums = (
        await session.execute(
            select(Album).options(
                selectinload(Album.tracks),
                selectinload(Album.artist_credits).selectinload(AlbumArtist.artist),
            )
        )
    ).scalars().all()
    assert len(albums) == 1
    assert len(albums[0].tracks) == 2
    assert [c.artist.name for c in albums[0].artist_credits] == ["Various Artists"]

    tracks = await _tracks_by_path(session)
    assert [c.artist.name for c in tracks["/m/one.mp3"].artist_credits] == ["Artist A"]
    assert [c.artist.name for c in tracks["/m/two.mp3"].artist_credits] == ["Artist B"]


@pytest.mark.asyncio
async def test_track_artist_falls_back_to_album_artist(session):
    collection = [
        {
            "albumartist": "Adele",
            "album": "25",
            "title": "Hello",
            "filepath": "/m/hello.mp3",
        }
    ]

    result = await import_metadata(collection, session, commit=True)

    assert result.artists_created == 1
    track = (await session.execute(
        select(Track).options(selectinload(Track.artist_credits))
    )).scalar_one()
    assert [c.artist.name for c in track.artist_credits] == ["Adele"]


@pytest.mark.asyncio
async def test_reimport_keeps_compilation_grouped(session):
    compilation = [
        {
            "artist": "Artist A",
            "albumartist": "Various Artists",
            "album": "Compilation",
            "title": "One",
            "filepath": "/m/one.mp3",
        },
        {
            "artist": "Artist B",
            "albumartist": "Various Artists",
            "album": "Compilation",
            "title": "Two",
            "filepath": "/m/two.mp3",
        },
    ]

    await import_metadata(compilation, session, commit=True)
    result = await import_metadata(compilation, session, commit=True)

    assert result.albums_created == 0
    assert result.artists_created == 0
    assert await _count(session, Album) == 1


@pytest.mark.asyncio
async def test_failed_import_rolls_back(session, monkeypatch):
    original = importer_module._derive_title

    def boom(meta):
        if str(meta.get("filepath", "")).endswith("boom.mp3"):
            raise ValueError("boom")
        return original(meta)

    monkeypatch.setattr(importer_module, "_derive_title", boom)

    collection = [
        *COLLECTION,
        {"artist": "Z", "album": "Zed", "title": "Doomed", "filepath": "/m/boom.mp3"},
    ]

    with pytest.raises(ValueError, match="boom"):
        await import_metadata(collection, session, commit=True)

    # Nothing from the failed import should be persisted.
    assert await _count(session, Artist) == 0
    assert await _count(session, Album) == 0
    assert await _count(session, Track) == 0
    assert await _count(session, TrackArtist) == 0
    assert await _count(session, AlbumArtist) == 0
