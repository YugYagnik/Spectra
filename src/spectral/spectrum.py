"""
Immutable spectrum container used by preprocessing and matching.

Design rules
------------
* A ``Spectrum`` always keeps its FULL wavelength grid.  Invalid or excluded
  channels are not removed; they are flagged ``False`` in ``valid``.  This keeps
  every reflectance value paired with the wavelength it was measured at, and
  lets two spectra be checked for grid compatibility channel by channel.
* Arrays are read-only copies.  Every operation returns a NEW ``Spectrum``;
  inputs are never modified.
* ``original_reflectance`` holds the values exactly as supplied (including
  sentinel / NaN / inf) and is carried through every operation unchanged.
* ``operations`` is an ordered log of everything applied, in plain words, so
  preprocessing is always visible in results.

Wavelengths are in nanometres throughout.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Mapping

import numpy as np
import pandas as pd

from src.data.invalid_values import invalid_value_mask  # sentinel, NaN, +/-inf (re-exported)
from src.data.schema import REFLECTANCE_COL, WAVELENGTH_COL


def _frozen(arr: Any, dtype=float) -> np.ndarray:
    out = np.array(arr, dtype=dtype, copy=True)
    out.flags.writeable = False
    return out


@dataclass(frozen=True)
class Spectrum:
    """
    A reflectance spectrum on an explicit wavelength grid.

    Attributes
    ----------
    wavelength_nm:
        Channel centres in nm.  Finite and strictly increasing (enforced).
    reflectance:
        Current (possibly preprocessed) values, one per channel.
    valid:
        Boolean mask; only ``True`` channels may be used in any calculation.
    original_reflectance:
        Values as originally supplied; never changed by preprocessing.
    fwhm_nm:
        Per-channel bandpass (FWHM) in nm, or ``None`` if unknown.
    name:
        Short label for display.
    metadata:
        Provenance (mineral, sample ID, instrument, source file, ...).
    operations:
        Ordered, human-readable log of operations applied.
    warnings:
        Accumulated cautions raised by operations (e.g. interpolation used).
    """

    wavelength_nm: np.ndarray
    reflectance: np.ndarray
    valid: np.ndarray
    original_reflectance: np.ndarray
    fwhm_nm: np.ndarray | None = None
    name: str = "spectrum"
    metadata: Mapping[str, Any] = field(default_factory=dict)
    operations: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        wl = _frozen(self.wavelength_nm)
        refl = _frozen(self.reflectance)
        valid = _frozen(self.valid, dtype=bool)
        orig = _frozen(self.original_reflectance)
        fwhm = None if self.fwhm_nm is None else _frozen(self.fwhm_nm)

        if wl.ndim != 1:
            raise ValueError(f"wavelength_nm must be 1-D; got shape {wl.shape}.")
        n = len(wl)
        for label, arr in (("reflectance", refl), ("valid", valid), ("original_reflectance", orig)):
            if arr.shape != (n,):
                raise ValueError(
                    f"'{self.name}': {label} has shape {arr.shape} but the wavelength "
                    f"grid has {n} channels; values cannot be paired with wavelengths."
                )
        if fwhm is not None and fwhm.shape != (n,):
            raise ValueError(f"'{self.name}': fwhm_nm has shape {fwhm.shape}, expected ({n},).")
        if fwhm is not None and not (np.isfinite(fwhm).all() and (fwhm > 0).all()):
            raise ValueError(
                f"'{self.name}': fwhm_nm must be finite and positive for every channel; "
                "use fwhm_nm=None if the bandpass is unknown."
            )
        if n == 0:
            raise ValueError(f"'{self.name}': spectrum has no channels.")
        if not np.isfinite(wl).all():
            raise ValueError(f"'{self.name}': wavelength grid contains NaN or infinite values.")
        if n > 1 and not (np.diff(wl) > 0).all():
            raise ValueError(f"'{self.name}': wavelengths must be strictly increasing.")
        # Invariant: a channel whose current value is not finite is never valid.
        valid = _frozen(valid & ~invalid_value_mask(refl), dtype=bool)

        object.__setattr__(self, "wavelength_nm", wl)
        object.__setattr__(self, "reflectance", refl)
        object.__setattr__(self, "valid", valid)
        object.__setattr__(self, "original_reflectance", orig)
        object.__setattr__(self, "fwhm_nm", fwhm)
        object.__setattr__(self, "metadata", dict(self.metadata))
        object.__setattr__(self, "operations", tuple(self.operations))
        object.__setattr__(self, "warnings", tuple(self.warnings))

    # -- construction --------------------------------------------------------

    @classmethod
    def from_arrays(
        cls,
        wavelength_nm,
        reflectance,
        *,
        fwhm_nm=None,
        name: str = "spectrum",
        metadata: Mapping[str, Any] | None = None,
    ) -> "Spectrum":
        """
        Build a spectrum from paired arrays.

        Invalid values (USGS sentinel, NaN, +/-inf) are flagged invalid and the
        masking is recorded as the first operation.  Lengths must match exactly;
        nothing is truncated or padded.
        """
        refl = np.asarray(reflectance, dtype=float)
        wl = np.asarray(wavelength_nm, dtype=float)
        if refl.shape != wl.shape:
            raise ValueError(
                f"'{name}': {wl.size} wavelengths but {refl.size} reflectance values; "
                "they cannot be safely paired."
            )
        bad = invalid_value_mask(refl)
        return cls(
            wavelength_nm=wl,
            reflectance=refl,
            valid=~bad,
            original_reflectance=refl,
            fwhm_nm=fwhm_nm,
            name=name,
            metadata=metadata or {},
            operations=(
                f"invalid-channel masking: {int(bad.sum())} of {bad.size} channels "
                "flagged invalid (USGS sentinel -1.23e34, NaN or infinity)",
            ),
        )

    @classmethod
    def from_dataframe(
        cls, df: pd.DataFrame, *, name: str = "spectrum", metadata: Mapping[str, Any] | None = None
    ) -> "Spectrum":
        """Build from a DataFrame with the app's ``wavelength_nm`` / ``reflectance`` columns."""
        missing = [c for c in (WAVELENGTH_COL, REFLECTANCE_COL) if c not in df.columns]
        if missing:
            raise ValueError(f"DataFrame is missing column(s): {missing}")
        return cls.from_arrays(
            df[WAVELENGTH_COL].to_numpy(dtype=float),
            df[REFLECTANCE_COL].to_numpy(dtype=float),
            name=name,
            metadata=metadata,
        )

    # -- derived views -------------------------------------------------------

    @property
    def n_channels(self) -> int:
        return len(self.wavelength_nm)

    @property
    def n_valid(self) -> int:
        return int(self.valid.sum())

    @property
    def fwhm_known(self) -> bool:
        """True if per-channel bandpass (FWHM) is available for this spectrum."""
        return self.fwhm_nm is not None

    @property
    def is_resampled(self) -> bool:
        """True if this spectrum was produced by ``resample_linear`` (no response convolution)."""
        return "resampled_from" in self.metadata

    @property
    def valid_wavelength_range_nm(self) -> tuple[float, float] | None:
        if self.n_valid == 0:
            return None
        w = self.wavelength_nm[self.valid]
        return float(w.min()), float(w.max())

    def to_dataframe(self) -> pd.DataFrame:
        """Valid channels only, as ``wavelength_nm`` / ``reflectance`` (for plotting)."""
        return pd.DataFrame(
            {
                WAVELENGTH_COL: self.wavelength_nm[self.valid].copy(),
                REFLECTANCE_COL: self.reflectance[self.valid].copy(),
            }
        )

    # -- internal helper for operations ---------------------------------------

    def _derive(
        self,
        *,
        operation: str,
        reflectance: np.ndarray | None = None,
        valid: np.ndarray | None = None,
        warning: str | None = None,
        **changes: Any,
    ) -> "Spectrum":
        """Return a new spectrum with the given changes and the operation logged."""
        return replace(
            self,
            reflectance=self.reflectance if reflectance is None else reflectance,
            valid=self.valid if valid is None else valid,
            operations=self.operations + (operation,),
            warnings=self.warnings + ((warning,) if warning else ()),
            **changes,
        )
