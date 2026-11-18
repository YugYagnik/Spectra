"""
Unit tests for src.spectral.analysis.

All tests operate on in-memory DataFrames — no file I/O, no Streamlit.
"""

import pandas as pd
import pytest

from src.data.schema import REFLECTANCE_COL, WAVELENGTH_COL
from src.spectral.analysis import (
    compute_summary_statistics,
    find_peak_reflectance,
    find_trough_reflectance,
    get_reflectance_range,
    get_spectral_range,
)


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            WAVELENGTH_COL: [400.0, 500.0, 600.0, 700.0, 800.0],
            REFLECTANCE_COL: [0.10, 0.25, 0.40, 0.30, 0.15],
        }
    )


# ---------------------------------------------------------------------------
# get_spectral_range
# ---------------------------------------------------------------------------

class TestGetSpectralRange:
    def test_returns_correct_min_max(self, sample_df):
        low, high = get_spectral_range(sample_df)
        assert low == pytest.approx(400.0)
        assert high == pytest.approx(800.0)

    def test_single_row(self):
        df = pd.DataFrame({WAVELENGTH_COL: [550.0], REFLECTANCE_COL: [0.2]})
        low, high = get_spectral_range(df)
        assert low == high == pytest.approx(550.0)


# ---------------------------------------------------------------------------
# get_reflectance_range
# ---------------------------------------------------------------------------

class TestGetReflectanceRange:
    def test_returns_correct_min_max(self, sample_df):
        low, high = get_reflectance_range(sample_df)
        assert low == pytest.approx(0.10)
        assert high == pytest.approx(0.40)


# ---------------------------------------------------------------------------
# find_peak_reflectance
# ---------------------------------------------------------------------------

class TestFindPeakReflectance:
    def test_finds_correct_peak(self, sample_df):
        wl, ref = find_peak_reflectance(sample_df)
        assert wl == pytest.approx(600.0)
        assert ref == pytest.approx(0.40)

    def test_peak_on_single_row(self):
        df = pd.DataFrame({WAVELENGTH_COL: [550.0], REFLECTANCE_COL: [0.2]})
        wl, ref = find_peak_reflectance(df)
        assert wl == pytest.approx(550.0)
        assert ref == pytest.approx(0.2)


# ---------------------------------------------------------------------------
# find_trough_reflectance
# ---------------------------------------------------------------------------

class TestFindTroughReflectance:
    def test_finds_correct_trough(self, sample_df):
        wl, ref = find_trough_reflectance(sample_df)
        assert wl == pytest.approx(400.0)
        assert ref == pytest.approx(0.10)


# ---------------------------------------------------------------------------
# compute_summary_statistics
# ---------------------------------------------------------------------------

class TestComputeSummaryStatistics:
    def test_returns_dataframe(self, sample_df):
        summary = compute_summary_statistics(sample_df)
        assert isinstance(summary, pd.DataFrame)

    def test_has_required_rows(self, sample_df):
        summary = compute_summary_statistics(sample_df)
        assert WAVELENGTH_COL in summary.index
        assert REFLECTANCE_COL in summary.index

    def test_has_required_stats_columns(self, sample_df):
        summary = compute_summary_statistics(sample_df)
        for stat in ("min", "max", "mean", "std", "count"):
            assert stat in summary.columns

    def test_count_equals_row_count(self, sample_df):
        summary = compute_summary_statistics(sample_df)
        assert summary.loc[WAVELENGTH_COL, "count"] == len(sample_df)
