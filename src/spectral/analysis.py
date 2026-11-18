"""
Spectral analysis functions.

All functions are pure: they accept pandas Series / DataFrames and return
computed values.  No Streamlit, no Plotly, no AI — just data in, data out.

Only calculations that can be derived directly from user-supplied data are
implemented here.  No mineral identification or spectral library matching
is performed.
"""

from __future__ import annotations

import pandas as pd

from src.data.schema import REFLECTANCE_COL, WAVELENGTH_COL


def compute_summary_statistics(df: pd.DataFrame) -> pd.DataFrame:
    """
    Return a small summary table of key descriptive statistics for the
    wavelength and reflectance columns.

    Parameters
    ----------
    df:
        A clean spectral DataFrame containing at least ``wavelength_nm``
        and ``reflectance`` columns.

    Returns
    -------
    pd.DataFrame
        A transposed summary with index = column name and columns for
        min, max, mean, std, and count.
    """
    cols = [WAVELENGTH_COL, REFLECTANCE_COL]
    summary = df[cols].agg(["min", "max", "mean", "std", "count"]).T
    summary.index.name = "column"
    return summary.round(4)


def get_spectral_range(df: pd.DataFrame) -> tuple[float, float]:
    """
    Return the (min, max) wavelength values covered by the dataset.

    Parameters
    ----------
    df:
        A clean spectral DataFrame.

    Returns
    -------
    tuple[float, float]
        ``(min_wavelength_nm, max_wavelength_nm)``
    """
    wl = df[WAVELENGTH_COL]
    return float(wl.min()), float(wl.max())


def get_reflectance_range(df: pd.DataFrame) -> tuple[float, float]:
    """
    Return the (min, max) reflectance values in the dataset.

    Parameters
    ----------
    df:
        A clean spectral DataFrame.

    Returns
    -------
    tuple[float, float]
        ``(min_reflectance, max_reflectance)``
    """
    ref = df[REFLECTANCE_COL]
    return float(ref.min()), float(ref.max())


def find_peak_reflectance(df: pd.DataFrame) -> tuple[float, float]:
    """
    Return the wavelength and reflectance value at the maximum reflectance.

    Parameters
    ----------
    df:
        A clean spectral DataFrame.

    Returns
    -------
    tuple[float, float]
        ``(wavelength_nm, reflectance)`` at the peak.
    """
    idx = df[REFLECTANCE_COL].idxmax()
    return (
        float(df.loc[idx, WAVELENGTH_COL]),
        float(df.loc[idx, REFLECTANCE_COL]),
    )


def find_trough_reflectance(df: pd.DataFrame) -> tuple[float, float]:
    """
    Return the wavelength and reflectance value at the minimum reflectance.

    Parameters
    ----------
    df:
        A clean spectral DataFrame.

    Returns
    -------
    tuple[float, float]
        ``(wavelength_nm, reflectance)`` at the absorption trough.
    """
    idx = df[REFLECTANCE_COL].idxmin()
    return (
        float(df.loc[idx, WAVELENGTH_COL]),
        float(df.loc[idx, REFLECTANCE_COL]),
    )
