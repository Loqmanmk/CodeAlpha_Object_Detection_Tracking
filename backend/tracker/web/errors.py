"""One error shape for every failure, and handlers that never leak internals.

Every error response looks like::

    {"error": {"code": "session_not_found", "message": "...", "request_id": "..."}}

Messages are written for people using the dashboard. Stack traces and
exception details only go to the server logs, tagged with the request id.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from tracker.logging_setup import get_logger
from tracker.web.middleware import SECURITY_HEADERS

logger = get_logger(__name__)


class ApiError(Exception):
    """An expected failure with a stable code and a human message."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = dict(headers or {})


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    *,
    details: Sequence[Mapping[str, Any]] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Build the standard error body."""
    body: dict[str, Any] = {
        "code": code,
        "message": message,
        "request_id": _request_id(request),
    }
    if details:
        body["details"] = list(details)
    return JSONResponse({"error": body}, status_code=status_code, headers=dict(headers or {}))


_STATUS_CODES = {
    400: ("bad_request", "The request could not be understood."),
    401: ("unauthorized", "Please sign in to continue."),
    403: ("forbidden", "You are not allowed to do that."),
    404: ("not_found", "We couldn't find what you were looking for."),
    405: ("method_not_allowed", "That action isn't supported here."),
    413: ("too_large", "That file is too large."),
    415: ("unsupported_media_type", "That file type isn't supported."),
    429: ("rate_limited", "Too many requests. Please wait a moment and try again."),
}


async def _api_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)  # noqa: S101 - registered for ApiError only
    return error_response(request, exc.status_code, exc.code, exc.message, headers=exc.headers)


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101
    code, message = _STATUS_CODES.get(exc.status_code, ("error", "Something went wrong."))
    return error_response(request, exc.status_code, code, message, headers=exc.headers)


async def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    # Field path and message only: never echo the submitted input back.
    details = [
        {
            "field": ".".join(str(part) for part in err.get("loc", ()) if part != "body"),
            "message": err.get("msg", "Invalid value"),
        }
        for err in exc.errors()
    ]
    return error_response(
        request, 422, "invalid_request", "Some of the values sent are not valid.", details=details
    )


async def _unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "unhandled_error",
        error=type(exc).__name__,
        path=request.url.path,
        request_id=_request_id(request),
    )
    # This handler runs outside the middleware stack, so add the headers here.
    return error_response(
        request,
        500,
        "internal_error",
        "Something went wrong on our side. Please try again.",
        headers=SECURITY_HEADERS,
    )


def install_error_handlers(app: FastAPI) -> None:
    """Register every handler on ``app``."""
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(Exception, _unhandled_error)
