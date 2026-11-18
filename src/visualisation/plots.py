"""
Plotly figure builders for spectral data.

Every function accepts a DataFrame and returns a ``plotly.graph_objects.Figure``.
No ``st.*`` calls are made here — rendering is the responsibility of the UI layer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.data.schema import AXIS_LABELS, REFLECTANCE_COL, WAVELENGTH_COL

if TYPE_CHECKING:  # avoid importing the matching engine at plot-module import time
    from src.spectral.matching import ComparisonData


def reflectance_curve(
    df: pd.DataFrame,
    title: str = "Spectral Reflectance Curve",
) -> go.Figure:
    """
    Build a line chart of reflectance vs. wavelength.

    Parameters
    ----------
    df:
        A clean spectral DataFrame containing ``wavelength_nm`` and
        ``reflectance`` columns, sorted by wavelength.
    title:
        Chart title shown above the figure.

    Returns
    -------
    plotly.graph_objects.Figure
    """
    fig = px.line(
        df,
        x=WAVELENGTH_COL,
        y=REFLECTANCE_COL,
        title=title,
        labels=AXIS_LABELS,
    )
    fig.update_layout(
        xaxis_title=AXIS_LABELS[WAVELENGTH_COL],
        yaxis_title=AXIS_LABELS[REFLECTANCE_COL],
        hovermode="x unified",
    )
    fig.update_traces(line=dict(width=1.5))
    return fig


def comparison_figure(comparison: "ComparisonData", title: str | None = None) -> go.Figure:
    """
    Plot an unknown spectrum against one reference, with residuals below.

    Only the channels actually used in the comparison are drawn, after the
    preprocessing recorded in ``comparison.preprocessing``.  The title states
    the score type so it is not mistaken for a probability.
    """
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, row_heights=[0.72, 0.28], vertical_spacing=0.06,
    )
    x = comparison.wavelength_nm
    fig.add_trace(go.Scatter(x=x, y=comparison.unknown_processed, mode="lines",
                             name=f"unknown: {comparison.unknown_name}"), row=1, col=1)
    fig.add_trace(go.Scatter(x=x, y=comparison.reference_processed, mode="lines",
                             name=f"reference: {comparison.reference_name}"), row=1, col=1)
    fig.add_trace(go.Scatter(x=x, y=comparison.residual, mode="lines",
                             name="residual (unknown - reference)"), row=2, col=1)
    fig.add_hline(y=0.0, line=dict(width=1, dash="dot"), row=2, col=1)
    fig.update_layout(
        title=title or (
            f"{comparison.reference_name}: {comparison.score_name} = {comparison.score:.4g} "
            "(lower = closer; not a probability)"
        ),
        hovermode="x unified",
    )
    fig.update_xaxes(title_text=AXIS_LABELS[WAVELENGTH_COL], row=2, col=1)
    fig.update_yaxes(title_text="Reflectance (preprocessed)", row=1, col=1)
    fig.update_yaxes(title_text="Residual", row=2, col=1)
    return fig
