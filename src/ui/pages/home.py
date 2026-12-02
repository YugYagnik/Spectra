"""Home: what Spectra is, the two analysis pathways, and honest scope."""

from __future__ import annotations

import streamlit as st

from src.ui.layout import APP_NAME, TAGLINE


def render() -> None:
    from src.ui.navigation import page  # imported here to avoid a circular import

    st.title(APP_NAME)
    st.subheader(TAGLINE)
    st.markdown(
        "Spectra helps you look closely at planetary surfaces using two kinds of data: "
        "**photographs**, which show what a surface looks like, and **reflectance spectra**, "
        "which measure how a material reflects light at many wavelengths. Each answers "
        "different questions, and Spectra keeps them separate so the results stay honest."
    )

    st.write("")
    a, b = st.columns(2, gap="large")
    with a, st.container(border=True):
        st.markdown("#### Analyse a reflectance spectrum")
        st.markdown(
            "Upload a spectrum as a CSV file. Spectra checks the data, plots it, reports "
            "basic measurements and ranks its numerical similarity to USGS laboratory "
            "reference spectra."
        )
        st.caption("Available now. Comparison uses a provisional set of eight laboratory "
                   "reference spectra; results are candidates, not identifications.")
        st.page_link(page("spectrum"), label="Open reflectance spectrum analysis",
                     icon=":material/arrow_forward:")
    with b, st.container(border=True):
        st.markdown("#### Analyse a planetary photograph")
        st.markdown(
            "Upload an ordinary colour photograph of Mars, the Moon or another body to "
            "examine brightness, colour and exposure, with plain-language explanations."
        )
        st.caption("In development. The page describes what it will do.")
        st.page_link(page("photograph"), label="Open planetary photograph analysis",
                     icon=":material/arrow_forward:")

    st.divider()
    st.subheader("Images and spectra answer different questions")
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("**A photograph** records three broad colour bands (red, green and blue).")
        st.markdown(
            "- Shows shape, texture, craters, layering and brightness differences.\n"
            "- Reveals colour contrasts that suggest where surface materials differ.\n"
            "- Colour depends on the camera, its settings, processing, lighting and atmosphere.\n"
            "- **Cannot establish mineral composition on its own.**"
        )
    with right:
        st.markdown("**A reflectance spectrum** records reflectance in many narrow wavelength channels.")
        st.markdown(
            "- Shows absorption features linked to particular minerals and to water or hydroxyl.\n"
            "- Can be compared with laboratory spectra of known samples.\n"
            "- Is affected by grain size, mixing, viewing geometry and the instrument.\n"
            "- A close match is **evidence, not proof**, of what a material is."
        )

    st.divider()
    can, cannot = st.columns(2, gap="large")
    with can:
        st.subheader("What Spectra does today")
        st.markdown(
            "- Validates an uploaded reflectance spectrum and explains any problems.\n"
            "- Plots the spectrum and reports basic measurements.\n"
            "- Ranks its numerical similarity (SAM or RMSE) to eight USGS laboratory "
            "reference spectra, with resampling only after you approve it.\n"
            "- Explains the methods it uses and where its reference data come from."
        )
    with cannot:
        st.subheader("What Spectra does not do")
        st.markdown(
            "- Identify minerals definitively. Spectral comparisons rank similarity only.\n"
            "- Determine mineral composition from an RGB photograph.\n"
            "- Treat laboratory reference spectra as equivalent to planetary observations.\n"
            "- Report probabilities or confidence percentages."
        )
    st.page_link(page("learn"), label="Learn how the methods work",
                 icon=":material/school:")
