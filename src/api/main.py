"""
FastAPI application.

    python -m uvicorn src.api.main:app --reload --port 8000

Interactive docs: /api/docs (Swagger UI), /api/redoc; schema: /api/openapi.json.
"""

from __future__ import annotations

from fastapi import FastAPI

from src.api import config
from src.api.errors import register_error_handlers
from src.api.routes import health, library, spectra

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
    return app


app = create_app()
