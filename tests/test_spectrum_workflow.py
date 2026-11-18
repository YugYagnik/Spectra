"""
Tests for src.services.spectrum_workflow.

Most tests use a small synthetic reference library, so they run without the
USGS archive.  ``TestParityWithOriginalWorkflow`` compares the extracted
workflow (and the refactored Streamlit page) against
``tests/fixtures/stage1_parity_golden.json``: the output of the ORIGINAL page
orchestration at baseline commit 98d55ac, captured before Stage 1 by driving
that page with Streamlit AppTest.  The comparison is exact.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.services import spectrum_workflow as wf
from src.services.reference_library import ReferenceLoad, clear_reference_cache, get_reference_library
from src.spectral.matching import MatchConfig, comparison_data
from src.spectral.references import default_archive_path
from src.spectral.spectrum import Spectrum

HAS_ARCHIVE = default_archive_path().is_file()
needs_archive = pytest.mark.skipif(not HAS_ARCHIVE, reason="USGS archive not present")
GOLDEN = Path(__file__).parent / "fixtures" / "stage1_parity_golden.json"

GRID = np.linspace(400.0, 2500.0, 200)


def _csv(wl, refl) -> bytes:
    return pd.DataFrame({"wavelength_nm": wl, "reflectance": refl}).to_csv(index=False).encode()


def _ref(name, key, depth, centre, wl=GRID):
    refl = 0.6 - depth * np.exp(-((wl - centre) / 80.0) ** 2)
    return Spectrum.from_arrays(wl, refl, name=name, metadata={
        "mineral_name": name, "catalogue_key": key, "sample_id": f"S-{key}",
        "limitations": ("Synthetic test reference.",),
    })


@pytest.fixture(scope="module")
def library():
    refs = (_ref("Alpha", "alpha", 0.25, 1400), _ref("Beta", "beta", 0.10, 2200),
            _ref("Gamma", "gamma", 0.30, 900))
    return ReferenceLoad(refs, Path("synthetic.zip"))


@pytest.fixture(scope="module")
def missing_library():
    return ReferenceLoad(None, Path("missing.zip"), "archive missing for test")


ON_GRID = _csv(GRID, 0.6 - 0.25 * np.exp(-((GRID - 1400) / 80.0) ** 2))
OFF_WL = np.arange(410.0, 2490.0 + 1e-9, 5.0)
OFF_GRID = _csv(OFF_WL, 0.5 - 0.2 * np.exp(-((OFF_WL - 1400) / 80.0) ** 2))
SAM = MatchConfig()


def _code(excinfo) -> str:
    return excinfo.value.code


# -- loading and inspection ---------------------------------------------------------

class TestLoadAndInspect:
    def test_sha256_and_loader_result(self):
        up = wf.load_upload(ON_GRID, "a.csv")
        assert up.sha256 == hashlib.sha256(ON_GRID).hexdigest()
        assert up.ok and len(up.data) == 200 and up.file_name == "a.csv"
        assert up.size_bytes == len(ON_GRID)

    def test_content_must_be_bytes(self):
        with pytest.raises(TypeError):
            wf.load_upload("wavelength_nm,reflectance\n")

    def test_valid_csv(self, library):
        ins = wf.inspect_upload(ON_GRID, "a.csv", library=library)
        assert (ins.wavelength_unit, ins.reflectance_scale) == ("nm", "fraction")
        assert not ins.units_required
        assert ins.prepared.ok and ins.prepared.conversions == ()
        assert ins.prepared.spectrum.name == "a.csv"
        assert ins.alignment is not None and not ins.alignment.needs_resampling
        assert ins.library is library

    @pytest.mark.parametrize("content, fragment", [
        (b"a,b\n1,2\n", "Missing required column"),
        (b"wavelength_nm,reflectance\n", "no data rows"),
        (b"", "Could not parse CSV"),
        (b"wavelength_nm,reflectance\n400,abc\n", "non-numeric"),
    ])
    def test_invalid_csv_is_a_result(self, library, content, fragment):
        ins = wf.inspect_upload(content, library=library)
        assert not ins.upload.ok
        assert any(fragment in e for e in ins.upload.load.validation.errors)
        assert ins.prepared is None and ins.alignment is None

    def test_loader_warnings_kept(self, library):
        ins = wf.inspect_upload(b"wavelength_nm,reflectance\n600,0.3\n400,0.1\n500,0.2\n",
                                library=library)
        assert any("ascending" in w for w in ins.upload.load.validation.warnings)

    def test_micrometres_require_choice(self, library):
        content = _csv(GRID / 1000, np.full(GRID.size, 0.4))
        ins = wf.inspect_upload(content, library=library)
        assert ins.units_required and ins.wavelength_unit is None and ins.prepared is None
        chosen = wf.inspect_upload(content, wavelength_unit="um", library=library)
        assert chosen.prepared.ok
        assert any("micrometres" in c for c in chosen.prepared.conversions)
        np.testing.assert_allclose(chosen.prepared.spectrum.wavelength_nm, GRID, rtol=1e-12)

    def test_percent_detected_and_converted(self, library):
        ins = wf.inspect_upload(_csv(GRID, np.full(GRID.size, 40.0)), library=library)
        assert ins.reflectance_scale == "percent"
        assert np.allclose(ins.prepared.spectrum.reflectance, 0.4)

    def test_unknown_unit_rejected(self, library):
        with pytest.raises(wf.WorkflowError) as e:
            wf.inspect_upload(ON_GRID, wavelength_unit="angstrom", library=library)
        assert _code(e) == wf.INVALID_INPUT

    def test_preparation_errors_are_results(self, library):
        dup = b"wavelength_nm,reflectance\n400,0.1\n500,0.2\n500,0.3\n600,0.2\n"
        ins = wf.inspect_upload(dup, library=library)
        assert not ins.prepared.ok and "more than once" in ins.prepared.errors[0]
        assert ins.alignment is None

    def test_missing_library_is_a_result(self, missing_library):
        ins = wf.inspect_upload(ON_GRID, library=missing_library)
        assert ins.prepared.ok and not ins.library.available and ins.alignment is None


# -- run_match error codes ------------------------------------------------------------

class TestRunMatchErrors:
    def test_invalid_csv(self, library):
        with pytest.raises(wf.WorkflowError) as e:
            wf.run_match(b"a,b\n1,2\n", None, "nm", "fraction", True, SAM, library)
        assert _code(e) == wf.INVALID_INPUT and "Missing required column" in e.value.details[0]

    @pytest.mark.parametrize("wl, rf", [(None, "fraction"), ("nm", None), (None, None)])
    def test_units_required(self, library, wl, rf):
        with pytest.raises(wf.WorkflowError) as e:
            wf.run_match(ON_GRID, None, wl, rf, True, SAM, library)
        assert _code(e) == wf.UNITS_REQUIRED

    def test_unknown_unit(self, library):
        with pytest.raises(wf.WorkflowError) as e:
            wf.run_match(ON_GRID, None, "nm", "ratio", True, SAM, library)
        assert _code(e) == wf.INVALID_INPUT

    def test_failed_preparation(self, library):
        with pytest.raises(wf.WorkflowError) as e:
            wf.run_match(ON_GRID, None, "um", "fraction", True, SAM, library)
        assert _code(e) == wf.INVALID_INPUT and "wavelength unit" in e.value.message

    def test_library_unavailable(self, missing_library):
        with pytest.raises(wf.WorkflowError) as e:
            wf.run_match(ON_GRID, None, "nm", "fraction", True, SAM, missing_library)
        assert _code(e) == wf.REFERENCE_LIBRARY_UNAVAILABLE
        assert e.value.message == "archive missing for test"

    def test_library_unavailable_default_path(self, monkeypatch, tmp_path):
        monkeypatch.setenv("SPECTRA_SPLIB07_ZIP", str(tmp_path / "none.zip"))
        with pytest.raises(wf.WorkflowError) as e:
            wf.run_match(ON_GRID, None, "nm", "fraction", True, SAM)
        assert _code(e) == wf.REFERENCE_LIBRARY_UNAVAILABLE and "none.zip" in e.value.message

    @pytest.mark.parametrize("config, fragment", [
        ({"method": "cosine"}, "unknown method"),
        ({"colour": "red"}, "unknown setting"),
        ({"wavelength_range_nm": [1000, 1050]}, "less than min_span_nm"),
        ({"normalisation": "median"}, "normalisation"),
        ("sam", "mapping"),
    ])
    def test_invalid_configuration(self, library, config, fragment):
        with pytest.raises(wf.WorkflowError) as e:
            wf.run_match(ON_GRID, None, "nm", "fraction", True, config, library)
        assert _code(e) == wf.INVALID_MATCH_CONFIGURATION and fragment in e.value.message

    def test_consent_required(self, library):
        with pytest.raises(wf.WorkflowError) as e:
            wf.run_match(OFF_GRID, None, "nm", "fraction", False, SAM, library)
        assert _code(e) == wf.RESAMPLING_CONSENT_REQUIRED
        assert "has not been approved" in e.value.message

    def test_consent_must_be_true_not_truthy(self, library):
        with pytest.raises(wf.WorkflowError) as e:
            wf.run_match(OFF_GRID, None, "nm", "fraction", "yes", SAM, library)
        assert _code(e) == wf.RESAMPLING_CONSENT_REQUIRED

    @pytest.mark.parametrize("consent", [True, False])
    def test_blocked_before_consent(self, library, consent):
        four = b"wavelength_nm,reflectance\n400,0.10\n500,0.20\n600,0.15\n700,0.30\n"
        with pytest.raises(wf.WorkflowError) as e:
            wf.run_match(four, None, "nm", "fraction", consent, SAM, library)
        assert _code(e) == wf.RESAMPLING_BLOCKED
        assert "interpolated rather than measured" in e.value.message

    def test_error_fields(self):
        err = wf.WorkflowError("x_code", "msg", details=("a",))
        assert (err.code, err.message, err.details, str(err)) == ("x_code", "msg", ("a",), "msg")


# -- successful matching ----------------------------------------------------------------

class TestRunMatch:
    def test_compatible_grid_needs_no_consent(self, library):
        out = wf.run_match(ON_GRID, "on.csv", "nm", "fraction", False, SAM, library)
        assert not out.resampled and out.unknown is out.prepared.spectrum
        assert out.report.best.catalogue_key == "alpha"
        assert out.n_references == 3
        assert all(c.resolution_status == "fwhm_unknown" for c in out.report.candidates)

    def test_incompatible_grid_resampled_with_consent(self, library):
        out = wf.run_match(OFF_GRID, "off.csv", "nm", "fraction", True, SAM, library)
        assert out.resampled and out.unknown.is_resampled
        np.testing.assert_array_equal(out.unknown.wavelength_nm, GRID)
        assert out.unknown.metadata["resampled_from"]["target_grid"] == "USGS Beckman grid (200 channels)"
        assert all(c.resolution_status == "resampled_without_convolution"
                   for c in out.report.candidates)
        assert all(any("interpolated" in w for w in c.warnings) for c in out.report.candidates)
        assert out.report.best.catalogue_key == "alpha"

    def test_mapping_config_equals_matchconfig(self, library):
        a = wf.run_match(ON_GRID, None, "nm", "fraction", False,
                         {"method": "rmse", "wavelength_range_nm": [500, 2400],
                          "continuum_removal": True, "normalisation": "max"}, library)
        b = wf.run_match(ON_GRID, None, "nm", "fraction", False,
                         MatchConfig(method="rmse", wavelength_range_nm=(500.0, 2400.0),
                                     continuum_removal=True, normalisation="max"), library)
        assert a.key == b.key and a.report.to_dict() == b.report.to_dict()

    def test_off_grid_excluded_reference_reported(self, library):
        refs = library.references + (_ref("Delta", "delta", 0.2, 1400, wl=GRID + 0.5),)
        out = wf.run_match(ON_GRID, None, "nm", "fraction", False, SAM,
                           ReferenceLoad(refs, Path("x.zip")))
        assert [e.catalogue_key for e in out.report.excluded] == ["delta"]
        assert out.report.excluded[0].error_type == "GridMismatchError"

    def test_comparison_for(self, library):
        out = wf.run_match(OFF_GRID, None, "nm", "fraction", True, SAM, library)
        cd = wf.comparison_for(out, 1)
        assert cd.reference_name == out.report.best.reference_name
        assert cd.score == out.report.best.score
        for bad in (0, 4, True, "1"):
            with pytest.raises(wf.WorkflowError) as e:
                wf.comparison_for(out, bad)
            assert _code(e) == wf.INVALID_INPUT

    def test_inputs_not_modified(self, library):
        content = bytes(OFF_GRID)
        out = wf.run_match(content, None, "nm", "fraction", True, SAM, library)
        assert content == OFF_GRID
        pd.testing.assert_frame_equal(out.prepared.original, wf.load_upload(OFF_GRID).data)


# -- result keys -------------------------------------------------------------------------

class TestResultKey:
    BASE = dict(sha256="a" * 64, wavelength_unit="nm", reflectance_scale="fraction",
                resample=True, config=MatchConfig())

    def test_stable(self):
        assert wf.result_key(**self.BASE) == wf.result_key(**self.BASE)
        assert len(wf.result_key(**self.BASE)) == 64

    @pytest.mark.parametrize("change", [
        {"sha256": "b" * 64}, {"wavelength_unit": "um"}, {"reflectance_scale": "percent"},
        {"resample": False}, {"config": MatchConfig(method="rmse")},
        {"config": MatchConfig(wavelength_range_nm=(400, 2400))},
        {"config": MatchConfig(continuum_removal=True)},
        {"config": MatchConfig(normalisation="mean")},
        {"config": MatchConfig(min_channels=31)},
    ])
    def test_changes_with_every_relevant_setting(self, change):
        assert wf.result_key(**{**self.BASE, **change}) != wf.result_key(**self.BASE)

    def test_outcome_key_matches(self, library):
        out = wf.run_match(OFF_GRID, None, "nm", "fraction", True, SAM, library)
        assert out.key == wf.result_key(hashlib.sha256(OFF_GRID).hexdigest(), "nm", "fraction",
                                        True, SAM)

    def test_consent_does_not_change_key_when_not_resampling(self, library):
        a = wf.run_match(ON_GRID, None, "nm", "fraction", False, SAM, library)
        b = wf.run_match(ON_GRID, None, "nm", "fraction", True, SAM, library)
        assert a.key == b.key


class TestUseDetectedUnits:
    def test_detected_units_used_when_requested(self, library):
        out = wf.run_match(ON_GRID, None, None, None, False, SAM, library, use_detected_units=True)
        assert (out.prepared.wavelength_unit, out.prepared.reflectance_scale) == ("nm", "fraction")
        explicit = wf.run_match(ON_GRID, None, "nm", "fraction", False, SAM, library)
        assert out.key == explicit.key and out.report.to_dict() == explicit.report.to_dict()

    def test_off_by_default(self, library):
        with pytest.raises(wf.WorkflowError) as e:
            wf.run_match(ON_GRID, None, None, None, False, SAM, library)
        assert _code(e) == wf.UNITS_REQUIRED

    def test_ambiguous_units_still_required(self, library):
        content = _csv(GRID / 1000, np.full(GRID.size, 0.4))      # looks like µm: never assumed
        with pytest.raises(wf.WorkflowError) as e:
            wf.run_match(content, None, None, None, False, SAM, library, use_detected_units=True)
        assert _code(e) == wf.UNITS_REQUIRED

    def test_given_unit_wins_over_detection(self, library):
        out = wf.run_match(_csv(GRID, np.full(GRID.size, 40.0)), None, None, None, False, SAM,
                           library, use_detected_units=True)
        assert out.prepared.reflectance_scale == "percent"
        with pytest.raises(wf.WorkflowError) as e:                # explicit wrong choice is checked
            wf.run_match(_csv(GRID, np.full(GRID.size, 40.0)), None, None, "fraction", False, SAM,
                         library, use_detected_units=True)
        assert _code(e) == wf.INVALID_INPUT

    def test_unknown_unit_rejected_before_detection(self, library):
        with pytest.raises(wf.WorkflowError) as e:
            wf.run_match(ON_GRID, None, "furlong", None, False, SAM, library, use_detected_units=True)
        assert _code(e) == wf.INVALID_INPUT

    def test_outcome_carries_upload_and_alignment(self, library):
        out = wf.run_match(OFF_GRID, "f.csv", "nm", "fraction", True, SAM, library)
        assert out.upload is not None and out.upload.file_name == "f.csv"
        assert out.alignment is not None and out.alignment.needs_resampling


# -- step functions used by the Streamlit page --------------------------------------

class TestSteps:
    def test_prepare_spectrum_requires_units(self):
        up = wf.load_upload(ON_GRID)
        with pytest.raises(wf.WorkflowError) as e:
            wf.prepare_spectrum(up, None, "fraction")
        assert _code(e) == wf.UNITS_REQUIRED

    def test_default_spectrum_name(self):
        prepared = wf.prepare_spectrum(wf.load_upload(ON_GRID), "nm", "fraction")
        assert prepared.spectrum.name == wf.DEFAULT_SPECTRUM_NAME == "uploaded spectrum"
        assert prepared.spectrum.metadata["content_sha256"] == hashlib.sha256(ON_GRID).hexdigest()

    def test_alignment_uses_first_reference_and_30_point_rule(self, library):
        prepared = wf.prepare_spectrum(wf.load_upload(OFF_GRID), "nm", "fraction")
        al = wf.plan_alignment(prepared.spectrum, library.references)
        assert al.target is library.references[0]
        assert al.plan.needs_resampling and al.plan.blocking_reason is None
        few = wf.prepare_spectrum(wf.load_upload(_csv(np.linspace(400, 2500, 29),
                                                      np.full(29, 0.3))), "nm", "fraction")
        assert wf.plan_alignment(few.spectrum, library.references).plan.blocking_reason
        enough = wf.prepare_spectrum(wf.load_upload(_csv(np.linspace(400, 2500, 30),
                                                         np.full(30, 0.3))), "nm", "fraction")
        assert wf.plan_alignment(enough.spectrum, library.references).plan.blocking_reason is None

    def test_empty_reference_list(self):
        prepared = wf.prepare_spectrum(wf.load_upload(ON_GRID), "nm", "fraction")
        with pytest.raises(wf.WorkflowError) as e:
            wf.plan_alignment(prepared.spectrum, ())
        assert _code(e) == wf.REFERENCE_LIBRARY_UNAVAILABLE

    def test_execute_match_enforces_consent_itself(self, library):
        prepared = wf.prepare_spectrum(wf.load_upload(OFF_GRID), "nm", "fraction")
        al = wf.plan_alignment(prepared.spectrum, library.references)
        with pytest.raises(wf.WorkflowError) as e:
            wf.execute_match(prepared, al, SAM, library.references, resampling_consent=False)
        assert _code(e) == wf.RESAMPLING_CONSENT_REQUIRED

    def test_execute_match_rejects_unchecked_config(self, library):
        prepared = wf.prepare_spectrum(wf.load_upload(ON_GRID), "nm", "fraction")
        al = wf.plan_alignment(prepared.spectrum, library.references)
        with pytest.raises(TypeError):
            wf.execute_match(prepared, al, {"method": "sam"}, library.references,
                             resampling_consent=False)


# -- unexpected exceptions are not disguised ---------------------------------------------

class TestUnexpectedErrorsPropagate:
    def test_matching_bug_propagates(self, library, monkeypatch):
        def broken(*args, **kwargs):
            raise RuntimeError("engine bug")

        monkeypatch.setattr(wf, "match", broken)
        with pytest.raises(RuntimeError, match="engine bug"):
            wf.run_match(ON_GRID, None, "nm", "fraction", False, SAM, library)

    def test_loader_bug_propagates(self, monkeypatch):
        def broken(source):
            raise ZeroDivisionError("loader bug")

        monkeypatch.setattr(wf, "load_spectral_csv", broken)
        with pytest.raises(ZeroDivisionError):
            wf.inspect_upload(ON_GRID)

    def test_reference_loader_bug_propagates(self, monkeypatch, tmp_path):
        archive = tmp_path / "a.zip"
        archive.write_bytes(b"x")
        monkeypatch.setenv("SPECTRA_SPLIB07_ZIP", str(archive))
        clear_reference_cache()
        from src.services import reference_library as rl

        def broken(keys=None, *, archive_path=None):
            raise ValueError("parser bug")

        monkeypatch.setattr(rl, "load_catalogue_references", broken)
        try:
            with pytest.raises(ValueError, match="parser bug"):
                wf.run_match(ON_GRID, None, "nm", "fraction", False, SAM)
        finally:
            clear_reference_cache()


# -- parity with the original (pre-Stage 1) workflow -------------------------------------

def _arrays_hash(*arrays) -> str:
    """Same hashing as the capture script that produced the golden file."""
    h = hashlib.sha256()
    for a in arrays:
        a = np.ascontiguousarray(np.asarray(a))
        h.update(str(a.dtype).encode() + str(a.shape).encode() + a.tobytes())
    return h.hexdigest()


def _golden_cases():
    if not GOLDEN.is_file():
        return {}
    return json.loads(GOLDEN.read_text(encoding="utf-8"))["cases"]


def _assert_outcome_matches(outcome_report, key, resampled, n_refs, unknown, config, case):
    assert key == case["result_key"]
    assert resampled == case["resampled"]
    assert n_refs == case["n_references"]
    assert _arrays_hash(unknown.wavelength_nm, unknown.reflectance, unknown.valid) == case["unknown_sha256"]
    assert list(unknown.operations) == case["unknown_operations"]
    actual = json.loads(json.dumps(outcome_report.to_dict(), allow_nan=False))
    assert actual == case["report"]                 # exact: every score, warning and field
    for c in outcome_report.candidates:
        cd = comparison_data(unknown, c.reference, config)
        expected = case["comparisons"][str(c.rank)]
        assert cd.reference_name == expected["reference_name"]
        assert cd.score == expected["score"]
        assert _arrays_hash(cd.wavelength_nm, cd.unknown_processed, cd.reference_processed,
                            cd.residual, cd.unknown_input, cd.reference_input) == expected["arrays_sha256"]


@needs_archive
class TestParityWithOriginalWorkflow:
    def test_golden_file_present_and_from_baseline(self):
        golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
        assert golden["captured_at_commit"].startswith("98d55ac")
        assert golden["tracked_files_modified_at_capture"] is False
        assert set(golden["cases"]) == {
            "kaolinite_sam_default", "kaolinite_rmse_range_continuum_max",
            "kaolinite_um_percent_sam_continuum", "on_reference_grid_sam_default"}

    @pytest.mark.parametrize("name", sorted(_golden_cases()))
    def test_workflow_reproduces_original_exactly(self, name):
        case = _golden_cases()[name]
        out = wf.run_match(case["csv"].encode("utf-8"), case["file_name"], case["wavelength_unit"],
                           case["reflectance_scale"], case["resampling_consent"], case["config"],
                           get_reference_library())
        _assert_outcome_matches(out.report, out.key, out.resampled, out.n_references,
                                out.unknown, out.config, case)

    def test_kaolinite_fixture_is_the_ui_test_fixture(self):
        """The golden input is the same Kaolinite upload used by tests/test_ui_pages.py."""
        refs = get_reference_library().references
        kao = next(r for r in refs if r.metadata["catalogue_key"] == "kaolinite_kga1")
        wl = np.arange(400.0, 2500.0 + 1e-9, 5.0)
        refl = 0.8 * np.interp(wl, kao.wavelength_nm[kao.valid], kao.reflectance[kao.valid])
        expected = pd.DataFrame({"wavelength_nm": wl, "reflectance": refl}).to_csv(index=False)
        assert _golden_cases()["kaolinite_sam_default"]["csv"] == expected

    def test_refactored_streamlit_page_reproduces_original(self):
        case = _golden_cases()["kaolinite_sam_default"]
        at = AppTest.from_function(_page_with_upload, args=(case["csv"],), default_timeout=60).run()
        at = next(c for c in at.checkbox if c.label.startswith("I approve resampling")).check().run()
        at = next(b for b in at.button if b.label == "Compare with references").click().run()
        assert not at.exception
        stored = at.session_state["spectrum_match_result"]
        _assert_outcome_matches(stored.report, stored.key, stored.resampled, stored.n_references,
                                stored.unknown, stored.config, case)


def _page_with_upload(csv_text):
    import io
    import streamlit as st
    original = st.file_uploader
    st.file_uploader = lambda *args, **kwargs: io.BytesIO(csv_text.encode("utf-8"))
    try:
        from src.ui.pages import spectrum
        spectrum.render()
    finally:
        st.file_uploader = original
