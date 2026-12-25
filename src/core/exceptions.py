from advanced_alchemy.exceptions import NotFoundError
from fastapi import Request, status
from fastapi.responses import JSONResponse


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
