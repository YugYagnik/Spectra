"""
Consistent JSON error responses.

Every error has the same shape::

    {"error": {"status": 422, "code": "invalid_input",
               "message": "Human-readable explanation.", "details": ["..."]}}

* ``WorkflowError`` (expected, user-correctable workflow failures from
  ``src.services``) keeps its code; the HTTP status comes from ``WORKFLOW_STATUS``.
* ``ApiError`` covers HTTP-level problems (file type, file size, settings).
* Request validation errors (missing/ill-typed fields) use ``request_validation_error``.
* Anything else is a bug: it is logged with its traceback and returned as a
  generic ``internal_error`` without internal details.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.services import spectrum_workflow as wf

logger = logging.getLogger("spectra.api")

#: HTTP status for each expected workflow failure.
WORKFLOW_STATUS: dict[str, int] = {
    wf.INVALID_INPUT: 422,
    wf.UNITS_REQUIRED: 422,
    wf.INVALID_MATCH_CONFIGURATION: 422,
    wf.RESAMPLING_BLOCKED: 422,
    wf.RESAMPLING_CONSENT_REQUIRED: 409,
    wf.REFERENCE_LIBRARY_UNAVAILABLE: 503,
}

# HTTP-level codes defined by the API itself.
UNSUPPORTED_FILE_TYPE = "unsupported_file_type"
FILE_TOO_LARGE = "file_too_large"
REQUEST_VALIDATION_ERROR = "request_validation_error"
NOT_FOUND = "not_found"
METHOD_NOT_ALLOWED = "method_not_allowed"
HTTP_ERROR = "http_error"
INTERNAL_ERROR = "internal_error"


class ApiError(Exception):
    """An HTTP-level error with a stable code."""

    def __init__(self, status: int, code: str, message: str,
                 details: list[str] | tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = list(details)


def error_response(status: int, code: str, message: str, details=(),
                   headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"status": status, "code": code, "message": message,
                           "details": [str(d) for d in details]}},
        headers=headers,
    )


async def _workflow_error(request: Request, exc: wf.WorkflowError) -> JSONResponse:
    status = WORKFLOW_STATUS.get(exc.code)
    if status is None:          # a code without a mapping is a programming error
        logger.error("WorkflowError code %r has no HTTP status mapping", exc.code)
        status = 500
    return error_response(status, exc.code, exc.message, exc.details)


async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
    return error_response(exc.status, exc.code, exc.message, exc.details)


async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = []
    for err in exc.errors():
        loc = ".".join(str(part) for part in err.get("loc", ()) if part != "body")
        details.append(f"{loc}: {err.get('msg')}" if loc else str(err.get("msg")))
    return error_response(422, REQUEST_VALIDATION_ERROR,
                          "The request is missing a field or a field has the wrong type.", details)


async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = {404: NOT_FOUND, 405: METHOD_NOT_ALLOWED}.get(exc.status_code, HTTP_ERROR)
    message = exc.detail if isinstance(exc.detail, str) else "HTTP error."
    return error_response(exc.status_code, code, message, headers=getattr(exc, "headers", None))


async def _unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error while processing %s %s", request.method, request.url.path)
    return error_response(500, INTERNAL_ERROR,
                          "An unexpected internal error occurred. It has been logged.")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(wf.WorkflowError, _workflow_error)
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected_error)
