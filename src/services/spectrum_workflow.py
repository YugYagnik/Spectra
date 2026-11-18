"""
Framework-independent spectrum upload → preparation → matching workflow.

Extracted in Stage 1 from ``src/ui/pages/spectrum.py`` (baseline 98d55ac),
which is now one caller; the future FastAPI layer will be another.  Every step
below reproduces the page's original behaviour exactly, using the existing
scientific modules; nothing is recalculated here.

Steps (each usable on its own, so an interactive UI can render between them):

1. ``load_upload``        bytes → SHA-256 + ``load_spectral_csv`` result
2. ``assess``             unit assessment (``assess_units``)
3. ``prepare_spectrum``   unit conversion and checks (``prepare_upload``)
4. ``plan_alignment``     reference grid = first reference; ``plan_grid_alignment``
                          with the existing 30-measured-point minimum
5. ``require_resampling_permission``  blocked → consent rule
6. ``execute_match``      explicit ``resample_linear`` (only if needed and
                          permitted) then ``match``
7. ``result_key``         the stale-result key (byte-identical to the original)

``inspect_upload`` and ``run_match`` compose these for non-interactive callers.

Errors: expected workflow failures raise ``WorkflowError`` with a stable
``code``.  Nothing catches arbitrary exceptions: a bug in the scientific code
or the loader propagates unchanged.
"""

from __future__ import annotations

import hashlib
import io
import json
from dataclasses import asdict, dataclass, fields, replace
from typing import Any, Mapping

from src.data.loader import LoadResult, load_spectral_csv
from src.services import messages
from src.services.reference_library import ReferenceLoad, get_reference_library
from src.spectral.matching import ComparisonData, MatchConfig, MatchReport, comparison_data, match
from src.spectral.preprocessing import resample_linear
from src.spectral.spectrum import Spectrum
from src.spectral.user_input import (
    REFLECTANCE_SCALES,
    WAVELENGTH_UNITS,
    GridPlan,
    PreparedUpload,
    UnitAssessment,
    assess_units,
    plan_grid_alignment,
    prepare_upload,
)

__all__ = [
    "INVALID_INPUT", "UNITS_REQUIRED", "REFERENCE_LIBRARY_UNAVAILABLE",
    "RESAMPLING_CONSENT_REQUIRED", "RESAMPLING_BLOCKED", "INVALID_MATCH_CONFIGURATION",
    "DEFAULT_SPECTRUM_NAME", "WorkflowError", "LoadedUpload", "Alignment", "MatchOutcome",
    "Inspection", "load_upload", "assess", "prepare_spectrum", "target_grid_name",
    "plan_alignment", "require_resampling_permission", "build_match_config", "result_key",
    "execute_match", "comparison_for", "inspect_upload", "run_match",
]

# -- error codes ------------------------------------------------------------------

INVALID_INPUT = "invalid_input"
UNITS_REQUIRED = "units_required"
REFERENCE_LIBRARY_UNAVAILABLE = "reference_library_unavailable"
RESAMPLING_CONSENT_REQUIRED = "resampling_consent_required"
RESAMPLING_BLOCKED = "resampling_blocked"
INVALID_MATCH_CONFIGURATION = "invalid_match_configuration"

#: Spectrum name used when the upload has no file name (as in the original page).
DEFAULT_SPECTRUM_NAME = "uploaded spectrum"


class WorkflowError(Exception):
    """An expected, user-correctable workflow failure with a stable ``code``."""

    def __init__(self, code: str, message: str, *, details: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = tuple(details)

    def __repr__(self) -> str:
        return f"WorkflowError(code={self.code!r}, message={self.message!r})"


# -- result types -----------------------------------------------------------------------

@dataclass(frozen=True)
class LoadedUpload:
    """The uploaded bytes, their SHA-256 and the loader's result."""

    content: bytes
    file_name: str | None
    sha256: str
    load: LoadResult

    @property
    def data(self):
        """Loader DataFrame (values as uploaded), or ``None`` on blocking errors."""
        return self.load.data

    @property
    def ok(self) -> bool:
        return self.load.data is not None

    @property
    def size_bytes(self) -> int:
        return len(self.content)


@dataclass(frozen=True)
class Alignment:
    """The reference grid chosen for comparison and the resampling plan for it."""

    target: Spectrum
    target_name: str
    plan: GridPlan

    @property
    def needs_resampling(self) -> bool:
        return self.plan.needs_resampling


@dataclass(frozen=True)
class MatchOutcome:
    """Everything one comparison run produced, keyed for stale-result detection."""

    key: str
    report: MatchReport
    unknown: Spectrum              # the spectrum actually compared (resampled if needed)
    config: MatchConfig
    resampled: bool
    n_references: int
    prepared: PreparedUpload
    alignment: Alignment | None = None   # the grid plan the run was based on
    upload: LoadedUpload | None = None   # set by run_match (loader warnings, file info)


@dataclass(frozen=True)
class Inspection:
    """Non-interactive summary of an upload, before any matching."""

    upload: LoadedUpload
    assessment: UnitAssessment | None
    wavelength_unit: str | None        # chosen, else detected, else None
    reflectance_scale: str | None
    prepared: PreparedUpload | None
    library: ReferenceLoad | None
    alignment: Alignment | None

    @property
    def units_required(self) -> bool:
        return self.upload.ok and (self.wavelength_unit is None or self.reflectance_scale is None)


# -- steps --------------------------------------------------------------------------------

def load_upload(content: bytes, file_name: str | None = None) -> LoadedUpload:
    """Hash the bytes and run the existing CSV loader on them."""
    if not isinstance(content, (bytes, bytearray)):
        raise TypeError(f"content must be bytes; got {type(content).__name__}.")
    content = bytes(content)
    return LoadedUpload(
        content=content,
        file_name=file_name,
        sha256=hashlib.sha256(content).hexdigest(),
        load=load_spectral_csv(io.BytesIO(content)),
    )


def assess(upload: LoadedUpload) -> UnitAssessment:
    """Unit assessment of a successfully loaded upload."""
    if not upload.ok:
        raise WorkflowError(INVALID_INPUT, " ".join(upload.load.validation.errors),
                            details=tuple(upload.load.validation.errors))
    return assess_units(upload.data)


def _check_known_units(wavelength_unit: str | None, reflectance_scale: str | None) -> None:
    """Reject unit values that are given but not recognised (``None`` is allowed)."""
    if wavelength_unit is not None and wavelength_unit not in WAVELENGTH_UNITS:
        raise WorkflowError(INVALID_INPUT, f"Unknown wavelength unit {wavelength_unit!r}; "
                                           f"use one of {sorted(WAVELENGTH_UNITS)}.")
    if reflectance_scale is not None and reflectance_scale not in REFLECTANCE_SCALES:
        raise WorkflowError(INVALID_INPUT, f"Unknown reflectance scale {reflectance_scale!r}; "
                                           f"use one of {sorted(REFLECTANCE_SCALES)}.")


def _check_unit_choice(wavelength_unit: str | None, reflectance_scale: str | None) -> None:
    _check_known_units(wavelength_unit, reflectance_scale)
    if wavelength_unit is None or reflectance_scale is None:
        raise WorkflowError(UNITS_REQUIRED, messages.UNITS_REQUIRED_MESSAGE)


def prepare_spectrum(upload: LoadedUpload, wavelength_unit: str | None,
                     reflectance_scale: str | None, *,
                     assessment: UnitAssessment | None = None) -> PreparedUpload:
    """
    Convert and check the upload with the chosen units (``prepare_upload``).

    Returns the ``PreparedUpload`` even when it has errors, so a UI can show
    them; ``run_match`` turns those into ``WorkflowError(invalid_input)``.
    """
    _check_unit_choice(wavelength_unit, reflectance_scale)
    if assessment is None:
        assessment = assess(upload)
    return prepare_upload(
        upload.data, wavelength_unit, reflectance_scale,
        name=upload.file_name or DEFAULT_SPECTRUM_NAME,
        source_file=upload.file_name, content_sha256=upload.sha256,
        assessment=assessment,
    )


def target_grid_name(target: Spectrum) -> str:
    return f"USGS Beckman grid ({target.n_channels} channels)"


def plan_alignment(spectrum: Spectrum, references: tuple[Spectrum, ...] | list[Spectrum]) -> Alignment:
    """
    Choose the reference grid (the first reference, as before) and plan resampling.

    The minimum number of measured points inside the reference range is the
    existing rule: ``MatchConfig().min_channels`` (30), independent of the
    configuration later chosen for matching.
    """
    if not references:
        raise WorkflowError(REFERENCE_LIBRARY_UNAVAILABLE, "No reference spectra were loaded.")
    target = references[0]
    name = target_grid_name(target)
    plan = plan_grid_alignment(spectrum, target,
                               min_measured_points=MatchConfig().min_channels,
                               target_name=name)
    return Alignment(target=target, target_name=name, plan=plan)


def require_resampling_permission(alignment: Alignment, resampling_consent: bool) -> None:
    """Blocked resampling is reported first, then missing consent (original order)."""
    if not alignment.needs_resampling:
        return
    if alignment.plan.blocking_reason:
        raise WorkflowError(RESAMPLING_BLOCKED, alignment.plan.blocking_reason)
    if resampling_consent is not True:
        raise WorkflowError(RESAMPLING_CONSENT_REQUIRED, messages.NO_CONSENT_MESSAGE)


_CONFIG_FIELDS = frozenset(f.name for f in fields(MatchConfig))


def build_match_config(config: MatchConfig | Mapping[str, Any]) -> MatchConfig:
    """
    Accept a ``MatchConfig`` or a plain mapping (e.g. decoded JSON).

    Invalid settings (``MatchConfig``'s own strict validation, or unknown
    keys) raise ``WorkflowError(invalid_match_configuration)``.
    """
    if isinstance(config, MatchConfig):
        return config
    if not isinstance(config, Mapping):
        raise WorkflowError(INVALID_MATCH_CONFIGURATION,
                            f"config must be a mapping of settings; got {type(config).__name__}.")
    unknown = sorted(set(config) - _CONFIG_FIELDS)
    if unknown:
        raise WorkflowError(INVALID_MATCH_CONFIGURATION,
                            f"unknown setting(s) {unknown}; allowed: {sorted(_CONFIG_FIELDS)}.")
    try:
        return MatchConfig(**config)
    except ValueError as exc:          # MatchConfig's documented validation errors
        raise WorkflowError(INVALID_MATCH_CONFIGURATION, str(exc)) from exc


def result_key(sha256: str, wavelength_unit: str, reflectance_scale: str, resample: bool,
               config: MatchConfig) -> str:
    """Key tying a result to the file content, units, resampling decision and settings."""
    parts = {
        "sha256": sha256,
        "wavelength_unit": wavelength_unit,
        "reflectance_scale": reflectance_scale,
        "resample": resample,
        "config": asdict(config),
    }
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def execute_match(prepared: PreparedUpload, alignment: Alignment, config: MatchConfig,
                  references: tuple[Spectrum, ...] | list[Spectrum], *,
                  resampling_consent: bool) -> MatchOutcome:
    """Resample explicitly (only if needed and permitted), then run ``match``."""
    if not prepared.ok:
        raise WorkflowError(INVALID_INPUT, " ".join(prepared.errors), details=prepared.errors)
    if not isinstance(config, MatchConfig):
        raise TypeError("config must be a MatchConfig; use build_match_config() first.")
    require_resampling_permission(alignment, resampling_consent)
    unknown = prepared.spectrum
    if alignment.needs_resampling:
        unknown = resample_linear(unknown, alignment.target.wavelength_nm,
                                  target_name=alignment.target_name)
    sha = prepared.spectrum.metadata.get("content_sha256")
    if not sha:
        raise TypeError("prepared upload has no content hash; build it with prepare_spectrum().")
    report = match(unknown, references, config)
    return MatchOutcome(
        key=result_key(sha, prepared.wavelength_unit, prepared.reflectance_scale,
                       alignment.needs_resampling, config),
        report=report,
        unknown=unknown,
        config=config,
        resampled=alignment.needs_resampling,
        n_references=len(references),
        prepared=prepared,
        alignment=alignment,
    )


def comparison_for(outcome: MatchOutcome, rank: int) -> ComparisonData:
    """Plot data for the candidate at ``rank`` (1 = best)."""
    candidates = outcome.report.candidates
    if isinstance(rank, bool) or not isinstance(rank, int) or not 1 <= rank <= len(candidates):
        raise WorkflowError(INVALID_INPUT, f"rank must be between 1 and {len(candidates)}.")
    return comparison_data(outcome.unknown, candidates[rank - 1].reference, outcome.config)


# -- compositions -----------------------------------------------------------------------

def _require_library(library: ReferenceLoad | None) -> ReferenceLoad:
    library = get_reference_library() if library is None else library
    if not library.available:
        raise WorkflowError(REFERENCE_LIBRARY_UNAVAILABLE,
                            library.message or messages.missing_archive_message(library.archive_path))
    return library


def inspect_upload(content: bytes, file_name: str | None = None, wavelength_unit: str | None = None,
                   reflectance_scale: str | None = None,
                   library: ReferenceLoad | None = None) -> Inspection:
    """
    Load, assess and (when units are known) prepare an upload, and plan alignment.

    Data problems are RESULTS here (loader errors, preparation errors, missing
    units, missing archive), not exceptions.  Units not given fall back to the
    detected ones, as the Streamlit page pre-selects them.  Only an explicitly
    given but unknown unit raises ``WorkflowError(invalid_input)``.
    """
    upload = load_upload(content, file_name)
    if not upload.ok:
        return Inspection(upload, None, wavelength_unit, reflectance_scale, None, None, None)
    _check_known_units(wavelength_unit, reflectance_scale)
    assessment = assess(upload)
    wl, rf = _effective_units(assessment, wavelength_unit, reflectance_scale)
    if wl is None or rf is None:
        return Inspection(upload, assessment, wl, rf, None, None, None)
    prepared = prepare_spectrum(upload, wl, rf, assessment=assessment)
    if not prepared.ok:
        return Inspection(upload, assessment, wl, rf, prepared, None, None)
    library = get_reference_library() if library is None else library
    alignment = plan_alignment(prepared.spectrum, library.references) if library.available else None
    return Inspection(upload, assessment, wl, rf, prepared, library, alignment)


def _effective_units(assessment: UnitAssessment, wavelength_unit: str | None,
                     reflectance_scale: str | None) -> tuple[str | None, str | None]:
    """Given units win; otherwise the detected unit, which is set only when unambiguous."""
    return (wavelength_unit if wavelength_unit is not None else assessment.wavelength_unit,
            reflectance_scale if reflectance_scale is not None else assessment.reflectance_scale)


def run_match(content: bytes, file_name: str | None, wavelength_unit: str | None,
              reflectance_scale: str | None, resampling_consent: bool,
              config: MatchConfig | Mapping[str, Any],
              library: ReferenceLoad | None = None, *,
              use_detected_units: bool = False) -> MatchOutcome:
    """
    The whole workflow in one call.  Raises ``WorkflowError`` for every
    expected failure, in the order the page encounters them: invalid CSV,
    missing/unknown units, failed preparation, invalid settings, unavailable
    library, blocked resampling, missing consent.

    ``use_detected_units=True`` fills an omitted unit with the detected one,
    exactly as the Streamlit page pre-selects it and as ``inspect_upload``
    reports it.  Detection only reports a unit when the values are
    unambiguous (``assess_units``); otherwise ``units_required`` is raised.
    """
    upload = load_upload(content, file_name)
    assessment = assess(upload)                       # invalid_input if the CSV failed
    _check_known_units(wavelength_unit, reflectance_scale)
    if use_detected_units:
        wavelength_unit, reflectance_scale = _effective_units(
            assessment, wavelength_unit, reflectance_scale)
    prepared = prepare_spectrum(upload, wavelength_unit, reflectance_scale, assessment=assessment)
    if not prepared.ok:
        raise WorkflowError(INVALID_INPUT, " ".join(prepared.errors), details=prepared.errors)
    match_config = build_match_config(config)
    library = _require_library(library)
    alignment = plan_alignment(prepared.spectrum, library.references)
    outcome = execute_match(prepared, alignment, match_config, library.references,
                            resampling_consent=resampling_consent)
    return replace(outcome, upload=upload)
