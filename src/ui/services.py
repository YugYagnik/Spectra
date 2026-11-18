"""
Streamlit adapter for the shared reference library.

All loading logic lives in ``src.services.reference_library`` (framework
independent).  This module only adds Streamlit's resource cache, so the
"Loading USGS reference spectra..." spinner appears on the first load exactly
as before.  It remains the only module that uses ``st.cache_resource``.
"""

from __future__ import annotations

import streamlit as st

from src.services.reference_library import (  # re-exported for existing callers
    ReferenceLoad,
    get_reference_library,
    load_references,
    missing_archive_message,
)
from src.spectral.spectrum import Spectrum

__all__ = ["ReferenceLoad", "get_references", "missing_archive_message"]


@st.cache_resource(show_spinner="Loading USGS reference spectra...")
def _load_references(archive_path: str) -> tuple[Spectrum, ...]:
    return load_references(archive_path)


def get_references() -> ReferenceLoad:
    """Load the catalogue references once per archive path."""
    return get_reference_library(loader=_load_references)
