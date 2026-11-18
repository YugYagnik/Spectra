"""GET /api/health"""

from __future__ import annotations

from fastapi import APIRouter

from src.api import config
from src.api.schemas import HealthResponse
from src.spectral.references import default_archive_path

router = APIRouter(tags=["health"])


@router.get("/api/health", response_model=HealthResponse, summary="Service health")
def health() -> dict:
    """Returns ``ok`` when the API is running. Does not load the reference archive."""
    return {
        "status": "ok",
        "service": config.API_TITLE,
        "version": config.API_VERSION,
        "api_version": "v1",
        "reference_library": {"installed": default_archive_path().is_file()},
    }
