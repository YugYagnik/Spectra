"""Learn → Methods and sources: plain-language background and data attribution."""

from __future__ import annotations

import streamlit as st

from src.data.usgs_schema import USGS_CITATION, USGS_LICENSE
from src.ui.layout import page_header


def render() -> None:
    page_header(
        "Methods and sources",
        "Short explanations of the ideas behind Spectra, and where its data come from.",
    )

    st.header("Reflectance spectra")
    st.markdown(
        "A reflectance spectrum shows what fraction of incoming light a surface reflects "
        "at each wavelength. Laboratory spectra, like those in the USGS library, are "
        "measured under controlled lighting on prepared samples. Spectra plots wavelength "
        "in nanometres (nm); 1000 nm equals 1 micrometre (µm)."
    )

    st.header("Spectral signatures")
    st.markdown(
        "Many minerals absorb light at characteristic wavelengths, producing dips in their "
        "spectra. In the visible and near-infrared, for example:\n\n"
        "- iron in minerals such as olivine and pyroxene causes broad absorptions near "
        "1 µm, and pyroxenes also near 2 µm;\n"
        "- water and hydroxyl produce absorptions near 1.4 and 1.9 µm;\n"
        "- metal–hydroxyl bonds in clay minerals produce narrower features near 2.2–2.3 µm.\n\n"
        "The position, depth and shape of these features are what spectral comparison relies "
        "on. Grain size, mixing, temperature and viewing geometry also change a spectrum, so "
        "the same mineral does not always look identical."
    )

    st.header("Comparing spectra")
    st.subheader("Spectral Angle Mapper (SAM)")
    st.markdown(
        "SAM treats each spectrum as a list of numbers and measures the angle between them. "
        "An angle of 0 means the two spectra have the same shape. Making a spectrum uniformly "
        "brighter or darker does not change the angle, so SAM focuses on shape. Lower angles "
        "mean more similar spectra."
    )
    st.subheader("Root mean square error (RMSE)")
    st.markdown(
        "RMSE is the typical size of the difference between two spectra, channel by channel. "
        "0 means identical values. Unlike SAM, RMSE is affected by overall brightness, so "
        "spectra are usually normalised to a common scale before comparison."
    )
    st.subheader("Continuum removal")
    st.markdown(
        "Continuum removal divides a spectrum by an upper envelope drawn over it (its convex "
        "hull). Absorption features then appear as dips below 1, making their position and "
        "depth easier to compare, while broad slopes are reduced. The result depends on the "
        "wavelength range chosen."
    )
    st.info(
        "A similarity score ranks how closely two spectra agree numerically. It is not a "
        "probability, and a close match does not by itself identify a mineral.",
        icon=":material/info:",
    )

    st.header("Why a photograph cannot establish mineral composition")
    st.markdown(
        "An ordinary colour camera records three broad bands of visible light (red, green and "
        "blue, together spanning roughly 400–700 nm). Most diagnostic mineral absorptions are "
        "much narrower than these bands, or lie in the near-infrared beyond what the camera "
        "records. Recorded colour also depends on the camera's sensor, white balance, image "
        "processing, lighting and atmosphere (dust on Mars, or Earth's atmosphere for "
        "telescope images), and different materials can produce the same colour.\n\n"
        "A photograph can show surface features, brightness differences and colour contrasts "
        "that suggest where materials differ. Establishing what those materials are requires "
        "spectra or other measurements."
    )

    st.header("Sources")
    st.markdown("**USGS Spectral Library Version 7**")
    st.markdown(USGS_CITATION)
    st.caption(USGS_LICENSE)
