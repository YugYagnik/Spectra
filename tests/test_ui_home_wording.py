"""The legacy Streamlit home page describes spectral comparison as available (it is)."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def test_home_describes_comparison_as_available():
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    text = "\n".join(str(e.value) for kind in ("markdown", "caption") for e in getattr(at, kind))
    assert "Comparison with USGS laboratory reference spectra is in development" not in text
    assert "ranks its numerical similarity to USGS laboratory reference spectra" in text
    assert "results are candidates, not identifications" in text
    assert "Identify minerals definitively" in text          # limits still stated
