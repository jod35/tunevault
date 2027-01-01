from advanced_alchemy.exceptions import NotFoundError
from fastapi import Request, status
from fastapi.responses import JSONResponse


class DomainError(Exception):
    """Base error for business-rule failures raised by the service layer."""

    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class ResourceNotFoundError(DomainError):
    status_code = status.HTTP_404_NOT_FOUND


class ForbiddenError(DomainError):
    status_code = status.HTTP_403_FORBIDDEN


class ConflictError(DomainError):
    status_code = status.HTTP_409_CONFLICT


class InvalidRequestError(DomainError):
    status_code = status.HTTP_400_BAD_REQUEST


class ServiceUnavailableError(DomainError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE


class UnprocessableEntityError(DomainError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT


async def not_found_handler(request: Request, exc: NotFoundError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": exc.detail or "Resource not found"},
    )


async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
    )


async def integrity_handler(request: Request, exc: Exception) -> JSONResponse:
    detail = getattr(exc, "detail", None) or "Request conflicts with existing data"
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": detail},
    )
