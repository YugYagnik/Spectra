"""GET /api/v1/references and GET /api/v1/methods"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from src.api import config, serializers
from src.api.dependencies import reference_library
from src.api.schemas import MethodsResponse, ReferencesResponse
from src.services.reference_library import ReferenceLoad

router = APIRouter(prefix=config.API_PREFIX_V1, tags=["reference library"])


@router.get("/references", response_model=ReferencesResponse,
            summary="Reference spectra and their provenance")
def references(library: ReferenceLoad = Depends(reference_library)) -> dict:
    """
    The Beckman reference catalogue with provenance and caveats.

    Catalogue metadata is always returned. Channel information is included
    only when the USGS archive is installed (``available`` is true); otherwise
    ``message`` explains what is missing. This is not an error: the rest of
    the API still works.
    """
    return serializers.references_info(library)


@router.get("/methods", response_model=MethodsResponse, tags=["matching"],
            summary="Comparison methods, settings and limits")
def methods() -> dict:
    """Available comparison methods, every matching setting with its default, units and upload limits."""
    return serializers.methods_info(config.max_upload_bytes())
