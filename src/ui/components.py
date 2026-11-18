"""
Reusable UI widgets for the Spectra application.

Each function is responsible for one self-contained piece of the interface.
Business logic and figure construction are delegated to the data and
visualisation layers; this module only handles Streamlit rendering.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import streamlit as st

from src.data.loader import LoadResult
from src.services.spectrum_workflow import LoadedUpload, load_upload
from src.spectral.analysis import (
    compute_summary_statistics,
    find_peak_reflectance,
    find_trough_reflectance,
    get_reflectance_range,
    get_spectral_range,
)
from src.visualisation.plots import reflectance_curve


@dataclass(frozen=True)
class UploadedSpectrum:
    """A CSV that passed the loader, with the exact bytes it came from."""

    data: pd.DataFrame          # loader output, values as uploaded
    content: bytes
    file_name: str | None
    sha256: str
    loaded: LoadedUpload | None = None   # the shared workflow's view of the same upload


def upload_and_validate(show_header: bool = True) -> UploadedSpectrum | None:
    """
    Render the file uploader, the loader's feedback and the dataset preview.

    Returns the validated upload, or ``None`` if there is no file or the
    loader found blocking errors.
    """
    if show_header:
        st.header("Spectral analysis")

    uploaded_file = st.file_uploader(
        "Upload a reflectance spectrum (CSV)",
        type=["csv"],
        help="A CSV file with a header row and two columns: "
             "wavelength_nm (wavelength) and reflectance.",
    )

    if uploaded_file is None:
        st.info("Upload a CSV file to begin spectral analysis.")
        return None

    loaded = load_upload(uploaded_file.getvalue(), getattr(uploaded_file, "name", None))
    result: LoadResult = loaded.load

    # --- Validation feedback ---
    _render_validation_feedback(result)

    if result.data is None:
        # Blocking errors — nothing more to render.
        return None

    df = result.data

    st.success("Dataset uploaded successfully.")

    # --- Dataset preview ---
    st.subheader("Dataset preview")
    st.caption(f"First rows of {len(df)} after validation, with values as uploaded.")
    st.dataframe(df.head())

    return UploadedSpectrum(
        data=df,
        content=loaded.content,
        file_name=loaded.file_name,
        sha256=loaded.sha256,
        loaded=loaded,
    )


def render_dataset_overview(df: pd.DataFrame) -> None:
    """Metrics, reflectance curve and summary statistics (wavelength in nm)."""
    # --- Spectral metrics ---
    render_spectral_metrics(df)

    # --- Reflectance curve ---
    st.subheader("Spectral reflectance curve")
    fig = reflectance_curve(df)
    st.plotly_chart(fig)

    # --- Summary statistics ---
    with st.expander("Summary statistics"):
        summary = compute_summary_statistics(df)
        st.dataframe(summary)


def render_upload_section(show_header: bool = True) -> None:
    """
    Upload, validate, preview and plot a CSV (data in nm and fraction).

    ``show_header=False`` omits the section heading when the calling page
    already has its own title.
    """
    upload = upload_and_validate(show_header)
    if upload is not None:
        render_dataset_overview(upload.data)


def _render_validation_feedback(result: LoadResult) -> None:
    """Display any errors and warnings returned by the loader."""
    for error in result.validation.errors:
        st.error(error)
    for warning in result.validation.warnings:
        st.warning(warning)


def render_spectral_metrics(df) -> None:
    """Render a row of key spectral metrics as Streamlit metric cards."""
    wl_min, wl_max = get_spectral_range(df)
    ref_min, ref_max = get_reflectance_range(df)
    peak_wl, peak_ref = find_peak_reflectance(df)
    trough_wl, trough_ref = find_trough_reflectance(df)

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Wavelength range (nm)", f"{wl_min:.1f} – {wl_max:.1f}")
    col2.metric("Reflectance range", f"{ref_min:.4f} – {ref_max:.4f}")
    col3.metric("Peak reflectance", f"{peak_ref:.4f}", f"at {peak_wl:.1f} nm",
                delta_color="off")
    col4.metric("Lowest reflectance", f"{trough_ref:.4f}", f"at {trough_wl:.1f} nm",
                delta_color="off",
                help="The lowest value in the spectrum. It is not necessarily an "
                     "absorption feature (it can be at the edge of the range).")
