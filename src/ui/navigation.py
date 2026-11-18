"""
Page registry and navigation.

``st.Page`` can only be created during a Streamlit script run, so pages are
built on demand (cheap) rather than at import time.  Pages are identified by
their ``url_path``, so a freshly built ``Page`` refers to the same page.
"""

from __future__ import annotations

import streamlit as st

from src.ui.pages import explore, home, learn, photograph, spectrum

#: Navigation sections in display order -> page keys.  "" = no section heading.
SECTIONS: dict[str, tuple[str, ...]] = {
    "": ("home",),
    "Analyse": ("spectrum", "photograph"),
    "Explore": ("explore",),
    "Learn": ("learn",),
}


def build_pages() -> dict[str, "st.Page"]:
    """All pages keyed by a short name.  Must be called inside a script run."""
    return {
        # The default page is always served at the root URL ("").
        "home": st.Page(home.render, title="Home", icon=":material/home:", default=True),
        "spectrum": st.Page(spectrum.render, title="Reflectance Spectrum",
                            icon=":material/show_chart:", url_path="reflectance-spectrum"),
        "photograph": st.Page(photograph.render, title="Planetary Photograph",
                              icon=":material/photo_camera:", url_path="planetary-photograph"),
        "explore": st.Page(explore.render, title="Reference Library",
                           icon=":material/menu_book:", url_path="explore"),
        "learn": st.Page(learn.render, title="Methods and Sources",
                         icon=":material/school:", url_path="learn"),
    }


def page(key: str) -> "st.Page":
    """One page by key, for ``st.page_link``."""
    return build_pages()[key]


def run_navigation() -> None:
    """Register the navigation and render the selected page."""
    pages = build_pages()
    nav = st.navigation(
        {section: [pages[k] for k in keys] for section, keys in SECTIONS.items()}
    )
    nav.run()
