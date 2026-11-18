"""
POST /api/v1/spectra/inspect and POST /api/v1/spectra/match

Both take a multipart form with the CSV file and explicit settings.  The API
is stateless: each request carries everything needed.  All validation,
conversion, grid checks, resampling rules and matching are done by
``src.services.spectrum_workflow`` (the same code the Streamlit app uses).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile

from src.api import config, serializers
from src.api.dependencies import read_csv_upload, reference_library
from src.api.errors import ApiError
from src.api.schemas import ERROR_RESPONSES, InspectionResponse, MatchResponse
from src.services import spectrum_workflow as wf
from src.services.reference_library import ReferenceLoad
from src.spectral.matching import MatchConfig

router = APIRouter(prefix=f"{config.API_PREFIX_V1}/spectra", tags=["spectra"])

_DEFAULTS = MatchConfig()

CsvFile = Annotated[UploadFile, File(description="Reflectance spectrum CSV with columns "
                                                 "wavelength_nm and reflectance.")]
WavelengthUnit = Annotated[str | None, Form(
    description="'nm' or 'um'. Omit to use the detected unit (only reported when unambiguous).")]
ReflectanceScale = Annotated[str | None, Form(
    description="'fraction' or 'percent'. Omit to use the detected scale (only when unambiguous).")]


def _blank_to_none(value: str | None) -> str | None:
    """HTML forms send empty strings for unset fields."""
    return None if value is None or value.strip() == "" else value.strip()


@router.post("/inspect", response_model=InspectionResponse,
             responses={k: ERROR_RESPONSES[k] for k in (413, 415, 422)},
             summary="Validate an upload and plan the comparison (no matching)")
def inspect(
    file: CsvFile,
    wavelength_unit: WavelengthUnit = None,
    reflectance_scale: ReflectanceScale = None,
    library: ReferenceLoad = Depends(reference_library),
) -> dict:
    """
    Checks the CSV, reports the detected units and why, converts to nm and
    reflectance fraction when the units are known, and reports whether the
    spectrum can be compared with the references directly or needs resampling
    (and therefore consent).

    Data problems are reported in the response body with status 200
    (``validation.errors``, ``preparation.errors``, ``units.units_required``).
    Only an unrecognised unit value, a non-CSV file or an oversized file is an error.
    """
    content, name = read_csv_upload(file)
    ins = wf.inspect_upload(content, name, _blank_to_none(wavelength_unit),
                            _blank_to_none(reflectance_scale), library=library)
    return {
        "file": serializers.file_info(ins.upload),
        "validation": serializers.validation_info(ins.upload),
        "preview": serializers.preview_rows(ins.upload),
        "units": serializers.units_info(ins),
        "preparation": serializers.preparation_info(ins.prepared),
        "reference_library": serializers.library_info(ins.library),
        "alignment": serializers.alignment_info(ins.alignment),
    }


@router.post("/match", response_model=MatchResponse, responses=ERROR_RESPONSES,
             summary="Compare an uploaded spectrum with the reference library")
def match_spectrum(
    file: CsvFile,
    wavelength_unit: WavelengthUnit = None,
    reflectance_scale: ReflectanceScale = None,
    resampling_consent: Annotated[bool, Form(
        description="Must be true to resample a spectrum whose wavelengths differ from the "
                    "reference grid. Without it such a request fails with 409.")] = False,
    method: Annotated[str, Form(description="'sam' or 'rmse'.")] = _DEFAULTS.method,
    wavelength_min_nm: Annotated[float | None, Form(
        description="Start of the comparison range (give with wavelength_max_nm).")] = None,
    wavelength_max_nm: Annotated[float | None, Form(
        description="End of the comparison range (give with wavelength_min_nm).")] = None,
    continuum_removal: Annotated[bool, Form()] = _DEFAULTS.continuum_removal,
    normalisation: Annotated[str | None, Form(
        description="'max', 'mean', or omit / 'none' for no normalisation.")] = None,
    min_channels: Annotated[int, Form(
        description="Minimum channels valid in both spectra.")] = _DEFAULTS.min_channels,
    min_span_nm: Annotated[float, Form(
        description="Minimum wavelength span of those channels.")] = _DEFAULTS.min_span_nm,
    include_comparisons: Annotated[bool, Form(
        description="Include per-candidate plot arrays.")] = True,
    library: ReferenceLoad = Depends(reference_library),
) -> dict:
    """
    Runs the full workflow: CSV checks → units → conversion → grid check →
    explicit resampling (only with ``resampling_consent=true``) → ranking.

    Scores are distances or errors: **lower means a closer numerical match**.
    They are not probabilities, and a ranked candidate is not a mineral
    identification. Only the references in ``GET /api/v1/references`` are compared.
    """
    content, name = read_csv_upload(file)
    if (wavelength_min_nm is None) != (wavelength_max_nm is None):
        raise ApiError(422, wf.INVALID_MATCH_CONFIGURATION,
                       "Give both wavelength_min_nm and wavelength_max_nm, or neither.")
    norm = _blank_to_none(normalisation)
    if norm is not None and norm.lower() == "none":
        norm = None
    settings = {
        "method": method,
        "wavelength_range_nm": None if wavelength_min_nm is None
        else (wavelength_min_nm, wavelength_max_nm),
        "continuum_removal": continuum_removal,
        "normalisation": norm,
        "min_channels": min_channels,
        "min_span_nm": min_span_nm,
    }
    outcome = wf.run_match(content, name, _blank_to_none(wavelength_unit),
                           _blank_to_none(reflectance_scale), resampling_consent, settings, library,
                           use_detected_units=True)
    return serializers.match_info(outcome, include_comparisons=include_comparisons)
