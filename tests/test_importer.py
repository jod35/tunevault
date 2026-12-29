import threading

import pytest
from sqlalchemy import select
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


async def _tracks_by_path(session):
    result = await session.execute(
        select(Track).options(selectinload(Track.artist_credits))
    )
    return {t.file_path: t for t in result.scalars()}


@pytest.mark.asyncio
async def test_import_scans_track_iterable_off_event_loop(session):
    worker_threads = []

    def tracks():
        worker_threads.append(threading.get_ident())
        yield {
            "artist": "X",
            "album": "LP",
            "title": "T",
            "filepath": "/m/t.mp3",
        }

    result = await import_metadata(tracks(), session, commit=True)

    assert result.tracks_created == 1
    assert worker_threads and worker_threads[0] != threading.get_ident()


@pytest.mark.asyncio
async def test_import_collection(session, count_rows):
    result = await import_metadata(COLLECTION, session, commit=True)

    assert result.tracks_scanned == 4
    assert result.artists_created == 3  # Adele, Drake, Future
    assert result.albums_created == 2
    assert result.tracks_created == 4
    # 4 track-artist credits (Adele x2, Drake+Future) + 2 album-artist credits.
    assert result.associations_created == 6

    assert await count_rows(Artist) == 3
    assert await count_rows(Album) == 2
    assert await count_rows(Track) == 4
    assert await count_rows(TrackArtist) == 4
    assert await count_rows(AlbumArtist) == 2


@pytest.mark.asyncio
async def test_reimport_is_idempotent(session, count_rows):
    await import_metadata(COLLECTION, session, commit=True)
    result = await import_metadata(COLLECTION, session, commit=True)

    assert result.artists_created == 0
    assert result.albums_created == 0
    assert result.tracks_created == 0
    assert result.associations_created == 0
    assert result.tracks_updated == 4

    assert await count_rows(Artist) == 3
    assert await count_rows(Album) == 2
    assert await count_rows(Track) == 4
    assert await count_rows(TrackArtist) == 4
    assert await count_rows(AlbumArtist) == 2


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
async def test_import_keeps_multiple_discs_in_one_album(session, count_rows):
    collection = [
        {
            "artist": "X",
            "album": "Double LP",
            "title": "First on Disc 1",
            "filepath": "/m/d1t1.mp3",
            "discnumber": "1/2",
            "tracknumber": "1/10",
        },
        {
            "artist": "X",
            "album": "Double LP",
            "title": "Second on Disc 1",
            "filepath": "/m/d1t2.mp3",
            "discnumber": "1/2",
            "tracknumber": "2/10",
        },
        {
            "artist": "X",
            "album": "Double LP",
            "title": "First on Disc 2",
            "filepath": "/m/d2t1.mp3",
            "discnumber": "2/2",
            "tracknumber": "1/8",
        },
    ]

    await import_metadata(collection, session, commit=True)

    assert await count_rows(Album) == 1
    tracks = await _tracks_by_path(session)
    d1t1 = tracks["/m/d1t1.mp3"]
    d1t2 = tracks["/m/d1t2.mp3"]
    d2t1 = tracks["/m/d2t1.mp3"]
    assert (d1t1.disc_number, d1t1.track_number) == (1, 1)
    assert (d1t2.disc_number, d1t2.track_number) == (1, 2)
    assert (d2t1.disc_number, d2t1.track_number) == (2, 1)


@pytest.mark.asyncio
async def test_reimport_updates_and_clears_disc_and_track_numbers(session):
    base = {
        "artist": "X",
        "album": "LP",
        "title": "T",
        "filepath": "/m/t.mp3",
    }
    await import_metadata(
        [{**base, "discnumber": "2/3", "tracknumber": "4/10"}],
        session,
        commit=True,
    )
    track = (await session.execute(select(Track))).scalar_one()
    assert (track.disc_number, track.track_number) == (2, 4)

    await import_metadata(
        [{**base, "discnumber": "1/2", "tracknumber": "7/10"}],
        session,
        commit=True,
    )
    assert (track.disc_number, track.track_number) == (1, 7)

    await import_metadata([base], session, commit=True)
    assert track.disc_number is None
    assert track.track_number is None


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
async def test_tracks_reuse_existing_artists_and_albums(session, count_rows):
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

    assert await count_rows(Artist) == 1
    assert await count_rows(Album) == 1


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
async def test_reimport_keeps_compilation_grouped(session, count_rows):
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
    assert await count_rows(Album) == 1


@pytest.mark.asyncio
async def test_failed_import_rolls_back(session, monkeypatch, count_rows):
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
    assert await count_rows(Artist) == 0
    assert await count_rows(Album) == 0
    assert await count_rows(Track) == 0
    assert await count_rows(TrackArtist) == 0
    assert await count_rows(AlbumArtist) == 0


@pytest.mark.asyncio
async def test_import_splits_featured_artists_with_roles(session):
    collection = [
        {
            "artist": "Drake feat Future",
            "album": "What a Time to Be Alive",
            "title": "Jumpman",
            "filepath": "/m/jumpman.mp3",
        }
    ]

    result = await import_metadata(collection, session, commit=True)

    assert result.artists_created == 2
    artists = {a.name: a for a in (await session.scalars(select(Artist))).all()}
    assert set(artists) == {"Drake", "Future"}

    track = (
        await session.execute(select(Track).options(selectinload(Track.artist_credits)))
    ).scalars().one()
    credits = sorted(
        ((c.artist.name, c.role, c.position) for c in track.artist_credits),
        key=lambda x: x[2],
    )
    assert credits == [
        ("Drake", "primary", 1),
        ("Future", "featured", 2),
    ]

    album = (await session.scalars(select(Album))).one()
    album_credits = sorted(
        ((c.artist.name, c.role, c.position) for c in album.artist_credits),
        key=lambda x: x[2],
    )
    assert album_credits == [("Drake", "primary", 1)]


@pytest.mark.asyncio
async def test_album_grouping_uses_primary_artist(session):
    collection = [
        {
            "artist": "Kendrick Lamar",
            "albumartist": "Kendrick Lamar",
            "album": "DAMN.",
            "title": "BLOOD.",
            "filepath": "/m/blood.mp3",
        },
        {
            "artist": "Kendrick Lamar ft. Rihanna",
            "albumartist": "Kendrick Lamar ft. Rihanna",
            "album": "DAMN.",
            "title": "LOYALTY.",
            "filepath": "/m/loyalty.mp3",
        },
        {
            "artist": "Kendrick Lamar ft. U2",
            "albumartist": "Kendrick Lamar ft. U2",
            "album": "DAMN.",
            "title": "XXX.",
            "filepath": "/m/xxx.mp3",
        },
    ]

    result = await import_metadata(collection, session, commit=True)

    # One album, grouped under the true primary artist (Kendrick Lamar).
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
    assert len(albums[0].tracks) == 3
    assert [c.artist.name for c in albums[0].artist_credits] == ["Kendrick Lamar"]

    tracks = await _tracks_by_path(session)
    assert [c.artist.name for c in tracks["/m/blood.mp3"].artist_credits] == [
        "Kendrick Lamar"
    ]
    assert [c.artist.name for c in tracks["/m/loyalty.mp3"].artist_credits] == [
        "Kendrick Lamar",
        "Rihanna",
    ]
    assert [c.artist.name for c in tracks["/m/xxx.mp3"].artist_credits] == [
        "Kendrick Lamar",
        "U2",
    ]


@pytest.mark.asyncio
async def test_reimport_cleans_legacy_combined_artists(session):
    # Simulate data created before splitting: one combined artist credited on
    # both the track and the album.
    legacy_artist = Artist(name="Kendrick Lamar ft. Rihanna")
    album = Album(title="DAMN.", release_type="album")
    session.add_all([legacy_artist, album])
    await session.flush()
    session.add(
        AlbumArtist(
            album_id=album.id,
            artist_id=legacy_artist.id,
            role="primary",
            position=1,
        )
    )
    track = Track(title="LOYALTY.", file_path="/m/loyalty.mp3", album=album)
    session.add(track)
    await session.flush()
    session.add(
        TrackArtist(
            track_id=track.id,
            artist_id=legacy_artist.id,
            role="primary",
            position=1,
        )
    )
    await session.commit()

    result = await import_metadata(
        [
            {
                "artist": "Kendrick Lamar ft. Rihanna",
                "album": "DAMN.",
                "title": "LOYALTY.",
                "filepath": "/m/loyalty.mp3",
            }
        ],
        session,
        commit=True,
    )

    assert result.albums_deleted == 1
    assert result.artists_deleted == 1

    artists = {a.name for a in (await session.scalars(select(Artist))).all()}
    assert artists == {"Kendrick Lamar", "Rihanna"}
    assert len((await session.scalars(select(Album))).all()) == 1
    albums = (
        await session.execute(
            select(Album).options(
                selectinload(Album.artist_credits).selectinload(AlbumArtist.artist)
            )
        )
    ).scalars().all()
    assert [c.artist.name for c in albums[0].artist_credits] == ["Kendrick Lamar"]


@pytest.mark.asyncio
async def test_reimport_merges_duplicate_albums(session):
    # Three separate albums each with the same title but a different combined
    # album artist (a common state before splitting).
    for i, albumartist in enumerate(
        ["Kendrick Lamar", "Kendrick Lamar ft. Rihanna", "Kendrick Lamar ft. U2"]
    ):
        album = Album(title="DAMN.", release_type="album")
        session.add(album)
        await session.flush()
        artist = Artist(name=albumartist)
        session.add(artist)
        await session.flush()
        session.add(AlbumArtist(album_id=album.id, artist_id=artist.id, role="primary", position=1))
        track = Track(
            title=f"Track {i}",
            file_path=f"/m/track{i}.mp3",
            album=album,
        )
        session.add(track)
        await session.flush()
        session.add(TrackArtist(track_id=track.id, artist_id=artist.id, role="primary", position=1))
    await session.commit()

    collection = [
        {"artist": albumartist, "album": "DAMN.", "title": f"Track {i}", "filepath": f"/m/track{i}.mp3"}
        for i, albumartist in enumerate(
            ["Kendrick Lamar", "Kendrick Lamar ft. Rihanna", "Kendrick Lamar ft. U2"]
        )
    ]
    result = await import_metadata(collection, session, commit=True)

    assert result.albums_deleted == 2
    assert len((await session.scalars(select(Album))).all()) == 1


async def _make_audio(tmp_path, name):
    path = tmp_path / name
    path.write_bytes(b"audio")
    return str(path)


@pytest.mark.asyncio
async def test_directory_scan_deletes_missing_tracks(session, tmp_path, count_rows):
    from src.api.v1 import Genre, Playlist

    hello = await _make_audio(tmp_path, "hello.mp3")
    wutb = await _make_audio(tmp_path, "wutb.mp3")
    collection = [
        {
            "artist": "Adele",
            "album": "25",
            "title": "Hello",
            "filepath": hello,
            "genre": "Pop",
        },
        {
            "artist": "Adele",
            "album": "25",
            "title": "Water Under the Bridge",
            "filepath": wutb,
            "genre": "Pop",
        },
    ]
    await import_metadata(collection, session, commit=True)

    track = (await session.execute(select(Track).where(Track.file_path == hello))).scalar_one()
    session.add(Playlist(name="Mix", entries=[]))
    playlist = (await session.execute(select(Playlist))).scalar_one()
    from src.api.v1 import PlaylistTrack

    session.add(PlaylistTrack(playlist_id=playlist.id, track_id=track.id, position=0))
    await session.commit()

    import os

    os.remove(hello)
    result = await import_metadata(
        collection[1:], session, commit=True, directory=str(tmp_path)
    )

    assert result.tracks_deleted == 1
    assert result.tracks_scanned == 1
    assert await count_rows(Track) == 1
    assert await count_rows(PlaylistTrack) == 0
    assert await count_rows(Album) == 1
    assert await count_rows(Artist) == 1
    assert await count_rows(Genre) == 1
    tracks = await _tracks_by_path(session)
    assert list(tracks) == [wutb]


@pytest.mark.asyncio
async def test_directory_scan_deletes_empty_album_artist_genre_and_artwork(
    session, tmp_path, monkeypatch, count_rows
):
    from src.api.v1 import Genre
    from src.core.config import settings

    art_dir = tmp_path / "artwork"
    art_dir.mkdir()
    art_file = art_dir / "cover.jpg"
    art_file.write_bytes(b"img")
    monkeypatch.setattr(settings, "ARTWORK_DIR", str(art_dir))

    path = await _make_audio(tmp_path, "only.mp3")
    collection = [
        {
            "artist": "Solo",
            "album": "Only Album",
            "title": "Only",
            "filepath": path,
            "genre": "Rock",
        }
    ]
    await import_metadata(collection, session, commit=True)
    album = (await session.execute(select(Album))).scalar_one()
    album.artwork_path = str(art_file)
    await session.commit()

    import os

    os.remove(path)
    result = await import_metadata([], session, commit=True, directory=str(tmp_path))

    assert result.tracks_deleted == 1
    assert result.albums_deleted == 1
    assert result.artists_deleted == 1
    assert result.genres_deleted == 1
    assert await count_rows(Track) == 0
    assert await count_rows(Album) == 0
    assert await count_rows(Artist) == 0
    assert await count_rows(Genre) == 0
    assert not art_file.exists()


@pytest.mark.asyncio
async def test_directory_scan_keeps_tracks_outside_directory_and_unreadable_files(
    session, tmp_path
):
    inside_dir = tmp_path / "music"
    inside_dir.mkdir()
    other_dir = tmp_path / "other"
    other_dir.mkdir()
    present = await _make_audio(inside_dir, "present.mp3")
    unreadable = await _make_audio(inside_dir, "broken.mp3")
    outside = await _make_audio(other_dir, "outside.mp3")
    collection = [
        {"artist": "A", "album": "LP", "title": "Present", "filepath": present},
        {"artist": "A", "album": "LP", "title": "Broken", "filepath": unreadable},
        {"artist": "A", "album": "LP", "title": "Outside", "filepath": outside},
    ]
    await import_metadata(collection, session, commit=True)

    # Import only the readable file; broken.mp3 still exists on disk (scanner
    # skipped it) and outside.mp3 is not under the scanned directory.
    result = await import_metadata(
        collection[:1], session, commit=True, directory=str(inside_dir)
    )

    assert result.tracks_deleted == 0
    paths = set((await _tracks_by_path(session)).keys())
    assert paths == {present, unreadable, outside}


@pytest.mark.asyncio
async def test_explicit_import_without_directory_never_prunes(
    session, tmp_path, count_rows
):
    path = await _make_audio(tmp_path, "gone.mp3")
    collection = [
        {"artist": "A", "album": "LP", "title": "Gone", "filepath": path}
    ]
    await import_metadata(collection, session, commit=True)

    import os

    os.remove(path)
    result = await import_metadata([], session, commit=True)

    assert result.tracks_deleted == 0
    assert await count_rows(Track) == 1
