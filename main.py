import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.api.v1.router import api_router
from src.config import settings
from src.db.setup import alchemy, sqlal_config
from src.lib.importer import run_importer
from src.lib.main import scan_command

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


app = FastAPI(lifespan=lifespan)


alchemy.init_app(app)

app.include_router(api_router)


@app.get("/")
async def ping() -> dict:
    return {"message": "pong"}
