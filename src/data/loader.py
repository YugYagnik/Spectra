"""
CSV ingestion and data-quality validation for spectral datasets.

All validation logic returns structured results so that the UI layer
can render appropriate feedback without any business logic leaking
into Streamlit components.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import IO

import pandas as pd

from src.data.schema import REFLECTANCE_COL, REQUIRED_COLUMNS, WAVELENGTH_COL


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------

@dataclass
class ValidationResult:
    """Collects warnings and errors found during data-quality checks."""

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        """True when there are no blocking errors."""
        return len(self.errors) == 0


@dataclass
class LoadResult:
    """Outcome of a load-and-validate operation."""

    data: pd.DataFrame | None
    validation: ValidationResult


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _check_required_columns(df: pd.DataFrame, result: ValidationResult) -> bool:
    """Return True if all required columns are present; otherwise add an error."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        result.errors.append(
            f"Missing required column(s): {', '.join(missing)}. "
            f"Expected: {', '.join(REQUIRED_COLUMNS)}."
        )
        return False
    return True


def _check_non_numeric(df: pd.DataFrame, result: ValidationResult) -> None:
    """Coerce required columns to numeric; report rows that cannot be parsed."""
    for col in (WAVELENGTH_COL, REFLECTANCE_COL):
        coerced = pd.to_numeric(df[col], errors="coerce")
        bad_count = int(coerced.isna().sum() - df[col].isna().sum())
        if bad_count > 0:
            result.errors.append(
                f"Column '{col}' contains {bad_count} non-numeric value(s). "
                "All values must be numbers."
            )
        # Replace the column with the coerced version so downstream checks
        # work on clean numerics even if we later drop NaN rows.
        df[col] = coerced


def _check_missing_values(df: pd.DataFrame, result: ValidationResult) -> int:
    """
    Report rows with missing values in required columns and return the
    number of rows that will be dropped.
    """
    mask = df[list(REQUIRED_COLUMNS)].isna().any(axis=1)
    n_missing = int(mask.sum())
    if n_missing > 0:
        result.warnings.append(
            f"{n_missing} row(s) with missing values were removed."
        )
    return n_missing


def _check_duplicate_wavelengths(df: pd.DataFrame, result: ValidationResult) -> None:
    """Warn when the same wavelength appears more than once."""
    duplicates = df[WAVELENGTH_COL][df[WAVELENGTH_COL].duplicated(keep=False)]
    n_unique_dups = int(duplicates.nunique())
    if n_unique_dups > 0:
        result.warnings.append(
            f"{n_unique_dups} wavelength value(s) appear more than once. "
            "Duplicate wavelengths may distort the spectral curve."
        )


def _check_wavelength_ordering(df: pd.DataFrame, result: ValidationResult) -> None:
    """Warn when wavelengths are not monotonically increasing."""
    if not df[WAVELENGTH_COL].is_monotonic_increasing:
        result.warnings.append(
            "Wavelength values are not in ascending order. "
            "The dataset has been sorted automatically."
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def load_spectral_csv(source: IO[bytes] | str) -> LoadResult:
    """
    Read a CSV file and run data-quality checks.

    Parameters
    ----------
    source:
        A file-like object (e.g. from ``st.file_uploader``) or a path string.

    Returns
    -------
    LoadResult
        ``.data`` is None when blocking errors are found; otherwise a clean
        DataFrame sorted by wavelength with NaN rows removed.
        ``.validation`` carries any errors and warnings.
    """
    result = ValidationResult()

    # --- Parse ---
    try:
        df = pd.read_csv(source)
    except Exception as exc:  # noqa: BLE001
        result.errors.append(f"Could not parse CSV: {exc}")
        return LoadResult(data=None, validation=result)

    if df.empty:
        result.errors.append("The uploaded file contains no data rows.")
        return LoadResult(data=None, validation=result)

    # --- Column presence ---
    if not _check_required_columns(df, result):
        return LoadResult(data=None, validation=result)

    # --- Non-numeric values (coerces in place) ---
    _check_non_numeric(df, result)
    if not result.is_valid:
        return LoadResult(data=None, validation=result)

    # --- Drop rows with missing values ---
    n_before = len(df)
    _check_missing_values(df, result)
    df = df.dropna(subset=list(REQUIRED_COLUMNS)).reset_index(drop=True)

    if df.empty:
        result.errors.append(
            "No valid rows remain after removing missing values."
        )
        return LoadResult(data=None, validation=result)

    # --- Duplicate wavelengths ---
    _check_duplicate_wavelengths(df, result)

    # --- Wavelength ordering (sort, then warn) ---
    _check_wavelength_ordering(df, result)
    df = df.sort_values(WAVELENGTH_COL).reset_index(drop=True)

    return LoadResult(data=df, validation=result)
