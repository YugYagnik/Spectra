"""
Response models.  They document the API in OpenAPI and check response shape.

Deeply nested scientific records (the match report, per-reference metadata)
are typed as ``dict[str, Any]``; their exact fields come from the existing
``to_dict()`` methods and serializers, which are the single source of truth.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ErrorBody(BaseModel):
    status: int = Field(description="HTTP status code, repeated for convenience.")
    code: str = Field(description="Stable machine-readable error code, e.g. "
                                  "'resampling_consent_required'.")
    message: str = Field(description="Plain-language explanation.")
    details: list[str] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    error: ErrorBody


class ReferenceLibraryStatus(BaseModel):
    installed: bool = Field(description="True if the USGS archive file exists. "
                                        "The archive is not opened by the health check.")


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    api_version: str
    reference_library: ReferenceLibraryStatus


class ReferencesResponse(BaseModel):
    available: bool
    message: str | None
    archive: dict[str, str]
    source: dict[str, str]
    grid: dict[str, Any] | None
    references: list[dict[str, Any]]
    notes: list[str]


class MethodsResponse(BaseModel):
    methods: list[dict[str, Any]]
    settings: dict[str, Any]
    units: dict[str, dict[str, str]]
    upload: dict[str, Any]
    caveats: list[str]


class InspectionResponse(BaseModel):
    file: dict[str, Any]
    validation: dict[str, Any] = Field(description="CSV loader result: ok, errors, warnings.")
    preview: list[dict[str, float | None]] = Field(
        description="First rows after validation, values exactly as uploaded.")
    units: dict[str, Any] | None = Field(
        description="Detected units with reasons. null if the CSV could not be loaded.")
    preparation: dict[str, Any] | None = Field(
        description="Unit conversion and checks; the converted spectrum (nm, fraction) "
                    "and basic measurements. null until units are known.")
    reference_library: dict[str, Any] | None
    alignment: dict[str, Any] | None = Field(
        description="Whether resampling onto the reference grid is needed, possible, "
                    "and requires consent.")


class MatchResponse(BaseModel):
    result_key: str = Field(description="Changes whenever the file, units, resampling "
                                        "decision or settings change.")
    file: dict[str, Any] | None
    validation_warnings: list[str]
    input: dict[str, Any]
    alignment: dict[str, Any] | None
    method: dict[str, Any]
    report: dict[str, Any] = Field(description="MatchReport.to_dict(): ranked candidates "
                                               "(lower score = closer), exclusions and caveats.")
    warnings: list[str]
    interpretation_notes: list[str]
    resampling_limitations: list[str]
    comparisons: list[dict[str, Any]] = Field(
        description="Per-candidate arrays on the compared channels (for plotting).")


#: Error responses documented on every route that can produce them.
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    409: {"model": ErrorResponse, "description": "Resampling consent required."},
    413: {"model": ErrorResponse, "description": "File too large."},
    415: {"model": ErrorResponse, "description": "Not a CSV file."},
    422: {"model": ErrorResponse, "description": "Invalid input, units or settings."},
    503: {"model": ErrorResponse, "description": "Reference library unavailable."},
}
