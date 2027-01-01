import logging
from contextlib import asynccontextmanager
from pathlib import Path

from advanced_alchemy.exceptions import IntegrityError as AlchemyIntegrityError
from advanced_alchemy.exceptions import NotFoundError
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError as SQLAlchemyIntegrityError

from src.api.v1.router import api_router
from src.core.config import settings
from src.core.exceptions import (
    DomainError,
    domain_error_handler,
    integrity_handler,
    not_found_handler,
)
from src.db.setup import alchemy, sqlal_config
from src.lib.library_watcher import LibraryWatcher
from src.web.routes import web_router

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "web" / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure the database schema exists. Music can be imported from the CLI
    # (`python -m src.cli import`) or refreshed from Settings in the web UI.
    await sqlal_config.create_all_metadata()

    # Watch the music folder so newly added files refresh the library
    # automatically (same logic as the Refresh button).
    watcher: LibraryWatcher | None = None
    if settings.WATCH_MUSIC_DIR:
        try:
            watcher = LibraryWatcher(
                session_maker=sqlal_config.create_session_maker(),
                debounce_seconds=settings.WATCH_DEBOUNCE_SECONDS,
                poll_interval_seconds=settings.WATCH_POLL_INTERVAL_SECONDS,
            )
            await watcher.start()
            app.state.library_watcher = watcher
        except Exception:
            logger.warning("Failed to start library watcher", exc_info=True)
            watcher = None

    try:
        yield
    finally:
        if watcher is not None:
            await watcher.stop()
            app.state.library_watcher = None


def create_app() -> FastAPI:
    app = FastAPI(
        title="TuneVault",
        version="0.1.0",
        description="A local music library with a FastAPI API and Vue frontend.",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    app.state.library_watcher = None

    alchemy.init_app(app)

    app.add_exception_handler(NotFoundError, not_found_handler)
    app.add_exception_handler(DomainError, domain_error_handler)
    app.add_exception_handler(AlchemyIntegrityError, integrity_handler)
    app.add_exception_handler(SQLAlchemyIntegrityError, integrity_handler)

    app.include_router(api_router)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(web_router)
    return app
