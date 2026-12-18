from fastapi import APIRouter

from src.api.v1.albums.routes import router as albums_router
from src.api.v1.artists.routes import router as artists_router
from src.api.v1.genres.routes import router as genres_router
from src.api.v1.library.routes import router as library_router
from src.api.v1.playlists.routes import router as playlists_router
from src.api.v1.tracks.routes import router as tracks_router

api_router = APIRouter()
api_router.include_router(artists_router)
api_router.include_router(albums_router)
api_router.include_router(tracks_router)
api_router.include_router(library_router)
api_router.include_router(genres_router)
api_router.include_router(playlists_router)
