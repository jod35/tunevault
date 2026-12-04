from fastapi import FastAPI

from src.db.setup import alchemy
from src.api.v1 import Artist, Album,Track, TrackArtist, AlbumArtist

app = FastAPI()


alchemy.init_app(app)

@app.get('/')
async def ping() -> dict:
    return {"message": "pong"}