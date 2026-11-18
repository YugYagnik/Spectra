"""Explore → Reference library: introduces the USGS references (metadata only for now)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.data.catalogue import CATALOGUE
from src.data.usgs_schema import ARCHIVE_ZIP_RELPATH
from src.spectral.references import default_archive_path
from src.ui.layout import page_header


def render() -> None:
    page_header(
        "Reference library",
        "Laboratory reflectance spectra of known mineral samples, used as references "
        "when comparing spectra.",
    )
    st.markdown(
        "Spectra's references come from the **USGS Spectral Library Version 7**, a public "
        "collection of spectra measured in the laboratory on carefully described samples. "
        "Spectra currently uses eight spectra measured on the same Beckman spectrometer, "
        "so they share one wavelength grid. Plots of each reference spectrum will be "
        "available on this page in a later update."
    )

    if default_archive_path().is_file():
        st.success("The USGS reference archive is installed.", icon=":material/check_circle:")
    else:
        st.warning(
            "The USGS reference archive is not installed, so reference spectra cannot be "
            "shown or compared yet. Everything else in Spectra still works.",
            icon=":material/info:",
        )
        with st.expander("How to install the reference archive"):
            st.markdown(
                "1. In a web browser, open the USGS data release "
                "[10.5066/F7RR1WDJ](https://doi.org/10.5066/F7RR1WDJ) and find the "
                "**ASCIIdata** item.\n"
                "2. Download `ASCIIdata_splib07a.zip` (about 21 MB).\n"
                f"3. Save it, without extracting, as `{ARCHIVE_ZIP_RELPATH}` in the "
                "Spectra folder, then reload this page."
            )

    st.subheader("Reference spectra")
    rows = [
        {
            "Mineral": e.display_name.split(" (")[0],
            "Sample ID": e.sample_id,
            "Mineral class": e.mineral_class,
            "Instrument": f"Beckman ({e.spectrometer_code})",
        }
        for e in CATALOGUE.values()
    ]
    st.dataframe(pd.DataFrame(rows), hide_index=True)
    st.caption(
        "These are laboratory measurements of prepared samples. They are not equivalent "
        "to observations of a planetary surface, which are affected by lighting, "
        "atmosphere, mixing and the instrument. Whether each sample is natural or "
        "synthetic is not stated in the archive."
    )
