"""
Turn an uploaded, loader-validated CSV into a ``Spectrum`` for matching.

Rules
-----
* Units are never guessed silently.  ``assess_units`` reports a unit only when
  the values allow a single plausible reading, and always says why.  Otherwise
  it returns ``None`` and the user must choose.
* Micrometres are never applied automatically: the CSV column is named
  ``wavelength_nm``, so reading it as micrometres always needs the user's choice.
* The uploaded values are kept unchanged (``PreparedUpload.original``).  Every
  conversion is listed in ``conversions`` and recorded in the spectrum's
  metadata and operation log.
* Nothing is dropped, averaged, clipped or reordered here.  Duplicate
  wavelengths, non-finite values and physically implausible values are
  blocking errors with a plain explanation.
* ``plan_grid_alignment`` describes what resampling onto the reference grid
  would do.  It does not resample; the caller must get the user's consent and
  then call ``resample_linear`` explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

import numpy as np
import pandas as pd

from src.data.invalid_values import deleted_channel_mask
from src.data.schema import REFLECTANCE_COL, WAVELENGTH_COL
from src.spectral.preprocessing import grids_compatible
from src.spectral.spectrum import Spectrum

WavelengthUnit = Literal["nm", "um"]
ReflectanceScale = Literal["fraction", "percent"]

WAVELENGTH_UNITS: dict[str, str] = {"nm": "nanometres (nm)", "um": "micrometres (µm)"}
REFLECTANCE_SCALES: dict[str, str] = {
    "fraction": "fraction (0 to 1)",
    "percent": "percent (0 to 100)",
}

#: Wavelengths Spectra accepts after conversion: 0.1 µm to 100 µm.
PLAUSIBLE_WAVELENGTH_NM: tuple[float, float] = (100.0, 100_000.0)
#: Reflectance (as a fraction) accepted after conversion.  Small negative values
#: occur from noise or calibration and are kept with a warning.
PLAUSIBLE_REFLECTANCE: tuple[float, float] = (-0.1, 2.0)
#: Largest maximum that is read as a fraction without asking.
FRACTION_MAX = 1.5
#: Smallest maximum that is read as percent without asking.
PERCENT_MIN_MAX = 5.0
PERCENT_MAX = 150.0

__all__ = [
    "WAVELENGTH_UNITS", "REFLECTANCE_SCALES", "UnitAssessment", "assess_units",
    "PreparedUpload", "prepare_upload", "GridPlan", "plan_grid_alignment",
]


# ---------------------------------------------------------------------------
# Unit assessment
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class UnitAssessment:
    """What the values say about their units.  ``None`` means the user must choose."""

    wavelength_unit: WavelengthUnit | None
    wavelength_reason: str
    reflectance_scale: ReflectanceScale | None
    reflectance_reason: str

    @property
    def needs_user_choice(self) -> bool:
        return self.wavelength_unit is None or self.reflectance_scale is None


def _finite(values) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    return arr[np.isfinite(arr)]


def assess_units(df: pd.DataFrame) -> UnitAssessment:
    """Report the wavelength unit and reflectance scale only where unambiguous."""
    wl = _finite(df[WAVELENGTH_COL])
    rf = _finite(df[REFLECTANCE_COL])

    nm_lo, nm_hi = PLAUSIBLE_WAVELENGTH_NM
    if wl.size == 0:
        w_unit, w_reason = None, "There are no finite wavelength values to assess."
    else:
        lo, hi = float(wl.min()), float(wl.max())
        fits_nm = nm_lo <= lo and hi <= nm_hi
        fits_um = nm_lo / 1000 <= lo and hi <= nm_hi / 1000
        span = f"{lo:g} to {hi:g}"
        if fits_nm and not fits_um:
            w_unit = "nm"
            w_reason = (f"Values run from {span}, which matches the column name "
                        "wavelength_nm and a plausible range in nanometres.")
        elif fits_um and not fits_nm:
            w_unit = None
            w_reason = (f"Values run from {span}. They look like micrometres, but the "
                        "column is named wavelength_nm. Please confirm the unit.")
        else:
            w_unit = None
            w_reason = (f"Values run from {span}, which is not a typical range in either "
                        "nanometres or micrometres. Please choose the unit.")

    if rf.size == 0:
        r_scale, r_reason = None, "There are no finite reflectance values to assess."
    else:
        hi = float(rf.max())
        if hi <= 0:
            r_scale = None
            r_reason = "No reflectance value is above zero, so the scale cannot be determined."
        elif hi <= FRACTION_MAX:
            r_scale = "fraction"
            r_reason = f"The largest value is {hi:g}, consistent with a 0 to 1 fraction."
        elif PERCENT_MIN_MAX <= hi <= PERCENT_MAX:
            r_scale = "percent"
            r_reason = (f"The largest value is {hi:g}, too large for a fraction and "
                        "consistent with percent.")
        elif hi < PERCENT_MIN_MAX:
            r_scale = None
            r_reason = (f"The largest value is {hi:g}. That could be a fraction slightly "
                        "above 1 or a very dark surface in percent. Please choose the scale.")
        else:
            r_scale = None
            r_reason = (f"The largest value is {hi:g}, which is not plausible as either a "
                        "fraction or percent. Please check the file.")
    return UnitAssessment(w_unit, w_reason, r_scale, r_reason)


# ---------------------------------------------------------------------------
# Conversion and validation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PreparedUpload:
    """
    Result of preparing an upload.

    ``original`` is the loader's DataFrame exactly as uploaded (a copy).
    ``converted`` and ``spectrum`` are in nm and reflectance fraction, or
    ``None`` when there are blocking ``errors``.
    """

    original: pd.DataFrame
    wavelength_unit: str
    reflectance_scale: str
    converted: pd.DataFrame | None
    spectrum: Spectrum | None
    conversions: tuple[str, ...]
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.errors and self.spectrum is not None


def _examples(values: np.ndarray, n: int = 3) -> str:
    return ", ".join(f"{v:g}" for v in values[:n]) + (" ..." if values.size > n else "")


def prepare_upload(
    df: pd.DataFrame,
    wavelength_unit: str,
    reflectance_scale: str,
    *,
    name: str = "uploaded spectrum",
    source_file: str | None = None,
    content_sha256: str | None = None,
    assessment: UnitAssessment | None = None,
) -> PreparedUpload:
    """
    Convert to nm and fraction, validate, and build a ``Spectrum``.

    ``wavelength_unit`` is ``"nm"`` or ``"um"``; ``reflectance_scale`` is
    ``"fraction"`` or ``"percent"``.  Both are the user's (or the confirmed
    detected) choice; this function never infers them.
    """
    if wavelength_unit not in WAVELENGTH_UNITS:
        raise ValueError(f"wavelength_unit must be one of {sorted(WAVELENGTH_UNITS)}.")
    if reflectance_scale not in REFLECTANCE_SCALES:
        raise ValueError(f"reflectance_scale must be one of {sorted(REFLECTANCE_SCALES)}.")
    missing = [c for c in (WAVELENGTH_COL, REFLECTANCE_COL) if c not in df.columns]
    if missing:
        raise ValueError(f"DataFrame is missing column(s): {missing}")

    original = df.copy(deep=True)
    errors: list[str] = []
    warnings: list[str] = []
    conversions: list[str] = []

    def result(converted=None, spectrum=None) -> PreparedUpload:
        return PreparedUpload(original, wavelength_unit, reflectance_scale, converted,
                              spectrum, tuple(conversions), tuple(errors), tuple(warnings))

    wl_in = original[WAVELENGTH_COL].to_numpy(dtype=float)
    rf_in = original[REFLECTANCE_COL].to_numpy(dtype=float)
    if wl_in.size == 0:
        errors.append("The file contains no data rows.")
        return result()

    # --- values that cannot be used at all ---------------------------------
    for label, arr in (("wavelength", wl_in), ("reflectance", rf_in)):
        bad = ~np.isfinite(arr)
        if bad.any():
            errors.append(
                f"{int(bad.sum())} {label} value(s) are infinite or not a number. "
                "Spectra does not remove or replace measurements; please correct or "
                "remove those rows and upload the file again."
            )
    sentinel = deleted_channel_mask(rf_in)
    if sentinel.any():
        errors.append(
            f"{int(sentinel.sum())} reflectance value(s) equal the USGS deleted-channel "
            "marker (-1.23e34). They are not measurements; please remove those rows."
        )
    if errors:
        return result()

    # --- duplicates (the loader warns; matching cannot pair them) -----------
    dup = pd.Series(wl_in).duplicated(keep=False).to_numpy()
    if dup.any():
        values = np.unique(wl_in[dup])
        errors.append(
            f"{values.size} wavelength value(s) appear more than once "
            f"({_examples(values)}). Spectra will not choose, average or drop "
            "duplicate measurements; please keep one value per wavelength."
        )
        return result()

    # --- conversion ---------------------------------------------------------
    wl_nm = wl_in.copy()
    if wavelength_unit == "um":
        wl_nm = wl_in * 1000.0
        conversions.append("Wavelength: micrometres multiplied by 1000 to give nanometres.")
    refl = rf_in.copy()
    if reflectance_scale == "percent":
        refl = rf_in / 100.0
        conversions.append("Reflectance: percent divided by 100 to give a 0 to 1 fraction.")

    # --- plausibility after conversion ----------------------------------------
    nm_lo, nm_hi = PLAUSIBLE_WAVELENGTH_NM
    if (wl_nm <= 0).any():
        errors.append("Wavelengths must be greater than zero; the file contains zero or "
                      "negative wavelengths.")
    elif wl_nm.min() < nm_lo or wl_nm.max() > nm_hi:
        errors.append(
            f"As {WAVELENGTH_UNITS[wavelength_unit]}, the wavelengths cover "
            f"{wl_nm.min():g} to {wl_nm.max():g} nm. Spectra accepts reflectance "
            f"spectra between {nm_lo:g} nm and {nm_hi:g} nm (0.1 to 100 µm). "
            "Check the selected wavelength unit."
        )
    r_lo, r_hi = PLAUSIBLE_REFLECTANCE
    if refl.min() < r_lo or refl.max() > r_hi:
        errors.append(
            f"As a {REFLECTANCE_SCALES[reflectance_scale]}, reflectance runs from "
            f"{refl.min():g} to {refl.max():g} after conversion, outside the plausible "
            f"range {r_lo:g} to {r_hi:g}. Check the selected reflectance scale."
        )
    if errors:
        return result()
    if (refl < 0).any():
        warnings.append(
            f"{int((refl < 0).sum())} reflectance value(s) are slightly negative "
            f"(lowest {refl.min():g}). They are kept unchanged; small negative values "
            "usually come from noise or calibration."
        )
    if np.all(refl <= 0):
        errors.append("No reflectance value is above zero; the spectrum cannot be compared.")
        return result()

    # --- user overrode an unambiguous reading -------------------------------
    if assessment is not None:
        if assessment.wavelength_unit and assessment.wavelength_unit != wavelength_unit:
            warnings.append(
                f"You chose {WAVELENGTH_UNITS[wavelength_unit]}, but the values suggested "
                f"{WAVELENGTH_UNITS[assessment.wavelength_unit]}. Check this choice."
            )
        if assessment.reflectance_scale and assessment.reflectance_scale != reflectance_scale:
            warnings.append(
                f"You chose {REFLECTANCE_SCALES[reflectance_scale]}, but the values suggested "
                f"{REFLECTANCE_SCALES[assessment.reflectance_scale]}. Check this choice."
            )

    # The loader already sorted the rows (with a warning); this cannot happen
    # for loader output, but a Spectrum must never be built from unsorted data.
    if wl_nm.size > 1 and not (np.diff(wl_nm) > 0).all():
        errors.append("Wavelengths are not in increasing order.")
        return result()

    converted = pd.DataFrame({WAVELENGTH_COL: wl_nm, REFLECTANCE_COL: refl})
    metadata = {
        "source": "user upload",
        "source_file": source_file,
        "content_sha256": content_sha256,
        "input_wavelength_unit": wavelength_unit,
        "input_reflectance_scale": reflectance_scale,
        "conversions": tuple(conversions),
        "n_rows": int(wl_nm.size),
        "limitations": (
            "Uploaded spectrum: measurement conditions, calibration and instrument "
            "bandpass are not known to Spectra.",
        ),
    }
    spectrum = Spectrum.from_arrays(wl_nm, refl, name=name, metadata=metadata)
    ops = tuple(f"unit conversion: {c}" for c in conversions) or (
        "no unit conversion (input already in nm and reflectance fraction)",
    )
    spectrum = replace(spectrum, operations=ops + spectrum.operations)
    return result(converted, spectrum)


# ---------------------------------------------------------------------------
# Grid alignment plan (nothing is resampled here)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GridPlan:
    """What aligning the upload with the reference grid would involve."""

    needs_resampling: bool
    input_n_points: int
    input_range_nm: tuple[float, float]
    input_median_spacing_nm: float | None
    target_name: str
    target_n_channels: int
    target_range_nm: tuple[float, float]
    target_spacing_range_nm: tuple[float, float] | None
    target_channels_in_range: int       # reference channels inside the measured range
    measured_points_in_overlap: int     # uploaded points inside the reference range
    blocking_reason: str | None

    @property
    def interpolated_per_measured(self) -> float | None:
        if self.measured_points_in_overlap == 0:
            return None
        return self.target_channels_in_range / self.measured_points_in_overlap


def plan_grid_alignment(unknown: Spectrum, reference: Spectrum, *, min_measured_points: int,
                        target_name: str) -> GridPlan:
    """
    Compare the upload's grid with a reference grid and describe resampling.

    ``blocking_reason`` is set when resampling would not be meaningful: no
    overlap, or fewer than ``min_measured_points`` measured points inside the
    reference range (interpolation would invent most of the compared values).
    """
    w = unknown.wavelength_nm[unknown.valid]
    t = reference.wavelength_nm
    in_lo, in_hi = (float(w.min()), float(w.max())) if w.size else (float("nan"),) * 2
    spacing = float(np.median(np.diff(w))) if w.size > 1 else None
    t_diff = np.diff(t)
    t_spacing = (float(t_diff.min()), float(t_diff.max())) if t.size > 1 else None
    compatible = grids_compatible(unknown, reference)
    in_range = int(((t >= in_lo) & (t <= in_hi)).sum()) if w.size else 0
    measured = int(((w >= t.min()) & (w <= t.max())).sum())

    blocking = None
    if not compatible:
        if measured == 0 or in_range == 0:
            blocking = (
                f"Your spectrum ({in_lo:g} to {in_hi:g} nm) does not overlap the reference "
                f"wavelengths ({t.min():g} to {t.max():g} nm), so no comparison is possible."
            )
        elif measured < min_measured_points:
            blocking = (
                f"Only {measured} of your measured points lie inside the reference range. "
                f"At least {min_measured_points} are needed; with fewer, most compared "
                "values would be interpolated rather than measured."
            )
    return GridPlan(
        needs_resampling=not compatible,
        input_n_points=int(w.size),
        input_range_nm=(in_lo, in_hi),
        input_median_spacing_nm=spacing,
        target_name=target_name,
        target_n_channels=int(t.size),
        target_range_nm=(float(t.min()), float(t.max())),
        target_spacing_range_nm=t_spacing,
        target_channels_in_range=in_range,
        measured_points_in_overlap=measured,
        blocking_reason=blocking,
    )
