"""
Page-level layout helpers.

Owns ``st.set_page_config`` and any shared chrome (header, footer, dividers)
so branding and layout changes have a single edit point.
"""

from pathlib import Path

import streamlit as st

from src.data.usgs_schema import USGS_LICENSE

APP_NAME = "Spectra"
TAGLINE = "Explore planetary worlds through images and spectra."

_BRAND_DIR = Path(__file__).resolve().parents[2] / "assets" / "brand"
BRAND_LOGO = _BRAND_DIR / "spectra_logo.svg"   # orbit icon + "Spectra" wordmark (sidebar open)
BRAND_ICON = _BRAND_DIR / "spectra_icon.svg"   # orbit icon only (sidebar collapsed)


def configure_page() -> None:
    """Call once at the top of app.py before any other Streamlit calls."""
    st.set_page_config(
        page_title=APP_NAME,
        layout="wide",
        initial_sidebar_state="expanded",
    )


def render_brand() -> None:
    """
    Sidebar brand at the very top of the sidebar, above the navigation.

    Uses Streamlit's built-in ``st.logo`` so the brand sits in the sidebar
    header next to the collapse control, and switches to the icon-only image
    in the top-left corner when the sidebar is collapsed.  ``link`` is
    deliberately not set: without an external link, Streamlit makes the logo
    navigate to the app's default page (Home, registered with ``default=True``
    in ``src.ui.navigation``) via the existing page navigation.  On Home itself
    Streamlit renders the logo as non-clickable, since the user is already there.
    """
    st.logo(str(BRAND_LOGO), icon_image=str(BRAND_ICON), size="large")


def page_header(title: str, description: str | None = None) -> None:
    """Title and one-line plain-language description at the top of a page."""
    st.title(title)
    if description:
        st.markdown(description)


def render_header() -> None:
    """Application title and tagline (kept for compatibility; pages use ``page_header``)."""
    st.title(APP_NAME)
    st.subheader(TAGLINE)
    st.divider()


def render_footer() -> None:
    """Render the bottom caption and data source attribution."""
    st.divider()
    st.caption(f"{APP_NAME} · {TAGLINE} Experimental research software.")
    with st.expander("Data sources & attribution"):
        st.markdown(
            "**Reference spectra** are sourced from the "
            "[USGS Spectral Library Version 7](https://doi.org/10.3133/ds1035) "
            "(Kokaly et al., 2017, USGS Data Series 1035). "
            "Data release: [10.5066/F7RR1WDJ](https://doi.org/10.5066/F7RR1WDJ). "
            "US public domain."
        )
        st.caption(USGS_LICENSE)
