import pytest
import pytest_asyncio
from advanced_alchemy.extensions.fastapi import (
    AsyncSessionConfig,
    SQLAlchemyAsyncConfig,
)

# Import the models so their metadata is registered with advanced_alchemy.
from src.api.v1 import Album, AlbumArtist, Artist, Track, TrackArtist  # noqa: F401


@pytest.fixture
def db_url(tmp_path):
    return f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"


@pytest_asyncio.fixture
async def config(db_url):
    database_config = SQLAlchemyAsyncConfig(
        connection_string=db_url,
        session_config=AsyncSessionConfig(expire_on_commit=False),
    )
    await database_config.create_all_metadata()
    yield database_config
    await database_config.close_engine()


@pytest_asyncio.fixture
async def session_factory(config):
    return config.create_session_maker()


@pytest_asyncio.fixture
async def session(session_factory):
    async with session_factory() as db_session:
        yield db_session


@pytest_asyncio.fixture
async def client(session_factory):
    from pathlib import Path

    from fastapi import FastAPI
    from fastapi.staticfiles import StaticFiles
    from httpx import ASGITransport, AsyncClient

    from src.api.v1.albums.routes import album_service as album_service_dep
    from src.api.v1.albums.service import _LOAD as ALBUM_LOAD
    from src.api.v1.albums.service import AlbumService
    from src.api.v1.artists.routes import artist_service as artist_service_dep
    from src.api.v1.artists.service import _LOAD as ARTIST_LOAD
    from src.api.v1.artists.service import ArtistService
    from src.api.v1.deps import get_db
    from src.api.v1.genres.routes import genre_service as genre_service_dep
    from src.api.v1.genres.service import GenreService
    from src.api.v1.router import api_router
    from src.api.v1.tracks.routes import track_service as track_service_dep
    from src.api.v1.tracks.service import _LOAD as TRACK_LOAD
    from src.api.v1.tracks.service import TrackService
    from src.web.routes import web_router

    app = FastAPI()
    app.include_router(api_router)

    static_dir = Path(__file__).resolve().parent.parent / "src" / "web" / "static"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
    app.include_router(web_router)

    async def override_get_db():
        async with session_factory() as db_session:
            yield db_session

    async def make_service_override(service_cls, load):
        # Emulate the production commit_mode="autocommit" request lifecycle:
        # the session is committed after each request completes.
        async def _factory():
            async with session_factory() as db_session:
                yield service_cls(db_session, load=list(load))
                try:
                    await db_session.commit()
                except Exception:  # noqa: BLE001
                    await db_session.rollback()

        return _factory

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[artist_service_dep] = await make_service_override(
        ArtistService, ARTIST_LOAD
    )
    app.dependency_overrides[album_service_dep] = await make_service_override(
        AlbumService, ALBUM_LOAD
    )
    app.dependency_overrides[track_service_dep] = await make_service_override(
        TrackService, TRACK_LOAD
    )
    app.dependency_overrides[genre_service_dep] = await make_service_override(
        GenreService, []
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
