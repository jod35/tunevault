import pytest
from advanced_alchemy.exceptions import NotFoundError
from advanced_alchemy.filters import CollectionFilter, LimitOffset, SearchFilter

from src.api.v1.albums.schemas import AlbumCreate, AlbumUpdate
from src.api.v1.albums.service import _LOAD as ALBUM_LOAD
from src.api.v1.albums.service import AlbumService
from src.api.v1.artists.schemas import ArtistCreate, ArtistUpdate
from src.api.v1.artists.service import _LOAD as ARTIST_LOAD
from src.api.v1.artists.service import ArtistService
from src.api.v1.tracks.schemas import TrackCreate, TrackUpdate
from src.api.v1.tracks.service import _LOAD as TRACK_LOAD
from src.api.v1.tracks.service import TrackService


@pytest.mark.asyncio
async def test_artist_crud(session):
    service = ArtistService(session, load=list(ARTIST_LOAD))
    created = await service.create(
        ArtistCreate(name="Adele", biography="Singer").model_dump(), auto_commit=True
    )
    assert created.name == "Adele"
    fetched = await service.get(created.id)
    assert fetched.biography == "Singer"
    assert fetched.album_credits == []
    assert fetched.track_credits == []

    updated = await service.update(
        ArtistUpdate(biography="Grammy winner").model_dump(exclude_unset=True),
        item_id=created.id,
        auto_commit=True,
    )
    assert updated.name == "Adele"  # name untouched by partial update
    assert updated.biography == "Grammy winner"

    await service.delete(created.id, auto_commit=True)
    with pytest.raises(NotFoundError):
        await service.get(created.id)


@pytest.mark.asyncio
async def test_artist_service_list_search_and_pagination(session):
    service = ArtistService(session, load=list(ARTIST_LOAD))
    for name in ["Adele", "Alicia Keys", "Beyonce"]:
        await service.create(ArtistCreate(name=name).model_dump(), auto_commit=True)

    artists, total = await service.get_many_and_count(
        SearchFilter(field_name="name", value="A", ignore_case=True),
        LimitOffset(limit=20, offset=0),
    )
    assert total == 2
    assert {a.name for a in artists} == {"Adele", "Alicia Keys"}

    _, total = await service.get_many_and_count(LimitOffset(limit=1, offset=1))
    assert total == 3


@pytest.mark.asyncio
async def test_album_crud_with_tracks(session, session_factory):
    album_service = AlbumService(session, load=list(ALBUM_LOAD))
    track_service = TrackService(session, load=list(TRACK_LOAD))

    album = await album_service.create(
        AlbumCreate(title="25", release_type="album").model_dump(), auto_commit=True
    )
    assert album.title == "25"

    track = await track_service.create(
        TrackCreate(title="Hello", file_path="/m/hello.mp3", album_id=album.id).model_dump(),
        auto_commit=True,
    )
    assert track.album_id == album.id

    # Read back in a fresh session, as a separate request would.
    async with session_factory() as read_session:
        read_service = AlbumService(read_session, load=list(ALBUM_LOAD))
        fetched = await read_service.get(album.id)
        assert [t.title for t in fetched.tracks] == ["Hello"]

    updated = await album_service.update(
        AlbumUpdate(artwork_path="/art/25.jpg").model_dump(exclude_unset=True),
        item_id=album.id,
        auto_commit=True,
    )
    assert updated.artwork_path == "/art/25.jpg"

    await album_service.delete(album.id, auto_commit=True)
    detached = await track_service.get(track.id)
    assert detached.album_id is None


@pytest.mark.asyncio
async def test_album_list_filters(session):
    service = AlbumService(session, load=list(ALBUM_LOAD))
    await service.create(AlbumCreate(title="25", release_type="album").model_dump(), auto_commit=True)
    await service.create(AlbumCreate(title="Hello", release_type="single").model_dump(), auto_commit=True)

    by_type, total = await service.get_many_and_count(
        CollectionFilter(field_name="release_type", values=["single"]),
        LimitOffset(limit=20, offset=0),
    )
    assert total == 1
    assert by_type[0].title == "Hello"

    by_search, total = await service.get_many_and_count(
        SearchFilter(field_name="title", value="2", ignore_case=True),
        LimitOffset(limit=20, offset=0),
    )
    assert total == 1
    assert by_search[0].title == "25"


@pytest.mark.asyncio
async def test_track_crud(session):
    service = TrackService(session, load=list(TRACK_LOAD))
    track = await service.create(
        TrackCreate(title="Hello", file_path="/m/hello.mp3", track_number=1).model_dump(),
        auto_commit=True,
    )
    assert track.title == "Hello"
    assert (await service.get(track.id)).duration is None

    updated = await service.update(
        TrackUpdate(track_number=2, file_size=1024).model_dump(exclude_unset=True),
        item_id=track.id,
        auto_commit=True,
    )
    assert updated.track_number == 2
    assert updated.file_size == 1024

    await service.delete(track.id, auto_commit=True)
    with pytest.raises(NotFoundError):
        await service.get(track.id)


@pytest.mark.asyncio
async def test_track_list_filters(session):
    album_service = AlbumService(session, load=list(ALBUM_LOAD))
    track_service = TrackService(session, load=list(TRACK_LOAD))

    album = await album_service.create(
        AlbumCreate(title="25").model_dump(), auto_commit=True
    )
    await track_service.create(
        TrackCreate(title="Hello", file_path="/m/hello.mp3", album_id=album.id).model_dump(),
        auto_commit=True,
    )
    await track_service.create(
        TrackCreate(title="World", file_path="/m/world.mp3").model_dump(), auto_commit=True
    )

    by_album, total = await track_service.get_many_and_count(
        CollectionFilter(field_name="album_id", values=[album.id]),
        LimitOffset(limit=20, offset=0),
    )
    assert total == 1
    assert by_album[0].title == "Hello"

    by_search, total = await track_service.get_many_and_count(
        SearchFilter(field_name="title", value="Wor", ignore_case=True),
        LimitOffset(limit=20, offset=0),
    )
    assert total == 1
    assert by_search[0].title == "World"


@pytest.mark.asyncio
async def test_relational_artist_filters(session, session_factory):
    from src.lib.importer import import_metadata

    collection = [
        {"artist": "Adele", "album": "25", "title": "Hello", "filepath": "/m/hello.mp3"},
        {
            "artist": "Adele",
            "album": "25",
            "title": "Water Under the Bridge",
            "filepath": "/m/wutb.mp3",
        },
    ]
    await import_metadata(collection, session, commit=True)

    async with session_factory() as read_session:
        album_service = AlbumService(read_session, load=list(ALBUM_LOAD))
        albums, total = await album_service.list_by_artist("Adele")
        assert total == 1
        assert albums[0].title == "25"

        track_service = TrackService(read_session, load=list(TRACK_LOAD))
        tracks, total = await track_service.list_filtered(artist="adele")
        assert total == 2
        assert {t.title for t in tracks} == {"Hello", "Water Under the Bridge"}
