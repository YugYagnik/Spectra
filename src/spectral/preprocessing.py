"""
Explicit, separately testable preprocessing operations.

Every function takes a ``Spectrum`` and returns a NEW ``Spectrum``; the input is
never modified.  Each call appends a plain-language entry to
``Spectrum.operations`` so results can show exactly what was done.

None of these is applied automatically.  The matching engine applies only what
its ``MatchConfig`` asks for, because different comparison methods need
different preprocessing (e.g. the spectral angle is insensitive to overall
brightness; RMSE is not).

Summary of what each operation changes
--------------------------------------
``mask_invalid_channels``   valid mask only (NaN / +/-inf / USGS sentinel -> invalid)
``mask_channels``           valid mask only (caller-supplied exclusions)
``select_wavelength_range`` valid mask only (channels outside the range -> invalid);
                            the grid itself is untouched, so channel pairing is kept
``normalise``               reflectance values (divided by one positive scale factor)
``remove_continuum``        reflectance values (divided by an upper convex hull)
``check_grid_compatibility`` nothing; raises if two grids differ
``resample_linear``         the grid itself.  The ONLY operation that changes
                            wavelengths, and it must be called explicitly.
"""

from __future__ import annotations

from typing import Literal

import numpy as np

from src.spectral.errors import GridMismatchError, PreprocessingUndefinedError
from src.spectral.spectrum import Spectrum, invalid_value_mask

__all__ = [
    "GRID_ATOL_NM", "FWHM_RTOL", "GridMismatchError", "PreprocessingUndefinedError",
    "mask_invalid_channels", "mask_channels", "select_wavelength_range", "normalise",
    "remove_continuum", "grids_compatible", "check_grid_compatibility",
    "bandpass_differs", "resolution_assessment", "resample_linear",
]

GRID_ATOL_NM: float = 1e-6
"""
Absolute tolerance (nm) for treating two channel centres as the same wavelength.

Purpose: absorb floating-point round-off only, e.g. the last bits of a value
that went through a um -> nm conversion or a text round trip (typically
< 1e-9 nm).  It is NOT a physical tolerance: 1e-6 nm is about six orders of
magnitude below the smallest Beckman channel spacing (1.6 nm), so any real
wavelength shift - even 0.001 nm - is rejected.  Grids that differ by more than
this are different instruments/calibrations and need explicit resampling.
"""

FWHM_RTOL: float = 0.05
"""Relative per-channel FWHM difference above which two bandpasses are reported as different."""


def _validate_atol(atol_nm: float) -> float:
    atol = float(atol_nm)
    if not np.isfinite(atol) or atol < 0:
        raise ValueError(f"grid tolerance must be a finite non-negative number of nm; got {atol_nm!r}.")
    return atol


# ---------------------------------------------------------------------------
# Masking
# ---------------------------------------------------------------------------

def mask_invalid_channels(spectrum: Spectrum) -> Spectrum:
    """
    Flag channels whose CURRENT value is NaN, +/-inf or the USGS sentinel.

    ``Spectrum`` already enforces this at construction; calling it again is
    harmless and documents the step in the operations log.
    Changes: valid mask only.
    """
    bad = invalid_value_mask(spectrum.reflectance) & spectrum.valid
    return spectrum._derive(
        operation=f"invalid-channel masking: {int(bad.sum())} additional channel(s) flagged",
        valid=spectrum.valid & ~bad,
    )


def mask_channels(spectrum: Spectrum, exclude: np.ndarray, reason: str) -> Spectrum:
    """
    Exclude caller-chosen channels (e.g. known detector artefacts).

    ``exclude`` is a boolean array, True = exclude.  Changes: valid mask only.
    """
    exclude = np.asarray(exclude, dtype=bool)
    if exclude.shape != spectrum.valid.shape:
        raise ValueError(
            f"exclude mask has shape {exclude.shape}; spectrum has {spectrum.n_channels} channels."
        )
    if not reason or not reason.strip():
        raise ValueError("a reason must be given for excluding channels.")
    newly = exclude & spectrum.valid
    return spectrum._derive(
        operation=f"channel exclusion ({reason}): {int(newly.sum())} channel(s) excluded",
        valid=spectrum.valid & ~exclude,
    )


def select_wavelength_range(spectrum: Spectrum, min_nm: float, max_nm: float) -> Spectrum:
    """
    Restrict analysis to ``min_nm <= wavelength <= max_nm`` (inclusive).

    Channels outside the range are flagged invalid; the wavelength grid is NOT
    sliced, so two spectra on the same grid stay channel-for-channel aligned.
    Changes: valid mask only.
    """
    if not (np.isfinite(min_nm) and np.isfinite(max_nm)) or min_nm >= max_nm:
        raise ValueError(f"invalid wavelength range [{min_nm}, {max_nm}] nm.")
    inside = (spectrum.wavelength_nm >= min_nm) & (spectrum.wavelength_nm <= max_nm)
    return spectrum._derive(
        operation=(
            f"wavelength-range selection: {min_nm:g}-{max_nm:g} nm "
            f"({int((spectrum.valid & inside).sum())} valid channels kept)"
        ),
        valid=spectrum.valid & inside,
    )


# ---------------------------------------------------------------------------
# Value transforms
# ---------------------------------------------------------------------------

NormalisationMethod = Literal["max", "mean"]


def normalise(spectrum: Spectrum, method: NormalisationMethod = "max") -> Spectrum:
    """
    Divide all reflectance values by one positive scale factor computed from
    the VALID channels only.

    * ``"max"``  - maximum valid reflectance becomes 1.
    * ``"mean"`` - mean valid reflectance becomes 1.

    Why: removes overall brightness differences (e.g. from grain size or
    illumination) so error-based comparisons such as RMSE reflect spectral
    shape.  It does not change the shape and does not create or drop channels.
    Changes: reflectance values only.  The scale is computed from whatever
    channels are valid at call time, so restrict two spectra to the same
    channels BEFORE normalising them if they are to be compared.
    """
    if method not in ("max", "mean"):
        raise ValueError(f"unknown normalisation method {method!r}; use 'max' or 'mean'.")
    if spectrum.n_valid == 0:
        raise PreprocessingUndefinedError(f"'{spectrum.name}': cannot normalise; no valid channels.")
    vals = spectrum.reflectance[spectrum.valid]
    scale = float(vals.max() if method == "max" else vals.mean())
    if not np.isfinite(scale) or scale <= 0:
        raise PreprocessingUndefinedError(
            f"'{spectrum.name}': cannot normalise by {method} = {scale!r} "
            "(must be a finite positive number)."
        )
    return spectrum._derive(
        operation=f"normalisation: divided by {method} valid reflectance ({scale:.6g})",
        reflectance=spectrum.reflectance / scale,
    )


def _upper_hull_indices(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Indices of the upper convex hull of points sorted by x (monotone chain)."""
    hull: list[int] = []
    for i in range(len(x)):
        while len(hull) >= 2:
            o, a = hull[-2], hull[-1]
            cross = (x[a] - x[o]) * (y[i] - y[o]) - (y[a] - y[o]) * (x[i] - x[o])
            if cross >= 0:          # a is on or below the line o -> i: not on upper hull
                hull.pop()
            else:
                break
        hull.append(i)
    return np.asarray(hull, dtype=int)


def remove_continuum(spectrum: Spectrum) -> Spectrum:
    """
    Divide reflectance by its upper convex hull (continuum removal).

    The hull is fitted to the VALID channels only and linearly interpolated
    between hull points; invalid channels stay invalid.  Result: 1.0 where the
    spectrum touches its continuum, < 1 inside absorption features.

    Why: emphasises absorption-band position and shape and suppresses broad
    slopes and brightness differences.  Caveat: the result depends on which
    channels/range are valid, so apply it to spectra restricted to the SAME
    channels if they are to be compared.  It is a standard but not unique
    choice of continuum.
    Changes: reflectance values only.
    """
    idx = np.flatnonzero(spectrum.valid)
    if idx.size < 3:
        raise PreprocessingUndefinedError(
            f"'{spectrum.name}': continuum removal needs at least 3 valid channels; "
            f"has {idx.size}."
        )
    x = spectrum.wavelength_nm[idx]
    y = spectrum.reflectance[idx]
    hull = _upper_hull_indices(x, y)
    continuum = np.interp(x, x[hull], y[hull])
    if not (continuum > 0).all():
        raise PreprocessingUndefinedError(
            f"'{spectrum.name}': continuum is not strictly positive; continuum "
            "removal is undefined for this spectrum."
        )
    out = spectrum.reflectance.copy()
    out[idx] = y / continuum
    return spectrum._derive(
        operation=(
            f"continuum removal: divided by upper convex hull over {idx.size} valid "
            f"channels ({x.min():.1f}-{x.max():.1f} nm, {hull.size} hull points)"
        ),
        reflectance=out,
    )


# ---------------------------------------------------------------------------
# Grid compatibility and explicit resampling
# ---------------------------------------------------------------------------

def grids_compatible(a: Spectrum, b: Spectrum, atol_nm: float = GRID_ATOL_NM) -> bool:
    """
    True if both spectra have the same number of channels AND every channel
    centre agrees within ``atol_nm`` (absolute, nm; see ``GRID_ATOL_NM``).

    This compares wavelength POSITIONS only.  Matching centres do not imply the
    same instrument response; see ``resolution_assessment``.
    """
    atol = _validate_atol(atol_nm)
    return a.n_channels == b.n_channels and bool(
        np.all(np.abs(a.wavelength_nm - b.wavelength_nm) <= atol)
    )


def check_grid_compatibility(a: Spectrum, b: Spectrum, atol_nm: float = GRID_ATOL_NM) -> None:
    """
    Raise ``GridMismatchError`` unless both spectra share one wavelength grid.

    Spectra on different grids must not be compared channel by channel; one of
    them has to be resampled explicitly first (``resample_linear``).  Nothing is
    resampled automatically.
    """
    if grids_compatible(a, b, atol_nm):
        return
    if a.n_channels != b.n_channels:
        detail = f"{a.n_channels} vs {b.n_channels} channels"
    else:
        diff = np.abs(a.wavelength_nm - b.wavelength_nm)
        i = int(np.argmax(diff))
        detail = (
            f"same channel count ({a.n_channels}) but channel {i} is at "
            f"{a.wavelength_nm[i]:.10g} nm vs {b.wavelength_nm[i]:.10g} nm "
            f"(difference {diff[i]:.3g} nm; tolerance {float(atol_nm):g} nm)"
        )
    raise GridMismatchError(
        f"'{a.name}' and '{b.name}' are on different wavelength grids ({detail}). "
        "They cannot be compared directly; resample one onto the other's grid "
        "explicitly with resample_linear() first."
    )


def bandpass_differs(a: Spectrum, b: Spectrum, rtol: float = FWHM_RTOL) -> bool | None:
    """
    Compare per-channel FWHM on a shared grid.

    Returns ``None`` if either FWHM is unknown, True if any channel's FWHM
    differs by more than ``rtol`` (relative), else False.
    """
    if a.fwhm_nm is None or b.fwhm_nm is None or a.n_channels != b.n_channels:
        return None
    return not bool(np.allclose(a.fwhm_nm, b.fwhm_nm, rtol=rtol, atol=0.0))


def resolution_assessment(a: Spectrum, b: Spectrum, channels: np.ndarray | None = None,
                          rtol: float = FWHM_RTOL) -> tuple[str, tuple[str, ...]]:
    """
    Describe how well the spectral RESOLUTION of two spectra is known to agree.

    Matching wavelength centres are never taken as proof of equivalent
    instrument response.  Returns ``(status, warnings)`` where status is one of:

    * ``"resampled_without_convolution"`` - at least one spectrum came from
      ``resample_linear``; its effective resolution is not that of the grid it
      now sits on.
    * ``"fwhm_unknown"``   - at least one spectrum has no FWHM information.
    * ``"fwhm_differs"``   - both known; some channel differs by more than ``rtol``.
    * ``"fwhm_consistent"`` - both known and within ``rtol`` on the compared
      channels.  This is the only status without a warning; it still does not
      establish identical line-shape response, only similar widths.

    ``channels`` (boolean mask) restricts the FWHM comparison to the channels
    actually compared; default is all channels.
    """
    warns: list[str] = []
    resampled = [s.name for s in (a, b) if s.is_resampled]
    if resampled:
        warns.append(
            f"{', '.join(repr(n) for n in resampled)} was resampled by linear "
            "interpolation without instrument-response convolution. Sharing wavelength "
            "centres does not give the two spectra equivalent spectral resolution; "
            "narrow absorption features may differ for instrumental reasons."
        )
    unknown = [s.name for s in (a, b) if not s.fwhm_known]
    if unknown:
        warns.append(
            f"Spectral resolution (FWHM) is unavailable for {', '.join(repr(n) for n in unknown)}; "
            "resolution differences between the two spectra could not be assessed."
        )
    if resampled:
        return "resampled_without_convolution", tuple(warns)
    if unknown:
        return "fwhm_unknown", tuple(warns)

    m = np.ones(a.n_channels, bool) if channels is None else np.asarray(channels, bool)
    fa, fb = a.fwhm_nm[m], b.fwhm_nm[m]
    rel = np.abs(fa - fb) / np.maximum(fa, fb)
    if rel.size and float(rel.max()) > rtol:
        warns.append(
            f"Bandpass (FWHM) differs by up to {100 * float(rel.max()):.0f}% on the compared "
            f"channels (FWHM {min(fa.min(), fb.min()):.3g}-{max(fa.max(), fb.max()):.3g} nm). "
            "Narrow features may differ for instrumental reasons rather than composition."
        )
        return "fwhm_differs", tuple(warns)
    return "fwhm_consistent", ()


def resample_linear(spectrum: Spectrum, target_wavelength_nm, *, target_name: str = "target grid") -> Spectrum:
    """
    EXPLICITLY resample onto another wavelength grid by linear interpolation.

    Rules (no fabrication of coverage):
    * A target channel is valid only if it lies between two ADJACENT source
      channels that are both valid (or coincides with a valid source channel).
      Interpolation never bridges an invalid source channel.
    * Target channels outside the source's range are invalid: no extrapolation.

    Limitation: this is point interpolation of channel centres.  It does NOT
    convolve with the instruments' bandpass (FWHM) functions, so it does not
    reproduce how the target instrument would have measured the spectrum, and
    the result must not be described as having the target's resolution.
    Therefore the result's ``fwhm_nm`` is ``None`` (unknown), the source FWHM
    range is recorded in ``metadata["resampled_from"]`` for information, and a
    warning is attached.  ``Spectrum.is_resampled`` is True for the result.
    """
    tgt = np.asarray(target_wavelength_nm, dtype=float)
    if tgt.ndim != 1 or tgt.size == 0:
        raise ValueError("target_wavelength_nm must be a non-empty 1-D array.")
    if not np.isfinite(tgt).all() or (tgt.size > 1 and not (np.diff(tgt) > 0).all()):
        raise ValueError("target_wavelength_nm must be finite and strictly increasing.")

    src_w, src_r, src_v = spectrum.wavelength_nm, spectrum.reflectance, spectrum.valid
    out = np.full(tgt.size, np.nan)
    ok = np.zeros(tgt.size, dtype=bool)

    j = np.searchsorted(src_w, tgt, side="left")          # first src index with w >= t
    for k, t in enumerate(tgt):
        jj = j[k]
        if jj < src_w.size and abs(src_w[jj] - t) <= GRID_ATOL_NM:
            if src_v[jj]:
                out[k], ok[k] = src_r[jj], True
            continue
        if jj == 0 or jj >= src_w.size:
            continue                                      # outside source range
        lo, hi = jj - 1, jj
        if src_v[lo] and src_v[hi]:
            f = (t - src_w[lo]) / (src_w[hi] - src_w[lo])
            out[k], ok[k] = src_r[lo] + f * (src_r[hi] - src_r[lo]), True

    warning = (
        f"'{spectrum.name}' was linearly interpolated onto {target_name}. This is NOT "
        "an instrument-response (bandpass) convolution: the result keeps the source "
        "instrument's resolution, not that of the target grid, and is not equivalent "
        "to a measurement on the target instrument. Fine absorption detail may be "
        "misrepresented."
    )
    metadata = dict(spectrum.metadata)
    # The source FWHM is kept as INFORMATION only.  It describes the source
    # channels, not the new grid, so it is not assigned to fwhm_nm.
    src_fwhm = spectrum.fwhm_nm
    metadata["resampled_from"] = {
        "name": spectrum.name,
        "n_channels": spectrum.n_channels,
        "wavelength_range_nm": (float(src_w.min()), float(src_w.max())),
        "method": "linear interpolation of channel centres",
        "instrument_response_convolved": False,
        "source_fwhm_known": src_fwhm is not None,
        "source_fwhm_range_nm": (
            None if src_fwhm is None else (float(src_fwhm.min()), float(src_fwhm.max()))
        ),
        "target_grid": target_name,
    }
    return Spectrum(
        wavelength_nm=tgt,
        reflectance=out,
        valid=ok,
        # The original measurements belong to the source grid, not this one.
        original_reflectance=np.full(tgt.size, np.nan),
        fwhm_nm=None,
        name=spectrum.name,
        metadata=metadata,
        operations=spectrum.operations + (
            f"explicit linear resampling onto {target_name} ({tgt.size} channels, "
            f"{int(ok.sum())} valid; no extrapolation, no interpolation across "
            "invalid channels; no instrument-response convolution; FWHM set to unknown)",
        ),
        warnings=spectrum.warnings + (warning,),
    )
