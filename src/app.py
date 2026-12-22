from contextlib import asynccontextmanager
from pathlib import Path

from advanced_alchemy.exceptions import IntegrityError as AlchemyIntegrityError
from advanced_alchemy.exceptions import NotFoundError
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError as SQLAlchemyIntegrityError

from src.api.v1.router import api_router
from src.db.setup import alchemy, sqlal_config
from src.web.routes import web_router

STATIC_DIR = Path(__file__).resolve().parent / "web" / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure the database schema exists. Music can be imported from the CLI
    # (`python -m src.cli import`) or refreshed from Settings in the web UI.
    await sqlal_config.create_all_metadata()
    yield


async def not_found_handler(request: Request, exc: NotFoundError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": exc.detail or "Resource not found"},
    )


async def integrity_handler(request: Request, exc: Exception) -> JSONResponse:
    detail = getattr(exc, "detail", None) or "Request conflicts with existing data"
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": detail},
    )


def create_app() -> FastAPI:
    app = FastAPI(
        title="TuneVault",
        version="0.1.0",
        description="A local music library with a FastAPI API and Vue frontend.",
        lifespan=lifespan,
    )

    alchemy.init_app(app)

    app.add_exception_handler(NotFoundError, not_found_handler)
    app.add_exception_handler(AlchemyIntegrityError, integrity_handler)
    app.add_exception_handler(SQLAlchemyIntegrityError, integrity_handler)

    app.include_router(api_router)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(web_router)
    return app
