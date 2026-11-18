"""
Unit tests for src.data.loader.

Tests cover column validation, numeric coercion, missing-value handling,
duplicate wavelength detection, and wavelength ordering.
"""

import io

import pandas as pd
import pytest

from src.data.loader import load_spectral_csv
from src.data.schema import REFLECTANCE_COL, WAVELENGTH_COL


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_csv(content: str) -> io.BytesIO:
    """Wrap a CSV string in a BytesIO so the loader treats it like an upload."""
    return io.BytesIO(content.encode())


def _valid_csv() -> io.BytesIO:
    return _make_csv(
        "wavelength_nm,reflectance\n"
        "400,0.10\n"
        "500,0.20\n"
        "600,0.15\n"
    )


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------

class TestHappyPath:
    def test_returns_dataframe_on_valid_csv(self):
        result = load_spectral_csv(_valid_csv())
        assert result.data is not None
        assert len(result.data) == 3

    def test_no_errors_on_valid_csv(self):
        result = load_spectral_csv(_valid_csv())
        assert result.validation.is_valid

    def test_no_warnings_on_clean_csv(self):
        result = load_spectral_csv(_valid_csv())
        assert result.validation.warnings == []

    def test_columns_preserved(self):
        result = load_spectral_csv(_valid_csv())
        assert WAVELENGTH_COL in result.data.columns
        assert REFLECTANCE_COL in result.data.columns


# ---------------------------------------------------------------------------
# Column validation
# ---------------------------------------------------------------------------

class TestColumnValidation:
    def test_missing_reflectance_column(self):
        csv = _make_csv("wavelength_nm,intensity\n400,0.1\n")
        result = load_spectral_csv(csv)
        assert not result.validation.is_valid
        assert result.data is None
        assert any("reflectance" in e for e in result.validation.errors)

    def test_missing_wavelength_column(self):
        csv = _make_csv("freq,reflectance\n400,0.1\n")
        result = load_spectral_csv(csv)
        assert not result.validation.is_valid

    def test_both_columns_missing(self):
        csv = _make_csv("a,b\n1,2\n")
        result = load_spectral_csv(csv)
        assert not result.validation.is_valid
        assert result.data is None


# ---------------------------------------------------------------------------
# Non-numeric values
# ---------------------------------------------------------------------------

class TestNonNumericValues:
    def test_non_numeric_reflectance_causes_error(self):
        csv = _make_csv(
            "wavelength_nm,reflectance\n"
            "400,0.1\n"
            "500,bad\n"
            "600,0.2\n"
        )
        result = load_spectral_csv(csv)
        assert not result.validation.is_valid
        assert any("non-numeric" in e for e in result.validation.errors)

    def test_non_numeric_wavelength_causes_error(self):
        csv = _make_csv(
            "wavelength_nm,reflectance\n"
            "400,0.1\n"
            "five_hundred,0.2\n"
        )
        result = load_spectral_csv(csv)
        assert not result.validation.is_valid


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

class TestMissingValues:
    def test_rows_with_nan_are_dropped_with_warning(self):
        csv = _make_csv(
            "wavelength_nm,reflectance\n"
            "400,0.1\n"
            "500,\n"       # missing reflectance
            "600,0.2\n"
        )
        result = load_spectral_csv(csv)
        assert result.validation.is_valid          # warnings, not errors
        assert result.data is not None
        assert len(result.data) == 2
        assert any("missing" in w.lower() for w in result.validation.warnings)

    def test_all_rows_missing_returns_error(self):
        csv = _make_csv("wavelength_nm,reflectance\n,\n,\n")
        result = load_spectral_csv(csv)
        assert not result.validation.is_valid
        assert result.data is None


# ---------------------------------------------------------------------------
# Duplicate wavelengths
# ---------------------------------------------------------------------------

class TestDuplicateWavelengths:
    def test_duplicate_wavelengths_produce_warning(self):
        csv = _make_csv(
            "wavelength_nm,reflectance\n"
            "400,0.1\n"
            "400,0.2\n"   # duplicate
            "600,0.3\n"
        )
        result = load_spectral_csv(csv)
        assert result.validation.is_valid          # warning, not error
        assert any("duplicate" in w.lower() for w in result.validation.warnings)

    def test_no_duplicates_produces_no_warning(self):
        result = load_spectral_csv(_valid_csv())
        assert not any("duplicate" in w.lower() for w in result.validation.warnings)


# ---------------------------------------------------------------------------
# Wavelength ordering
# ---------------------------------------------------------------------------

class TestWavelengthOrdering:
    def test_unsorted_input_is_sorted_with_warning(self):
        csv = _make_csv(
            "wavelength_nm,reflectance\n"
            "600,0.3\n"
            "400,0.1\n"
            "500,0.2\n"
        )
        result = load_spectral_csv(csv)
        assert result.validation.is_valid
        assert list(result.data[WAVELENGTH_COL]) == [400.0, 500.0, 600.0]
        assert any("order" in w.lower() or "ascending" in w.lower()
                   for w in result.validation.warnings)

    def test_already_sorted_produces_no_order_warning(self):
        result = load_spectral_csv(_valid_csv())
        assert not any("order" in w.lower() for w in result.validation.warnings)


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_empty_file_returns_error(self):
        csv = _make_csv("wavelength_nm,reflectance\n")
        result = load_spectral_csv(csv)
        assert not result.validation.is_valid

    def test_unparseable_file_returns_error(self):
        csv = io.BytesIO(b"\xff\xfe garbage not csv")
        result = load_spectral_csv(csv)
        assert not result.validation.is_valid

    def test_single_row_is_valid(self):
        csv = _make_csv("wavelength_nm,reflectance\n550,0.25\n")
        result = load_spectral_csv(csv)
        assert result.validation.is_valid
        assert len(result.data) == 1
