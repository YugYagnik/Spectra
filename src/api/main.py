"""
FastAPI application.

    python -m uvicorn src.api.main:app --reload --port 8000

Interactive docs: /api/docs (Swagger UI), /api/redoc; schema: /api/openapi.json.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api import config
from src.api.errors import register_error_handlers
from src.api.middleware import BodySizeLimitMiddleware
from src.api.routes import health, library, spectra
from src.api.static import spa_files

DESCRIPTION = """
HTTP access to Spectra's reflectance-spectrum workflow: CSV validation, unit
handling, grid checks with explicit resampling consent, and comparison with
USGS Spectral Library Version 7 laboratory reference spectra (SAM or RMSE).

**How to read results.** Scores rank numerical similarity: lower means closer.
They are not probabilities or confidence levels, and a ranked candidate is not
a mineral identification. Only the reference spectra listed by
`GET /api/v1/references` are compared; laboratory spectra are not equivalent
to planetary observations.

**Errors** always have the form
`{"error": {"status", "code", "message", "details"}}`.
"""

OPENAPI_TAGS = [
    {"name": "health", "description": "Service status."},
    {"name": "reference library", "description": "USGS reference spectra and provenance."},
    {"name": "matching", "description": "Comparison methods and settings."},
    {"name": "spectra", "description": "Upload, inspect and compare a reflectance spectrum."},
]


def create_app() -> FastAPI:
    """
    Build the app from environment settings (see src/api/config.py):

    * SPECTRA_CORS_ORIGINS   allowed cross-origin browser origins (default: none)
    * SPECTRA_WEB_DIST       serve the built frontend from this directory (default: API only)
    * SPECTRA_API_MAX_UPLOAD_BYTES  upload limit (default 2 MiB)
    """
    app = FastAPI(
        title=config.API_TITLE,
        version=config.API_VERSION,
        description=DESCRIPTION,
        openapi_tags=OPENAPI_TAGS,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(library.router)
    app.include_router(spectra.router)

    # Reject oversized bodies from their headers, before anything is buffered.
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=config.max_request_bytes)
    # Added last, so it is outermost: error responses (e.g. 413) also carry CORS
    # headers and the browser can show them instead of a misleading CORS failure.
    origins = config.cors_origins()
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
            allow_credentials=False,          # the API uses no cookies or auth headers
            max_age=600,
        )

    web_dist = config.web_dist_dir()
    if web_dist:
        # Mounted after the API routes, which therefore always take precedence.
        app.mount("/", spa_files(web_dist), name="web")
    return app


app = create_app()
