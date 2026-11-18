"""
Pure functions that turn matching results into tables and text for the UI.

No Streamlit calls, so everything here is unit-testable.  The scientific
interpretation and limitation wording itself lives in ``src.services.messages``
(shared with other frontends); it is re-exported here under the original
names.  This module keeps the Streamlit-specific display formatting.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from src.services.messages import (  # noqa: F401  (re-exported, original public names)
    GRID_EXPLANATION,
    METHOD_EXPLANATIONS,
    NO_CONSENT_MESSAGE,
    RESAMPLING_LIMITATIONS,
    method_explanation,
)
from src.services import messages
from src.spectral.matching import METHODS, MatchConfig, MatchReport
from src.spectral.user_input import GridPlan, PreparedUpload


def format_score(value: float) -> str:
    return f"{value:.4g}"


def _range(r: tuple[float, float]) -> str:
    return f"{r[0]:.1f} – {r[1]:.1f}"


def interpretation_notes(report: MatchReport, n_references: int) -> list[str]:
    return messages.interpretation_notes(METHODS[report.method].score_units, n_references)


def candidates_table(report: MatchReport) -> pd.DataFrame:
    """One row per ranked candidate, best first."""
    rows = []
    for c in report.candidates:
        row: dict[str, Any] = {
            "Rank": c.rank,
            "Mineral": c.mineral_name or c.reference_name,
            "Reference spectrum": c.reference_name,
            "Sample ID": c.sample_id or "",
            "Method": c.method_label,
            "Score": format_score(c.score),
            "Score units": c.score_units,
        }
        if "spectral_angle_deg" in c.details:
            row["Angle (degrees)"] = f"{c.details['spectral_angle_deg']:.2f}"
        row["Channels compared"] = c.n_channels
        row["Wavelengths compared (nm)"] = _range(c.wavelength_range_nm)
        row["Gap to next"] = "" if c.score_gap_to_next is None else format_score(c.score_gap_to_next)
        rows.append(row)
    return pd.DataFrame(rows)


def exclusions_table(report: MatchReport) -> pd.DataFrame:
    return pd.DataFrame(
        [{"Reference spectrum": e.reference_name, "Reason": e.reason} for e in report.excluded],
        columns=["Reference spectrum", "Reason"],
    )


def unique_warnings(report: MatchReport) -> list[str]:
    """Warnings across all candidates, each listed once, in first-seen order."""
    return list(dict.fromkeys(w for c in report.candidates for w in c.warnings))


def config_summary(config: MatchConfig) -> list[str]:
    method = METHODS[config.method]
    lines = [f"Method: {method.label}"]
    if config.wavelength_range_nm:
        lo, hi = config.wavelength_range_nm
        lines.append(f"Wavelength range: {lo:g} to {hi:g} nm")
    else:
        lines.append("Wavelength range: all overlapping wavelengths")
    lines.append(f"Continuum removal: {'yes' if config.continuum_removal else 'no'}")
    lines.append(f"Normalisation: {config.normalisation or 'none'}")
    return lines


def grid_plan_summary(plan: GridPlan) -> list[str]:
    """Plain description of the proposed resampling."""
    lo, hi = plan.input_range_nm
    spacing = ("" if plan.input_median_spacing_nm is None
               else f", typical spacing {plan.input_median_spacing_nm:.3g} nm")
    t_lo, t_hi = plan.target_range_nm
    t_spacing = ("" if plan.target_spacing_range_nm is None
                 else f", spacing {plan.target_spacing_range_nm[0]:.3g} to "
                      f"{plan.target_spacing_range_nm[1]:.3g} nm")
    lines = [
        f"Your spectrum: {plan.input_n_points} measured points, {lo:.1f} to {hi:.1f} nm{spacing}.",
        f"Reference grid: {plan.target_name}, {t_lo:.1f} to {t_hi:.1f} nm{t_spacing}.",
        f"Proposed: estimate your spectrum at the {plan.target_channels_in_range} reference "
        "wavelengths inside your measured range, using linear interpolation.",
    ]
    ratio = plan.interpolated_per_measured
    if ratio is not None and ratio > 1.0:
        lines.append(
            f"Your data are sparser than the reference grid: about {ratio:.1f} reference "
            "wavelengths per measured point. Features narrower than your point spacing "
            "cannot be recovered."
        )
    return lines


def export_payload(report: MatchReport, upload: PreparedUpload, *, resampled: bool,
                   file_name: str | None, content_sha256: str) -> dict[str, Any]:
    """JSON-safe record of the input, its conversions and the full report."""
    return {
        "input": {
            "file_name": file_name,
            "content_sha256": content_sha256,
            "wavelength_unit_as_uploaded": upload.wavelength_unit,
            "reflectance_scale_as_uploaded": upload.reflectance_scale,
            "conversions": list(upload.conversions),
            "resampled_onto_reference_grid": resampled,
            "n_rows": int(len(upload.original)),
        },
        "report": report.to_dict(),
    }
