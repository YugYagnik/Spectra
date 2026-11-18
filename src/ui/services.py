"""
Cached access to the USGS reference spectra for the UI.

This is the only module that uses ``st.cache_resource``.  The cached objects
are immutable ``Spectrum`` instances, so sharing them between sessions is safe.
A missing archive is an expected situation and is reported as a message; any
other failure (corrupt archive, parser bug) propagates so it is not hidden.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import streamlit as st

from src.spectral.references import default_archive_path, load_catalogue_references
from src.spectral.spectrum import Spectrum


@dataclass(frozen=True)
class ReferenceLoad:
    """References, or ``None`` with an explanation of what is missing."""

    references: tuple[Spectrum, ...] | None
    archive_path: Path
    message: str | None = None

    @property
    def available(self) -> bool:
        return self.references is not None


@st.cache_resource(show_spinner="Loading USGS reference spectra...")
def _load_references(archive_path: str) -> tuple[Spectrum, ...]:
    return tuple(load_catalogue_references(archive_path=archive_path))


def missing_archive_message(path: Path) -> str:
    return (
        f"The USGS Spectral Library archive was not found at `{path}`. "
        "Comparison with reference spectra is unavailable until it is installed "
        "(see Data/README.md). Checking, plotting and summarising your spectrum "
        "still work."
    )


def get_references() -> ReferenceLoad:
    """Load the catalogue references once per archive path."""
    path = default_archive_path()
    if not path.is_file():
        return ReferenceLoad(None, path, missing_archive_message(path))
    try:
        refs = _load_references(str(path))
    except FileNotFoundError:          # removed between the check and the read
        return ReferenceLoad(None, path, missing_archive_message(path))
    return ReferenceLoad(refs, path)
