import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from src.api.v1.router import api_router
from src.config import settings
from src.db.setup import alchemy, sqlal_config
from src.lib.importer import run_importer
from src.lib.main import scan_command
from src.web.routes import web_router

STATIC_DIR = Path(__file__).resolve().parent / "web" / "static"

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize the library on startup:
    #  1. Ensure the database schema exists.
    #  2. Scan the music directory and extract metadata into a JSON snapshot.
    #  3. Populate PostgreSQL from that metadata file.
    try:
        await sqlal_config.create_all_metadata()
        scan_command()
        result = await run_importer(metadata_file=settings.METADATA_FILE)
        logger.info(
            "Library import complete: %s tracks scanned (%s created, %s updated)",
            result.tracks_scanned,
            result.tracks_created,
            result.tracks_updated,
        )
    except Exception:
        logger.exception("Library initialization failed")

    yield

    # Cleanup resources when the server shuts down.


def create_app() -> FastAPI:
    app = FastAPI(lifespan=lifespan)

    alchemy.init_app(app)

    app.include_router(api_router)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(web_router)
    return app
