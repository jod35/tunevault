from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

web_router = APIRouter()

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


@web_router.get("/", name="home")
async def home(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request=request, name="index.html")


@web_router.get("/ping")
async def ping() -> dict[str, str]:
    return {"message": "pong"}
