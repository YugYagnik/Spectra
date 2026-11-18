"""
UI smoke tests (Streamlit AppTest; no browser).

AppTest cannot drive st.file_uploader, so the CSV test temporarily replaces
``st.file_uploader`` inside the test script with one that returns a fixed file
and restores it afterwards.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.spectral.references import default_archive_path, load_catalogue_references
from src.ui.layout import TAGLINE

APP = str(Path(__file__).resolve().parents[1] / "app.py")
TIMEOUT = 30


def _text(at: AppTest) -> str:
    parts = []
    for kind in ("title", "header", "subheader", "markdown", "caption",
                 "info", "warning", "success", "error"):
        parts += [str(e.value) for e in getattr(at, kind)]
    return "\n".join(parts)


# -- scripts run by AppTest (module-level so their source can be extracted) ----

def _page_script(name):
    import importlib
    importlib.import_module(f"src.ui.pages.{name}").render()


def _registry_script():
    import streamlit as st
    from src.ui.navigation import SECTIONS, build_pages
    pages = build_pages()
    st.session_state["registry"] = {k: (p.title, p.url_path) for k, p in pages.items()}
    st.session_state["sections"] = {s: list(keys) for s, keys in SECTIONS.items()}


def _spectrum_with_upload(csv_text):
    import io
    import streamlit as st
    original = st.file_uploader
    st.file_uploader = lambda *args, **kwargs: io.BytesIO(csv_text.encode("utf-8"))
    try:
        from src.ui.pages import spectrum
        spectrum.render()
    finally:
        st.file_uploader = original


def _app_with_brand_spy(app_path):
    """Run app.py, recording st.logo / st.navigation calls (the real functions still run)."""
    import runpy
    import streamlit as st
    events = []
    real_logo, real_nav = st.logo, st.navigation

    def logo_spy(*args, **kwargs):
        events.append(("logo", [str(a) for a in args], {k: str(v) for k, v in kwargs.items()}))
        return real_logo(*args, **kwargs)

    def nav_spy(pages, **kwargs):
        flat = [p for group in pages.values() for p in group] if isinstance(pages, dict) else list(pages)
        events.append(("navigation", [(p.title, p.url_path, p._default) for p in flat], {}))
        return real_nav(pages, **kwargs)

    st.logo, st.navigation = logo_spy, nav_spy
    try:
        runpy.run_path(app_path, run_name="__main__")
    finally:
        st.logo, st.navigation = real_logo, real_nav
        st.session_state["events"] = events


def _run_page(name: str) -> AppTest:
    return AppTest.from_function(_page_script, args=(name,), default_timeout=TIMEOUT).run()


# -- app and navigation ---------------------------------------------------------

class TestAppAndNavigation:
    def test_app_starts_on_home(self):
        at = AppTest.from_file(APP, default_timeout=TIMEOUT).run()
        assert not at.exception
        assert at.title[0].value == "Spectra"
        text = _text(at)
        assert TAGLINE in text
        assert "Analyse a reflectance spectrum" in text
        assert "Analyse a planetary photograph" in text
        assert "Cannot establish mineral composition on its own." in text

    def test_footer_attribution_preserved(self):
        at = AppTest.from_file(APP, default_timeout=TIMEOUT).run()
        text = _text(at)
        assert "USGS Spectral Library Version 7" in text
        assert "10.5066/F7RR1WDJ" in text

    def test_home_has_entry_point_links(self):
        at = AppTest.from_file(APP, default_timeout=TIMEOUT).run()
        links = at.get("page_link")
        labels = [l.proto.label for l in links]
        assert "Open reflectance spectrum analysis" in labels
        assert "Open planetary photograph analysis" in labels

    def test_page_registry_and_sections(self):
        at = AppTest.from_function(_registry_script, default_timeout=TIMEOUT).run()
        assert not at.exception
        reg = at.session_state["registry"]
        assert reg == {
            "home": ("Home", ""),
            "spectrum": ("Reflectance Spectrum", "reflectance-spectrum"),
            "photograph": ("Planetary Photograph", "planetary-photograph"),
            "explore": ("Reference Library", "explore"),
            "learn": ("Methods and Sources", "learn"),
        }
        assert at.session_state["sections"] == {
            "": ["home"], "Analyse": ["spectrum", "photograph"],
            "Explore": ["explore"], "Learn": ["learn"],
        }


# -- sidebar brand ------------------------------------------------------------------

class TestSidebarBrand:
    """
    The brand uses st.logo with no external link.  In Streamlit 1.66 the frontend
    then makes the logo navigate to the page registered with default=True
    (data-testid "stLogoLink", aria-label "Navigate to home page"), provided the
    app has more than one page.  These tests check every server-side condition
    for that; the browser click itself cannot be exercised without a browser.
    """

    @pytest.fixture(scope="class")
    def events(self):
        at = AppTest.from_function(_app_with_brand_spy, args=(APP,), default_timeout=TIMEOUT).run()
        assert not at.exception          # real st.logo accepted both SVG files
        return at.session_state["events"]

    def test_brand_rendered_once_before_navigation(self, events):
        kinds = [e[0] for e in events]
        assert kinds.count("logo") == 1
        assert kinds.index("logo") < kinds.index("navigation")   # top of sidebar

    def test_brand_uses_logo_and_collapsed_icon(self, events):
        _, args, kwargs = next(e for e in events if e[0] == "logo")
        from src.ui.layout import BRAND_ICON, BRAND_LOGO
        assert args == [str(BRAND_LOGO)]
        assert kwargs["icon_image"] == str(BRAND_ICON)
        assert kwargs["size"] == "large"

    def test_brand_click_targets_home(self, events):
        _, _, kwargs = next(e for e in events if e[0] == "logo")
        assert "link" not in kwargs                      # no external URL: in-app home navigation
        _, pages, _ = next(e for e in events if e[0] == "navigation")
        assert len(pages) > 1                            # frontend only links when multipage
        defaults = [p for p in pages if p[2]]
        assert defaults == [("Home", "", True)]          # the click target is Home

    def test_navigation_order_preserved(self, events):
        _, pages, _ = next(e for e in events if e[0] == "navigation")
        assert [p[0] for p in pages] == ["Home", "Reflectance Spectrum", "Planetary Photograph",
                                         "Reference Library", "Methods and Sources"]

    def test_brand_assets(self):
        import xml.etree.ElementTree as ET
        from src.ui.layout import BRAND_ICON, BRAND_LOGO
        ns = "{http://www.w3.org/2000/svg}"
        for path in (BRAND_LOGO, BRAND_ICON):
            root = ET.parse(path).getroot()
            assert root.tag == f"{ns}svg" and root.get("viewBox")
            tags = {el.tag for el in root.iter()}
            assert f"{ns}linearGradient" not in tags and f"{ns}radialGradient" not in tags
            fills = {el.get("fill") for el in root.iter()} | {el.get("stroke") for el in root.iter()}
            assert fills - {None, "none"} <= {"#9A4A2F", "#1E2329"}   # theme colours only
        logo_text = [t.text for t in ET.parse(BRAND_LOGO).getroot().iter(f"{ns}text")]
        assert logo_text == ["Spectra"]
        assert not list(ET.parse(BRAND_ICON).getroot().iter(f"{ns}text"))  # icon only when collapsed


# -- individual pages -------------------------------------------------------------

class TestPagesRender:
    @pytest.mark.parametrize("name", ["spectrum", "photograph", "explore", "learn"])
    def test_page_renders_without_error(self, name):
        at = _run_page(name)
        assert not at.exception
        assert len(at.title) == 1

    def test_photograph_is_a_placeholder_without_upload(self):
        at = _run_page("photograph")
        assert len(at.get("file_uploader")) == 0
        text = _text(at)
        assert "not available yet" in text
        assert "A photograph cannot establish mineral composition." in text

    def test_learn_covers_required_topics_and_sources(self):
        at = _run_page("learn")
        headings = [h.value for h in at.header] + [s.value for s in at.subheader]
        for topic in ("Reflectance spectra", "Spectral signatures",
                      "Spectral Angle Mapper (SAM)", "Root mean square error (RMSE)",
                      "Continuum removal",
                      "Why a photograph cannot establish mineral composition", "Sources"):
            assert topic in headings
        text = _text(at)
        assert "https://doi.org/10.5066/F7RR1WDJ" in text
        assert "not a probability" in text

    def test_explore_lists_catalogue(self):
        at = _run_page("explore")
        df = at.dataframe[0].value
        assert len(df) == 8
        assert "KGa-1" in set(df["Sample ID"])

    def test_explore_without_archive(self, monkeypatch):
        monkeypatch.setenv("SPECTRA_SPLIB07_ZIP", r"C:\nonexistent\fake.zip")
        at = _run_page("explore")
        assert not at.exception
        assert any("not installed" in w.value for w in at.warning)

    @pytest.mark.skipif(not default_archive_path().is_file(), reason="USGS archive not present")
    def test_explore_with_archive(self):
        at = _run_page("explore")
        assert any("is installed" in s.value for s in at.success)


# -- existing CSV workflow on the Reflectance Spectrum page ---------------------------

GOOD_CSV = "wavelength_nm,reflectance\n400,0.10\n500,0.20\n600,0.15\n700,0.30\n"


class TestSpectrumPageCsv:
    def test_prompt_before_upload(self):
        at = _run_page("spectrum")
        assert any("Upload a CSV file" in i.value for i in at.info)
        assert len(at.get("file_uploader")) == 1

    def test_valid_csv_shows_preview_metrics_and_plot(self):
        at = AppTest.from_function(_spectrum_with_upload, args=(GOOD_CSV,),
                                   default_timeout=TIMEOUT).run()
        assert not at.exception
        assert any("Dataset uploaded successfully" in s.value for s in at.success)
        assert len(at.dataframe) == 2                       # preview + summary statistics
        assert len(at.dataframe[0].value) == 4
        labels = [m.label for m in at.metric]
        assert labels == ["Wavelength range (nm)", "Reflectance range",
                          "Peak reflectance", "Lowest reflectance"]
        values = [m.value for m in at.metric]
        assert values[0] == "400.0 – 700.0"
        assert values[2] == "0.3000"
        assert len(at.get("plotly_chart")) == 1
        assert [e.label for e in at.expander][-1] == "Summary statistics"

    def test_invalid_csv_shows_error_and_stops(self):
        at = AppTest.from_function(_spectrum_with_upload, args=("a,b\n1,2\n",),
                                   default_timeout=TIMEOUT).run()
        assert not at.exception
        assert any("Missing required column" in e.value for e in at.error)
        assert len(at.metric) == 0 and len(at.get("plotly_chart")) == 0

    def test_validation_warning_is_shown(self):
        csv = "wavelength_nm,reflectance\n600,0.3\n400,0.1\n500,0.2\n"
        at = AppTest.from_function(_spectrum_with_upload, args=(csv,),
                                   default_timeout=TIMEOUT).run()
        assert any("ascending" in w.value for w in at.warning)
        assert len(at.metric) == 4

    def test_file_uploader_is_restored(self):
        import streamlit as st
        AppTest.from_function(_spectrum_with_upload, args=(GOOD_CSV,),
                              default_timeout=TIMEOUT).run()
        assert st.file_uploader.__name__ == "file_uploader"


# -- Phase 2C: units, resampling consent and matching on the spectrum page ------------

HAS_ARCHIVE = default_archive_path().is_file()
needs_archive = pytest.mark.skipif(not HAS_ARCHIVE, reason="USGS archive not present")

WL_UNITS = "Wavelength unit in the file"
RF_SCALE = "Reflectance scale in the file"
CONSENT = "I approve resampling"
COMPARE = "Compare with references"


def _csv(wl, refl) -> str:
    return pd.DataFrame({"wavelength_nm": wl, "reflectance": refl}).to_csv(index=False)


SMOOTH_NM = np.linspace(400, 2500, 60)
SMOOTH_FRAC = 0.3 + 0.1 * np.sin(SMOOTH_NM / 250)


def _spectrum_with_session_upload(default_csv):
    """Like _spectrum_with_upload, but st.session_state['csv'] replaces the file."""
    import io
    import streamlit as st
    csv_text = st.session_state.get("csv", default_csv)
    original = st.file_uploader
    st.file_uploader = lambda *args, **kwargs: io.BytesIO(csv_text.encode("utf-8"))
    try:
        from src.ui.pages import spectrum
        spectrum.render()
    finally:
        st.file_uploader = original


def _page_with(csv_text) -> AppTest:
    return AppTest.from_function(_spectrum_with_session_upload, args=(csv_text,),
                                 default_timeout=TIMEOUT).run()


def _radio(at, label):
    return next(r for r in at.radio if r.label == label)


def _checkbox(at, prefix):
    return next(c for c in at.checkbox if c.label.startswith(prefix))


def _buttons(at, label):
    return [b for b in at.button if b.label == label]


def _results_table(at):
    tables = [d.value for d in at.dataframe if "Rank" in d.value.columns]
    return tables[0] if tables else None


class TestSpectrumUnits:
    def test_micrometres_require_explicit_choice(self):
        at = _page_with(_csv(SMOOTH_NM / 1000, SMOOTH_FRAC))
        assert not at.exception
        assert _radio(at, WL_UNITS).value is None              # not guessed
        assert any("Choose the units" in i.value for i in at.info)
        assert len(at.metric) == 0                              # nothing shown in wrong units
        at = _radio(at, WL_UNITS).set_value("um").run()
        assert not at.exception
        assert at.metric[0].value == "400.0 – 2500.0"           # converted to nm
        assert any("multiplied by 1000" in c.value for c in at.caption)

    def test_nanometre_fraction_detected_and_stated(self):
        at = _page_with(_csv(SMOOTH_NM, SMOOTH_FRAC))
        assert _radio(at, WL_UNITS).value == "nm"
        assert _radio(at, RF_SCALE).value == "fraction"
        assert any("No unit conversion was needed" in c.value for c in at.caption)

    def test_percent_detected_and_converted(self):
        at = _page_with(_csv(SMOOTH_NM, SMOOTH_FRAC * 100))
        assert _radio(at, RF_SCALE).value == "percent"
        lo, hi = SMOOTH_FRAC.min(), SMOOTH_FRAC.max()
        assert at.metric[1].value == f"{lo:.4f} – {hi:.4f}"    # shown as a fraction
        assert any("divided by 100" in c.value for c in at.caption)

    def test_ambiguous_reflectance_requires_choice(self):
        at = _page_with(_csv(SMOOTH_NM, np.linspace(0.2, 2.5, SMOOTH_NM.size)))
        assert _radio(at, RF_SCALE).value is None
        assert len(at.metric) == 0
        at = _radio(at, RF_SCALE).set_value("percent").run()
        assert len(at.metric) == 4

    def test_duplicate_wavelengths_block_analysis(self):
        at = _page_with("wavelength_nm,reflectance\n400,0.1\n500,0.2\n500,0.3\n600,0.2\n")
        assert not at.exception
        assert any("more than once" in w.value for w in at.warning)   # loader warning
        assert any("will not choose, average or drop" in e.value for e in at.error)
        assert len(at.get("plotly_chart")) == 0 and len(_buttons(at, COMPARE)) == 0

    def test_implausible_choice_is_rejected(self):
        at = _page_with(_csv(SMOOTH_NM, SMOOTH_FRAC))
        at = _radio(at, WL_UNITS).set_value("um").run()
        assert any("Check the selected wavelength unit" in e.value for e in at.error)
        assert len(at.metric) == 0


class TestSpectrumMatchingWithoutArchive:
    def test_missing_archive_keeps_page_usable(self, monkeypatch):
        monkeypatch.setenv("SPECTRA_SPLIB07_ZIP", r"C:\nonexistent\fake.zip")
        at = _page_with(_csv(SMOOTH_NM, SMOOTH_FRAC))
        assert not at.exception
        assert any("archive was not found" in w.value and "unavailable" in w.value
                   for w in at.warning)
        assert len(at.metric) == 4 and len(at.get("plotly_chart")) == 1
        assert len(_buttons(at, COMPARE)) == 0


@pytest.fixture(scope="module")
def references():
    return load_catalogue_references()


def _kaolinite_csv(refs, scale=0.8) -> str:
    ref = next(r for r in refs if r.metadata["catalogue_key"] == "kaolinite_kga1")
    wl = np.arange(400.0, 2500.0 + 1e-9, 5.0)
    return _csv(wl, scale * np.interp(wl, ref.wavelength_nm[ref.valid], ref.reflectance[ref.valid]))


def _consent_and_compare(at) -> AppTest:
    at = _checkbox(at, CONSENT).check().run()
    return _buttons(at, COMPARE)[0].click().run()


@needs_archive
class TestSpectrumMatching:
    def test_grid_mismatch_requires_consent_before_matching(self, references):
        at = _page_with(_kaolinite_csv(references))
        assert not at.exception
        assert any("wavelengths differ" in m.value for m in at.markdown)
        assert any("No extrapolation" in m.value for m in at.markdown)
        assert _checkbox(at, CONSENT).value is False             # unchecked by default
        assert any("has not been run" in i.value for i in at.info)
        assert len(_buttons(at, COMPARE)) == 0                   # cannot run yet
        assert "spectrum_match_runs" not in at.session_state
        assert _results_table(at) is None

    def test_consent_and_compare_shows_ranked_candidates(self, references):
        at = _consent_and_compare(_page_with(_kaolinite_csv(references)))
        assert not at.exception
        assert at.session_state["spectrum_match_runs"] == 1
        table = _results_table(at)
        kaolinite = next(r for r in references if r.metadata["catalogue_key"] == "kaolinite_kga1")
        assert table["Mineral"][0] == kaolinite.metadata["mineral_name"]
        assert list(table["Rank"]) == list(range(1, len(table) + 1))
        assert set(table["Score units"]) == {"radians"}
        assert (table["Channels compared"] > 30).all()
        text = _text(at)
        assert "Lower scores mean a closer numerical match" in text
        assert "not probabilities" in text
        assert "not a confirmed mineral identification" in text
        assert "laboratory reference spectra were compared" in text
        assert "0 means the same shape" in text                 # method explanation
        assert any("interpolated" in w.value for w in at.warning)
        assert "probab" not in " ".join(table.columns).lower()
        assert len(at.get("plotly_chart")) == 2                  # overview + comparison

    def test_reruns_do_not_repeat_matching(self, references):
        at = _consent_and_compare(_page_with(_kaolinite_csv(references)))
        at = at.run().run()
        assert at.session_state["spectrum_match_runs"] == 1
        assert _results_table(at) is not None

    def test_changed_settings_replace_results_on_submit(self, references):
        at = _consent_and_compare(_page_with(_kaolinite_csv(references)))
        # Inside st.form a change is not applied until submitted; the shown
        # results stay labelled with the settings that produced them.
        at = _radio(at, "Comparison method").set_value("rmse").run()
        assert at.session_state["spectrum_match_runs"] == 1
        assert set(_results_table(at)["Score units"]) == {"radians"}
        assert any("Method: Spectral Angle Mapper" in c.value for c in at.caption)
        # A browser sends the edited form values together with the submit click.
        _radio(at, "Comparison method").set_value("rmse")
        at = _buttons(at, COMPARE)[0].click().run()
        assert at.session_state["spectrum_match_runs"] == 2
        assert set(_results_table(at)["Score units"]) == {"reflectance (after preprocessing)"}
        assert any("Method: Root mean square error" in c.value for c in at.caption)

    def test_changed_units_invalidate_results(self, references):
        at = _consent_and_compare(_page_with(_kaolinite_csv(references)))
        at = _radio(at, RF_SCALE).set_value("percent").run()
        assert not at.exception
        assert _results_table(at) is None
        assert _checkbox(at, CONSENT).value is False             # consent is per unit choice
        at = _checkbox(at, CONSENT).check().run()
        assert _results_table(at) is None
        assert any("have changed since the last comparison" in i.value for i in at.info)
        assert at.session_state["spectrum_match_runs"] == 1

    def test_new_file_invalidates_results_and_consent(self, references):
        at = _consent_and_compare(_page_with(_kaolinite_csv(references)))
        at.session_state["csv"] = _kaolinite_csv(references, scale=0.7)
        at = at.run()
        assert _results_table(at) is None
        assert _checkbox(at, CONSENT).value is False             # consent is per file
        at = _checkbox(at, CONSENT).check().run()
        assert _results_table(at) is None
        assert any("have changed since the last comparison" in i.value for i in at.info)
        assert at.session_state["spectrum_match_runs"] == 1

    def test_revoking_consent_hides_results(self, references):
        at = _consent_and_compare(_page_with(_kaolinite_csv(references)))
        at = _checkbox(at, CONSENT).uncheck().run()
        assert _results_table(at) is None
        assert len(_buttons(at, COMPARE)) == 0

    def test_upload_on_reference_grid_needs_no_resampling(self, references):
        grid = references[0].wavelength_nm
        at = _page_with(_csv(grid, 0.3 + 0.1 * np.sin(grid / 300)))
        assert not any(c.label.startswith(CONSENT) for c in at.checkbox)
        assert any("no resampling is needed" in c.value for c in at.caption)
        at = _buttons(at, COMPARE)[0].click().run()
        assert not at.exception
        assert _results_table(at) is not None
        assert not any("interpolated" in w.value for w in at.warning)

    def test_too_few_points_blocks_resampling(self, references):
        at = AppTest.from_function(_spectrum_with_upload, args=(GOOD_CSV,),
                                   default_timeout=TIMEOUT).run()
        assert any("interpolated rather than measured" in e.value for e in at.error)
        assert not any(c.label.startswith(CONSENT) for c in at.checkbox)
