"""
Request-body size guard (pure ASGI, runs before any of the body is read).

FastAPI parses a multipart upload completely before the route handler runs,
so the per-file check in ``dependencies.read_csv_upload`` alone would let a
client send an arbitrarily large body first. This middleware rejects such
requests from their headers:

* ``Content-Length`` larger than the limit -> 413, body never read.
* A body without ``Content-Length`` (chunked transfer encoding) -> 411. Browsers
  and HTTP clients send Content-Length for form uploads, so this only affects
  unusual clients, and it avoids buffering an unknown amount of data.
* An unparseable ``Content-Length`` -> 400.
"""

from __future__ import annotations

from typing import Callable

from starlette.types import ASGIApp, Receive, Scope, Send

from src.api.errors import error_response

BODY_METHODS = frozenset({"POST", "PUT", "PATCH"})


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: Callable[[], int]) -> None:
        self.app = app
        self.max_bytes = max_bytes          # read per request, so tests can change the limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in BODY_METHODS:
            await self.app(scope, receive, send)
            return
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        length = headers.get(b"content-length")
        if length is None:
            if b"transfer-encoding" in headers:
                await error_response(
                    411, "length_required",
                    "Uploads must state their size (Content-Length); chunked uploads are not accepted.",
                )(scope, receive, send)
                return
            await self.app(scope, receive, send)          # no body at all
            return
        try:
            size = int(length)
            if size < 0:
                raise ValueError
        except ValueError:
            await error_response(400, "invalid_content_length",
                                 "The Content-Length header is not a valid size.")(scope, receive, send)
            return
        limit = self.max_bytes()
        if size > limit:
            await error_response(
                413, "file_too_large",
                "The request is larger than the upload limit.",
                [f"limit_bytes: {limit}"],
            )(scope, receive, send)
            return
        await self.app(scope, receive, send)
