"""Uniform error envelope and domain exception hierarchy."""

from contextvars import ContextVar

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="unknown")


class ErrorDetail(BaseModel):
    """Standardized API error payload."""

    code: str
    message: str
    request_id: str


class ErrorResponse(BaseModel):
    """Top-level error wrapper."""

    error: ErrorDetail


class AppError(Exception):
    """Base application error mapped to HTTP status and machine-readable code."""

    status_code: int = 400
    code: str = "bad_request"

    def __init__(self, message: str, *, code: str | None = None, status_code: int | None = None):
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code


class NotFoundError(AppError):
    """Resource not found or caller lacks permission (404 prevents existence leaks)."""

    status_code = 404
    code = "not_found"


class UnauthorizedError(AppError):
    """Authentication missing, expired, or invalid."""

    status_code = 401
    code = "unauthorized"


class ForbiddenError(AppError):
    """Action not allowed within a known resource role."""

    status_code = 403
    code = "forbidden"


class ConflictError(AppError):
    """Resource conflict such as duplicate email or slug."""

    status_code = 409
    code = "conflict"


class ValidationAppError(AppError):
    """Business/input validation failure."""

    status_code = 422
    code = "validation_error"


class RateLimitError(AppError):
    """Caller exceeded request rate quota."""

    status_code = 429
    code = "rate_limited"


class ExternalServiceError(AppError):
    """Upstream vector store, object storage, or LLM provider error."""

    status_code = 502
    code = "upstream_error"


def build_error_response(status_code: int, code: str, message: str) -> JSONResponse:
    """Create a JSONResponse matching the single API error contract."""
    payload = ErrorResponse(
        error=ErrorDetail(
            code=code,
            message=message,
            request_id=request_id_ctx.get(),
        )
    )
    return JSONResponse(status_code=status_code, content=payload.model_dump())


def register_exception_handlers(app: FastAPI) -> None:
    """Install uniform exception handlers on FastAPI."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return build_error_response(exc.status_code, exc.code, exc.message)

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        code = "http_error"
        if exc.status_code == 401:
            code = "unauthorized"
        elif exc.status_code == 404:
            code = "not_found"
        elif exc.status_code == 403:
            code = "forbidden"
        return build_error_response(exc.status_code, code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        first_err = exc.errors()[0] if exc.errors() else {}
        loc = ".".join(str(part) for part in first_err.get("loc", []))
        msg = first_err.get("msg", "Invalid request parameters")
        detail = f"{loc}: {msg}" if loc else msg
        return build_error_response(422, "validation_error", detail)

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
        return build_error_response(500, "internal_error", "An internal server error occurred.")
