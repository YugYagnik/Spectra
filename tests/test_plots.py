"""
Unit tests for src.visualisation.plots.

Verifies that figure builders return correctly typed Plotly objects with
the expected structure — no rendering, no Streamlit.
"""

import pandas as pd
import pytest
import plotly.graph_objects as go

from src.data.schema import REFLECTANCE_COL, WAVELENGTH_COL
from src.visualisation.plots import reflectance_curve


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            WAVELENGTH_COL: [400.0, 500.0, 600.0],
            REFLECTANCE_COL: [0.10, 0.25, 0.15],
        }
    )


# ---------------------------------------------------------------------------
# reflectance_curve
# ---------------------------------------------------------------------------

class TestReflectanceCurve:
    def test_returns_figure(self, sample_df):
        fig = reflectance_curve(sample_df)
        assert isinstance(fig, go.Figure)

    def test_has_one_trace(self, sample_df):
        fig = reflectance_curve(sample_df)
        assert len(fig.data) == 1

    def test_trace_is_scatter(self, sample_df):
        fig = reflectance_curve(sample_df)
        assert isinstance(fig.data[0], go.Scatter)

    def test_default_title(self, sample_df):
        fig = reflectance_curve(sample_df)
        assert "Spectral Reflectance Curve" in fig.layout.title.text

    def test_custom_title(self, sample_df):
        fig = reflectance_curve(sample_df, title="My Custom Title")
        assert "My Custom Title" in fig.layout.title.text

    def test_x_axis_label(self, sample_df):
        fig = reflectance_curve(sample_df)
        assert "nm" in fig.layout.xaxis.title.text.lower()

    def test_x_data_matches_input(self, sample_df):
        fig = reflectance_curve(sample_df)
        assert list(fig.data[0].x) == list(sample_df[WAVELENGTH_COL])

    def test_y_data_matches_input(self, sample_df):
        fig = reflectance_curve(sample_df)
        assert list(fig.data[0].y) == list(sample_df[REFLECTANCE_COL])
