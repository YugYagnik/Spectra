"""Analyse → Planetary photograph: placeholder describing the planned workflow."""

from __future__ import annotations

import streamlit as st

from src.ui.layout import page_header


def render() -> None:
    page_header(
        "Planetary photograph",
        "Examine an ordinary colour photograph of a planet or moon.",
    )
    st.info(
        "Photograph analysis is not available yet. This page describes what it will do. "
        "No images can be uploaded here at the moment.",
        icon=":material/construction:",
    )

    st.subheader("Planned workflow")
    st.markdown(
        "1. **Upload** a common image file (such as PNG, JPEG or TIFF) of Mars, the Moon "
        "or another body.\n"
        "2. **Check** the file: size, bit depth and whether it can be read safely.\n"
        "3. **View** the original image unchanged.\n"
        "4. **Measure** brightness and colour in each channel, and how much of the image "
        "is over- or under-exposed.\n"
        "5. **Enhance** contrast and colour to make subtle differences easier to see, "
        "always clearly labelled as visual enhancements.\n"
        "6. **Read** plain-language observations, each tied to a measurement."
    )

    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("What a photograph can show")
        st.markdown(
            "- Surface features: craters, layering, dunes, polar caps, the terminator.\n"
            "- Brightness differences across the surface.\n"
            "- Colour contrasts between regions.\n"
            "- Image quality: exposure, saturation and noise."
        )
    with right:
        st.subheader("What it cannot show")
        st.markdown(
            "- **A photograph cannot establish mineral composition.** An RGB camera "
            "records only three broad colour bands, and many different materials can "
            "produce the same colour.\n"
            "- Recorded colour also depends on the camera, white balance, processing, "
            "lighting and atmosphere, so colours are not calibrated measurements.\n"
            "- Determining composition needs spectra or other measurements."
        )
