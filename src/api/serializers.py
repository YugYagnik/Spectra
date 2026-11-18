"""
Convert workflow results into JSON-ready dictionaries.

Nothing is calculated here except reading values that the existing modules
already produced.  Match reports use ``MatchReport.to_dict()`` unchanged (it is
strict JSON).  Elsewhere a non-finite number (only possible in the "as
uploaded" preview of a file that failed validation) becomes ``null`` rather
than an invalid JSON token.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from src.data.catalogue import CATALOGUE
from src.data.usgs_schema import ARCHIVE_ZIP_ENV_VAR, ARCHIVE_ZIP_RELPATH, USGS_CITATION, USGS_LICENSE
from src.services import messages
from src.services import spectrum_workflow as wf
from src.services.reference_library import ReferenceLoad
from src.spectral.analysis import (
    compute_summary_statistics,
    find_peak_reflectance,
    find_trough_reflectance,
    get_reflectance_range,
    get_spectral_range,
)
from src.spectral.matching import GLOBAL_CAVEATS, METHODS, ComparisonData, MatchConfig
from src.spectral.references import LABORATORY_REFERENCE_NOTE
from src.spectral.user_input import REFLECTANCE_SCALES, WAVELENGTH_UNITS, PreparedUpload


def num(value) -> float | None:
    """A finite float, or ``None``."""
    if value is None:
        return None
    f = float(value)
    return f if math.isfinite(f) else None


def num_list(values) -> list[float | None]:
    return [num(v) for v in np.asarray(values, dtype=float).tolist()]


def pair(values) -> list[float | None] | None:
    return None if values is None else [num(v) for v in values]


# -- upload ------------------------------------------------------------------------

def file_info(upload: wf.LoadedUpload) -> dict[str, Any]:
    return {"name": upload.file_name, "sha256": upload.sha256, "size_bytes": upload.size_bytes}


def validation_info(upload: wf.LoadedUpload) -> dict[str, Any]:
    v = upload.load.validation
    return {"ok": upload.ok, "errors": list(v.errors), "warnings": list(v.warnings),
            "n_rows": None if upload.data is None else int(len(upload.data))}


def preview_rows(upload: wf.LoadedUpload, n: int = 5) -> list[dict[str, float | None]]:
    """First rows after loader validation, with values exactly as uploaded."""
    if upload.data is None:
        return []
    head = upload.data.head(n)
    return [{"wavelength_nm": num(w), "reflectance": num(r)}
            for w, r in zip(head["wavelength_nm"], head["reflectance"])]


def units_info(inspection: wf.Inspection) -> dict[str, Any] | None:
    a = inspection.assessment
    if a is None:
        return None
    return {
        "wavelength_unit": inspection.wavelength_unit,
        "reflectance_scale": inspection.reflectance_scale,
        "units_required": inspection.units_required,
        "detected": {
            "wavelength_unit": a.wavelength_unit, "wavelength_reason": a.wavelength_reason,
            "reflectance_scale": a.reflectance_scale, "reflectance_reason": a.reflectance_reason,
        },
        "options": {"wavelength_unit": dict(WAVELENGTH_UNITS),
                    "reflectance_scale": dict(REFLECTANCE_SCALES)},
    }


def preparation_info(prepared: PreparedUpload | None) -> dict[str, Any] | None:
    """Conversion result, plus the converted spectrum and basic measurements (nm, fraction)."""
    if prepared is None:
        return None
    out: dict[str, Any] = {
        "ok": prepared.ok,
        "wavelength_unit_as_uploaded": prepared.wavelength_unit,
        "reflectance_scale_as_uploaded": prepared.reflectance_scale,
        "conversions": list(prepared.conversions),
        "errors": list(prepared.errors),
        "warnings": list(prepared.warnings),
        "spectrum": None,
        "measurements": None,
    }
    if prepared.ok:
        df = prepared.converted
        peak_wl, peak_ref = find_peak_reflectance(df)
        low_wl, low_ref = find_trough_reflectance(df)
        stats = compute_summary_statistics(df)
        out["spectrum"] = {"wavelength_nm": num_list(df["wavelength_nm"]),
                           "reflectance": num_list(df["reflectance"])}
        out["measurements"] = {
            "wavelength_range_nm": pair(get_spectral_range(df)),
            "reflectance_range": pair(get_reflectance_range(df)),
            "peak": {"wavelength_nm": num(peak_wl), "reflectance": num(peak_ref)},
            "lowest": {"wavelength_nm": num(low_wl), "reflectance": num(low_ref),
                       "note": "The lowest value is not necessarily an absorption feature."},
            "summary_statistics": {
                col: {stat: num(stats.loc[col, stat]) for stat in stats.columns}
                for col in stats.index
            },
        }
    return out


def library_info(library: ReferenceLoad | None) -> dict[str, Any] | None:
    if library is None:
        return None
    return {"available": library.available, "message": library.message,
            "n_references": None if not library.available else len(library.references)}


def alignment_info(alignment: wf.Alignment | None) -> dict[str, Any] | None:
    if alignment is None:
        return None
    plan = alignment.plan
    blocked = plan.blocking_reason is not None
    return {
        "needs_resampling": plan.needs_resampling,
        "blocked": blocked,
        "blocking_reason": plan.blocking_reason,
        "resampling_consent_required": plan.needs_resampling and not blocked,
        "target_grid": {
            "name": alignment.target_name,
            "n_channels": plan.target_n_channels,
            "wavelength_range_nm": pair(plan.target_range_nm),
            "spacing_range_nm": pair(plan.target_spacing_range_nm),
        },
        "input": {
            "n_points": plan.input_n_points,
            "wavelength_range_nm": pair(plan.input_range_nm),
            "median_spacing_nm": num(plan.input_median_spacing_nm),
        },
        "target_channels_in_measured_range": plan.target_channels_in_range,
        "measured_points_in_reference_range": plan.measured_points_in_overlap,
        "interpolated_per_measured": num(plan.interpolated_per_measured),
        "method": "linear interpolation onto the reference wavelengths; no extrapolation; "
                  "no instrument-response convolution",
        "explanation": messages.GRID_EXPLANATION if plan.needs_resampling else None,
        "resampling_limitations": list(messages.RESAMPLING_LIMITATIONS) if plan.needs_resampling else [],
    }


# -- matching ------------------------------------------------------------------------

def method_info(key: str) -> dict[str, Any]:
    m = METHODS[key]
    return {
        "key": m.key, "label": m.label, "score_name": m.score_name, "score_kind": m.score_kind,
        "score_units": m.score_units, "lower_is_better": m.lower_is_better,
        "brightness_sensitive": m.brightness_sensitive, "description": m.description,
        "explanation": messages.METHOD_EXPLANATIONS.get(key),
    }


def comparison_info(rank: int, cd: ComparisonData) -> dict[str, Any]:
    return {
        "rank": rank,
        "reference_name": cd.reference_name,
        "score_name": cd.score_name,
        "score": cd.score,
        "wavelength_range_nm": pair(cd.wavelength_range_nm),
        "preprocessing": list(cd.preprocessing),
        "wavelength_nm": num_list(cd.wavelength_nm),
        "unknown_processed": num_list(cd.unknown_processed),
        "reference_processed": num_list(cd.reference_processed),
        "residual": num_list(cd.residual),
        "unknown_input": num_list(cd.unknown_input),
        "reference_input": num_list(cd.reference_input),
    }


def match_info(outcome: wf.MatchOutcome, *, include_comparisons: bool) -> dict[str, Any]:
    report = outcome.report
    warnings = list(dict.fromkeys(w for c in report.candidates for w in c.warnings))
    return {
        "result_key": outcome.key,
        "file": None if outcome.upload is None else file_info(outcome.upload),
        "validation_warnings": [] if outcome.upload is None
        else list(outcome.upload.load.validation.warnings),
        "input": {
            "wavelength_unit_as_uploaded": outcome.prepared.wavelength_unit,
            "reflectance_scale_as_uploaded": outcome.prepared.reflectance_scale,
            "conversions": list(outcome.prepared.conversions),
            "preparation_warnings": list(outcome.prepared.warnings),
            "resampled_onto_reference_grid": outcome.resampled,
        },
        "alignment": alignment_info(outcome.alignment),
        "method": method_info(report.method),
        "report": report.to_dict(),
        "warnings": warnings,
        "interpretation_notes": messages.interpretation_notes(
            METHODS[report.method].score_units, outcome.n_references),
        "resampling_limitations": list(messages.RESAMPLING_LIMITATIONS) if outcome.resampled else [],
        "comparisons": [comparison_info(c.rank, wf.comparison_for(outcome, c.rank))
                        for c in report.candidates] if include_comparisons else [],
    }


# -- reference library and methods ---------------------------------------------------

def references_info(library: ReferenceLoad) -> dict[str, Any]:
    loaded = {}
    if library.available:
        loaded = {r.metadata.get("catalogue_key"): r for r in library.references}
    grid = None
    if library.available and library.references:
        g = library.references[0]
        grid = {"name": wf.target_grid_name(g), "n_channels": g.n_channels,
                "wavelength_range_nm": [num(g.wavelength_nm.min()), num(g.wavelength_nm.max())],
                "fwhm_known": g.fwhm_known}
    entries = []
    for key, e in CATALOGUE.items():
        ref = loaded.get(key)
        entries.append({
            "key": key,
            "display_name": e.display_name,
            "mineral_class": e.mineral_class,
            "sample_id": e.sample_id,
            "spectrometer_code": e.spectrometer_code,
            "archive_record": e.archive_record,
            "archive_title": e.archive_title,
            "composition_label": e.composition_label,
            "other_labels": list(e.other_labels),
            "origin": e.origin,
            "uncertainty_notes": list(e.uncertainty_notes),
            "limitations": [LABORATORY_REFERENCE_NOTE, *e.uncertainty_notes],
            "loaded": ref is not None,
            "n_channels": None if ref is None else ref.n_channels,
            "n_valid_channels": None if ref is None else ref.n_valid,
            "valid_wavelength_range_nm": None if ref is None else pair(ref.valid_wavelength_range_nm),
            "fwhm_range_nm": None if ref is None or ref.fwhm_nm is None
            else [num(ref.fwhm_nm.min()), num(ref.fwhm_nm.max())],
        })
    return {
        "available": library.available,
        "message": library.message,
        "archive": {"expected_relative_path": ARCHIVE_ZIP_RELPATH, "override_env_var": ARCHIVE_ZIP_ENV_VAR},
        "source": {"name": "USGS Spectral Library Version 7 (splib07a)",
                   "citation": USGS_CITATION, "license": USGS_LICENSE},
        "grid": grid,
        "references": entries,
        "notes": [LABORATORY_REFERENCE_NOTE,
                  "Only these reference spectra are compared. A material that is not in this "
                  "list cannot appear as a candidate."],
    }


def methods_info(max_upload_bytes: int) -> dict[str, Any]:
    d = MatchConfig()
    return {
        "methods": [method_info(k) for k in METHODS],
        "settings": {
            "method": {"default": d.method, "allowed": list(METHODS)},
            "wavelength_min_nm": {"default": None,
                                  "description": "With wavelength_max_nm, restricts the comparison range."},
            "wavelength_max_nm": {"default": None,
                                  "description": "With wavelength_min_nm, restricts the comparison range."},
            "continuum_removal": {"default": d.continuum_removal},
            "normalisation": {"default": d.normalisation, "allowed": [None, "max", "mean"]},
            "min_channels": {"default": d.min_channels, "minimum": 2},
            "min_span_nm": {"default": d.min_span_nm, "minimum": 0.0},
            "resampling_consent": {"default": False,
                                   "description": "Must be true to resample a spectrum whose "
                                                  "wavelengths differ from the reference grid."},
        },
        "units": {"wavelength_unit": dict(WAVELENGTH_UNITS),
                  "reflectance_scale": dict(REFLECTANCE_SCALES)},
        "upload": {"extensions": [".csv"], "max_bytes": max_upload_bytes,
                   "required_columns": ["wavelength_nm", "reflectance"]},
        "caveats": list(GLOBAL_CAVEATS),
    }
