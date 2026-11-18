"""
Scientific interpretation and limitation wording shared by every frontend.

This is the single home for these texts: the Streamlit presenters and the
future API both import them from here.  Wording rules: a lower score means a
closer numerical match; scores are not probabilities; a candidate is not an
identification; results are limited to the reference spectra supplied.

No framework imports.  Display formatting (tables, number formats) stays in
the frontend layer (``src.ui.presenters`` for Streamlit).
"""

from __future__ import annotations

from pathlib import Path

__all__ = [
    "METHOD_EXPLANATIONS", "GRID_EXPLANATION", "RESAMPLING_LIMITATIONS",
    "NO_CONSENT_MESSAGE", "UNITS_REQUIRED_MESSAGE", "method_explanation",
    "interpretation_notes", "missing_archive_message",
]

METHOD_EXPLANATIONS: dict[str, str] = {
    "sam": (
        "The Spectral Angle Mapper treats each spectrum as a direction and measures the "
        "angle between them, in radians. 0 means the same shape. It ignores overall "
        "brightness, so a darker or brighter sample of the same material can still score well."
    ),
    "rmse": (
        "Root mean square error is the typical difference between the two spectra, "
        "channel by channel, in reflectance units after any preprocessing. 0 means "
        "identical values. It is sensitive to overall brightness unless you normalise "
        "or remove the continuum."
    ),
}

GRID_EXPLANATION = (
    "Two spectra can only be compared channel by channel when their values are at the "
    "same wavelengths. The reference spectra were measured at the wavelengths of the "
    "USGS Beckman spectrometer; your file uses different wavelengths."
)

RESAMPLING_LIMITATIONS: tuple[str, ...] = (
    "Values at reference wavelengths are estimated by straight-line interpolation "
    "between your neighbouring measured points. They are estimates, not measurements.",
    "No extrapolation: reference wavelengths outside your measured range are left out.",
    "Interpolation never bridges a gap in your data.",
    "This is not an instrument-response (bandpass) convolution. Your spectrum keeps "
    "the resolution of the instrument that measured it, so narrow absorption features "
    "can differ from the references for instrumental reasons.",
    "The reference spectra are not changed.",
)

NO_CONSENT_MESSAGE = (
    "The comparison has not been run because resampling has not been approved. "
    "Without resampling, your spectrum cannot be compared with the references."
)

UNITS_REQUIRED_MESSAGE = (
    "The wavelength unit and reflectance scale must both be known before the spectrum "
    "can be prepared. Spectra does not guess units that cannot be determined reliably "
    "from the values; please choose them explicitly."
)


def method_explanation(method_key: str) -> str:
    return METHOD_EXPLANATIONS[method_key]


def interpretation_notes(score_units: str, n_references: int) -> list[str]:
    """How to read a ranked result, for a method whose scores are in ``score_units``."""
    return [
        f"Lower scores mean a closer numerical match ({score_units}).",
        "Scores are not probabilities or confidence levels.",
        "A ranked candidate is not a confirmed mineral identification. Confirming a "
        "mineral needs diagnostic absorption features, context and independent evidence.",
        f"Only {n_references} laboratory reference spectra were compared. A material "
        "that is not in this library cannot appear, and the top candidate may still be wrong.",
    ]


def missing_archive_message(path: Path | str) -> str:
    return (
        f"The USGS Spectral Library archive was not found at `{path}`. "
        "Comparison with reference spectra is unavailable until it is installed "
        "(see Data/README.md). Checking, plotting and summarising your spectrum "
        "still work."
    )
