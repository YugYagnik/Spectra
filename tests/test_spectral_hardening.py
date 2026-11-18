"""
Phase 1.1 hardening tests (synthetic; no archive needed).

Covers: exception handling in match()/compare(), the shared invalid-value
module, resolution (FWHM) safeguards, grid-tolerance behaviour, configuration
validation and JSON-safe serialisation.
"""

from __future__ import annotations

import inspect
import json
import math

import numpy as np
import pytest

import src.data.invalid_values as invalid_values
import src.data.usgs_loader as usgs_loader
import src.spectral.matching as matching
import src.spectral.spectrum as spectrum_mod
from src.data.usgs_schema import DELETED_CHANNEL_SENTINEL
from src.spectral.errors import (
    ComparisonError,
    GridMismatchError,
    InsufficientOverlapError,
    PreprocessingUndefinedError,
    ScoreUndefinedError,
)
from src.spectral.matching import (
    METHODS,
    ComparisonMethod,
    MatchConfig,
    _jsonable,
    compare,
    comparison_data,
    match,
    register_method,
)
from src.spectral.preprocessing import (
    GRID_ATOL_NM,
    check_grid_compatibility,
    grids_compatible,
    mask_channels,
    normalise,
    remove_continuum,
    resample_linear,
    resolution_assessment,
    select_wavelength_range,
)
from src.spectral.spectrum import Spectrum

WL = np.linspace(400.0, 2500.0, 211)


def make(name, centre=1200.0, depth=0.2, width=80.0, base=0.5, wl=WL, fwhm=None):
    r = base - depth * np.exp(-0.5 * ((wl - centre) / width) ** 2)
    return Spectrum.from_arrays(wl, r, name=name, fwhm_nm=fwhm, metadata={"catalogue_key": name})


@pytest.fixture
def library():
    return [make("a", 900), make("b", 1400), make("c", 2000)]


@pytest.fixture
def temp_method():
    """Register a throwaway method; always removed afterwards."""
    added = []

    def _add(key, fn):
        register_method(ComparisonMethod(key, key, "s", "error", "u", True, False, "test", fn))
        added.append(key)
        return MatchConfig(key)

    yield _add
    for k in added:
        METHODS.pop(k, None)


# ---------------------------------------------------------------------------
# 1. Exception handling
# ---------------------------------------------------------------------------

class TestExceptionHierarchy:
    @pytest.mark.parametrize("exc", [GridMismatchError, InsufficientOverlapError,
                                     PreprocessingUndefinedError, ScoreUndefinedError])
    def test_all_expected_errors_are_comparison_errors(self, exc):
        assert issubclass(exc, ComparisonError)
        assert issubclass(exc, ValueError)           # backwards compatible

    def test_public_names_are_the_shared_classes(self):
        from src.spectral import preprocessing
        assert matching.InsufficientOverlapError is InsufficientOverlapError
        assert matching.GridMismatchError is GridMismatchError
        assert preprocessing.GridMismatchError is GridMismatchError


class TestUnexpectedErrorsPropagate:
    @pytest.mark.parametrize("error", [ValueError("bug in method"), TypeError("bug"),
                                       ZeroDivisionError(), KeyError("x"), RuntimeError("bug")])
    def test_method_bug_is_not_reported_as_exclusion(self, library, temp_method, error):
        def broken(a, b):
            raise error
        cfg = temp_method("broken", broken)
        with pytest.raises(type(error)):
            match(library[0], library, cfg)

    def test_preprocessing_bug_propagates(self, library, monkeypatch):
        def buggy(spectrum):
            raise ValueError("simulated programming error")
        monkeypatch.setattr(matching, "remove_continuum", buggy)
        with pytest.raises(ValueError, match="simulated programming error"):
            match(library[0], library, MatchConfig(continuum_removal=True))

    def test_attribute_error_propagates(self, library, monkeypatch):
        def buggy(*args, **kwargs):
            return None.attribute                    # noqa
        monkeypatch.setattr(matching, "resolution_assessment", buggy)
        with pytest.raises(AttributeError):
            match(library[0], library, MatchConfig())

    def test_non_spectrum_reference_raises(self, library):
        with pytest.raises(TypeError, match="Spectrum"):
            match(library[0], [library[1], "not a spectrum"], MatchConfig())

    def test_non_spectrum_unknown_raises(self, library):
        with pytest.raises(TypeError):
            match(np.zeros(5), library, MatchConfig())

    def test_bad_config_object_raises(self, library):
        with pytest.raises(TypeError, match="MatchConfig"):
            match(library[0], library, {"method": "sam"})

    def test_method_returning_non_number_raises_type_error(self, library, temp_method):
        cfg = temp_method("bad_type", lambda a, b: "not a number")
        with pytest.raises(TypeError, match="not a number"):
            match(library[0], library, cfg)


class TestExpectedErrorsAreExcludedWithReasons:
    def test_grid_mismatch(self, library):
        other = make("other", wl=np.linspace(400, 2500, 100))
        rep = match(other, library, MatchConfig())
        assert {e.error_type for e in rep.excluded} == {"GridMismatchError"}
        assert all("different wavelength grids" in e.reason for e in rep.excluded)

    def test_insufficient_overlap(self, library):
        rep = match(library[0], library, MatchConfig(wavelength_range_nm=(1000, 1150), min_span_nm=100))
        assert {e.error_type for e in rep.excluded} == {"InsufficientOverlapError"}

    def test_zero_normalisation_factor_excluded(self, library):
        zero = Spectrum.from_arrays(WL, np.zeros(WL.size), name="zero")
        rep = match(zero, library, MatchConfig("rmse", normalisation="max"))
        assert rep.candidates == ()
        assert {e.error_type for e in rep.excluded} == {"PreprocessingUndefinedError"}
        assert all("finite positive" in e.reason for e in rep.excluded)

    def test_negative_mean_normalisation_excluded(self, library):
        neg = Spectrum.from_arrays(WL, np.full(WL.size, -0.2), name="neg")
        rep = match(neg, library, MatchConfig("rmse", normalisation="mean"))
        assert {e.error_type for e in rep.excluded} == {"PreprocessingUndefinedError"}

    def test_zero_norm_spectrum_excluded_for_sam(self, library):
        zero = Spectrum.from_arrays(WL, np.zeros(WL.size), name="zero")
        rep = match(zero, library, MatchConfig("sam"))
        assert {e.error_type for e in rep.excluded} == {"ScoreUndefinedError"}
        assert all("all zeros" in e.reason for e in rep.excluded)

    @pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
    def test_non_finite_score_excluded_not_ranked(self, library, temp_method, bad):
        cfg = temp_method("nonfinite", lambda a, b: bad)
        rep = match(library[0], library, cfg)
        assert rep.candidates == ()
        assert {e.error_type for e in rep.excluded} == {"ScoreUndefinedError"}
        assert all("non-finite score" in e.reason for e in rep.excluded)

    def test_non_finite_score_rejected_by_compare_and_comparison_data(self, library, temp_method):
        cfg = temp_method("nonfinite2", lambda a, b: float("nan"))
        with pytest.raises(ScoreUndefinedError):
            compare(library[0], library[1], cfg)
        with pytest.raises(ScoreUndefinedError):
            comparison_data(library[0], library[1], cfg)

    def test_method_raising_comparison_error_is_excluded(self, library, temp_method):
        def undefined(a, b):
            raise ScoreUndefinedError("undefined for this data")
        rep = match(library[0], library, temp_method("undef", undefined))
        assert len(rep.excluded) == 3 and rep.excluded[0].reason == "undefined for this data"

    def test_mixed_library_keeps_valid_candidates(self, library):
        other = make("other", wl=np.linspace(400, 2500, 100))
        rep = match(library[0], [*library, other], MatchConfig())
        assert len(rep.candidates) == 3
        assert [e.reference_name for e in rep.excluded] == ["other"]


# ---------------------------------------------------------------------------
# 2. Shared invalid-value detection
# ---------------------------------------------------------------------------

class TestSharedInvalidValues:
    def test_loader_names_are_aliases_not_copies(self):
        assert usgs_loader._deleted_mask is invalid_values.deleted_channel_mask
        assert usgs_loader._nonfinite_mask is invalid_values.nonfinite_mask
        assert usgs_loader._invalid_mask is invalid_values.invalid_value_mask

    def test_spectrum_uses_the_shared_function(self):
        assert spectrum_mod.invalid_value_mask is invalid_values.invalid_value_mask

    def test_spectral_package_no_longer_imports_private_loader_names(self):
        import src.spectral.preprocessing as pp
        for mod in (spectrum_mod, pp, matching):
            assert "_invalid_mask" not in inspect.getsource(mod)

    def test_logic_defined_once(self):
        src_loader = inspect.getsource(usgs_loader)
        assert "DELETED_CHANNEL_LOWER" not in src_loader
        assert "np.isfinite(np.asarray" not in src_loader

    def test_invalid_values_module_has_no_project_dependencies_but_schema(self):
        src_iv = inspect.getsource(invalid_values)
        imports = [ln for ln in src_iv.splitlines() if ln.startswith(("import ", "from "))]
        project = [ln for ln in imports if "src." in ln]
        assert project == ["from src.data.usgs_schema import DELETED_CHANNEL_LOWER, DELETED_CHANNEL_UPPER"]

    def test_behaviour(self):
        arr = np.array([0.1, np.nan, np.inf, -np.inf, DELETED_CHANNEL_SENTINEL,
                        np.float32(DELETED_CHANNEL_SENTINEL), -0.01, 0.0])
        assert invalid_values.invalid_value_mask(arr).tolist() == [
            False, True, True, True, True, True, False, False]
        assert invalid_values.deleted_channel_mask(arr).tolist() == [
            False, False, False, False, True, True, False, False]
        assert invalid_values.nonfinite_mask(arr).tolist() == [
            False, True, True, True, False, False, False, False]


# ---------------------------------------------------------------------------
# 3. Resolution (FWHM) safeguards
# ---------------------------------------------------------------------------

F10 = np.full(WL.size, 10.0)


class TestFwhmHandling:
    @pytest.mark.parametrize("bad", [np.nan, np.inf, 0.0, -1.0])
    def test_unusable_fwhm_rejected(self, bad):
        f = F10.copy()
        f[3] = bad
        with pytest.raises(ValueError, match="FWHM|fwhm"):
            make("x", fwhm=f)

    def test_fwhm_known_flag(self):
        assert make("x", fwhm=F10).fwhm_known
        assert not make("x").fwhm_known

    def test_fwhm_preserved_by_value_and_mask_operations(self):
        s = make("x", fwhm=F10)
        ex = np.zeros(WL.size, bool)
        ex[:3] = True
        for out in (select_wavelength_range(s, 500, 2400), normalise(s), remove_continuum(s),
                    mask_channels(s, ex, "test")):
            np.testing.assert_array_equal(out.fwhm_nm, F10)

    def test_resample_records_no_convolution_and_drops_fwhm(self):
        s = make("x", fwhm=F10)
        out = resample_linear(s, WL[::2] + 3.0, target_name="grid B")
        assert out.fwhm_nm is None and not out.fwhm_known and out.is_resampled
        info = out.metadata["resampled_from"]
        assert info["instrument_response_convolved"] is False
        assert info["source_fwhm_known"] is True
        assert info["source_fwhm_range_nm"] == (10.0, 10.0)
        assert "no instrument-response convolution" in out.operations[-1]
        assert any("NOT an instrument-response" in w for w in out.warnings)
        assert any("not equivalent to a measurement on the target instrument" in w
                   for w in out.warnings)


class TestResolutionAssessment:
    def test_consistent(self):
        status, warns = resolution_assessment(make("a", fwhm=F10), make("b", fwhm=F10 * 1.02))
        assert status == "fwhm_consistent" and warns == ()

    def test_differs_reports_magnitude(self):
        status, warns = resolution_assessment(make("a", fwhm=F10), make("b", fwhm=F10 * 2))
        assert status == "fwhm_differs"
        assert "50%" in warns[0]

    def test_unknown_names_the_spectrum(self):
        status, warns = resolution_assessment(make("known", fwhm=F10), make("mystery"))
        assert status == "fwhm_unknown"
        assert "'mystery'" in warns[0] and "'known'" not in warns[0]

    def test_resampled_never_counts_as_equivalent_even_on_same_centres(self):
        a = resample_linear(make("a", fwhm=F10), WL[5:-5])
        b = resample_linear(make("b", fwhm=F10), WL[5:-5])
        assert grids_compatible(a, b)                    # same centres...
        status, warns = resolution_assessment(a, b)
        assert status == "resampled_without_convolution"  # ...but not equivalent response
        assert "does not give the two spectra equivalent spectral resolution" in warns[0]

    def test_assessment_restricted_to_compared_channels(self):
        f = F10.copy()
        f[:10] = 40.0                                    # differs only outside the mask
        m = np.ones(WL.size, bool)
        m[:10] = False
        assert resolution_assessment(make("a", fwhm=F10), make("b", fwhm=f), m)[0] == "fwhm_consistent"
        assert resolution_assessment(make("a", fwhm=F10), make("b", fwhm=f))[0] == "fwhm_differs"


class TestResolutionInMatchResults:
    def test_candidate_reports_status_and_warning(self):
        a, b = make("a", fwhm=F10), make("b", 1300, fwhm=F10 * 3)
        c = compare(a, b, MatchConfig())
        assert c.resolution_status == "fwhm_differs"
        assert any("Bandpass (FWHM) differs" in w for w in c.warnings)

    def test_consistent_fwhm_has_no_resolution_warning(self):
        c = compare(make("a", fwhm=F10), make("b", 1300, fwhm=F10), MatchConfig())
        assert c.resolution_status == "fwhm_consistent"
        assert not any("FWHM" in w for w in c.warnings)

    def test_unknown_fwhm(self, library):
        c = compare(library[0], library[1], MatchConfig())
        assert c.resolution_status == "fwhm_unknown"
        assert any("unavailable" in w for w in c.warnings)

    def test_resampled_pair(self, library):
        grid = np.linspace(410, 2490, 150)
        a, b = (resample_linear(s, grid) for s in library[:2])
        c = compare(a, b, MatchConfig())
        assert c.resolution_status == "resampled_without_convolution"
        assert any("without instrument-response convolution" in w for w in c.warnings)


# ---------------------------------------------------------------------------
# 4. Grid tolerance
# ---------------------------------------------------------------------------

class TestGridTolerance:
    def test_documented_value(self):
        from src.spectral import preprocessing
        assert GRID_ATOL_NM == 1e-6
        doc = inspect.getsource(preprocessing).split("GRID_ATOL_NM: float")[1][:900]
        assert "round-off" in doc and "NOT a physical tolerance" in doc

    def test_identical_grids_compare(self, library):
        check_grid_compatibility(library[0], library[1])

    @pytest.mark.parametrize("delta", [1e-12, 1e-9, 1e-7, 9e-7])
    def test_floating_point_noise_accepted(self, delta):
        a = make("a")
        b = make("b", wl=WL + delta)
        assert grids_compatible(a, b)
        assert compare(a, b, MatchConfig()).n_channels == WL.size

    def test_unit_conversion_round_trip_accepted(self):
        wl = (WL / 1000.0) * 1000.0
        assert grids_compatible(make("a"), make("b", wl=wl))

    @pytest.mark.parametrize("delta", [2e-6, 1e-3, 0.01, 0.5, 5.0])
    def test_meaningful_uniform_shift_rejected(self, delta):
        with pytest.raises(GridMismatchError, match="difference"):
            check_grid_compatibility(make("a"), make("b", wl=WL + delta))

    def test_single_channel_shift_rejected(self):
        wl = WL.copy()
        wl[100] += 0.01
        with pytest.raises(GridMismatchError, match="channel 100"):
            check_grid_compatibility(make("a"), make("b", wl=wl))

    def test_float32_rounded_grid_is_rejected_not_silently_accepted(self):
        wl64 = WL + 0.123456789                          # non-integer centres
        wl32 = wl64.astype(np.float32).astype(float)
        assert (np.abs(wl32 - wl64) > GRID_ATOL_NM).any()  # float32 loses ~1e-5..1e-4 nm
        with pytest.raises(GridMismatchError):
            check_grid_compatibility(make("a", wl=wl64), make("b", wl=wl32))

    def test_mismatch_does_not_resample(self, library):
        other = make("other", wl=WL + 0.01)
        rep = match(other, library, MatchConfig())
        assert rep.candidates == ()
        assert other.metadata.get("resampled_from") is None
        assert not any("resampl" in op for op in other.operations)

    @pytest.mark.parametrize("bad", [-1e-6, float("nan"), float("inf")])
    def test_invalid_tolerance_rejected(self, bad):
        with pytest.raises(ValueError, match="tolerance"):
            grids_compatible(make("a"), make("b"), atol_nm=bad)


# ---------------------------------------------------------------------------
# 5. Configuration validation and serialisation
# ---------------------------------------------------------------------------

class TestConfigValidation:
    @pytest.mark.parametrize("kwargs,msg", [
        ({"method": "SAM"}, "unknown method"),
        ({"method": None}, "unknown method"),
        ({"method": 3}, "unknown method"),
        ({"min_channels": 2.5}, "integer"),
        ({"min_channels": True}, "integer"),
        ({"min_channels": 1}, "at least 2"),
        ({"min_span_nm": float("nan")}, "finite"),
        ({"min_span_nm": float("inf")}, "finite"),
        ({"min_span_nm": -5}, "finite"),
        ({"wavelength_range_nm": (float("nan"), 2000)}, "finite"),
        ({"wavelength_range_nm": (400, float("inf"))}, "finite"),
        ({"wavelength_range_nm": (2000, 400)}, "min < max"),
        ({"wavelength_range_nm": (400,)}, "pair"),
        ({"wavelength_range_nm": ("a", "b")}, "pair"),
        ({"wavelength_range_nm": (1000, 1050), "min_span_nm": 100}, "less than min_span_nm"),
        ({"continuum_removal": "yes"}, "True or False"),
        ({"normalisation": "median"}, "normalisation"),
    ])
    def test_invalid_config_fails_clearly(self, kwargs, msg):
        with pytest.raises(ValueError, match=msg):
            MatchConfig(**kwargs)

    def test_valid_values_are_normalised(self):
        cfg = MatchConfig(wavelength_range_nm=[400, 2500], min_channels=np.int64(10), min_span_nm=50)
        assert cfg.wavelength_range_nm == (400.0, 2500.0)
        assert type(cfg.min_channels) is int and type(cfg.min_span_nm) is float


class TestSerialisation:
    def _walk_types(self, obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                assert isinstance(k, str)
                self._walk_types(v)
        elif isinstance(obj, list):
            for v in obj:
                self._walk_types(v)
        else:
            assert obj is None or type(obj) in (str, int, float, bool), type(obj)
            if isinstance(obj, float):
                assert math.isfinite(obj)

    def test_report_is_strict_json_with_plain_types(self, library):
        other = make("other", wl=np.linspace(400, 2500, 100))
        cfg = MatchConfig("sam", wavelength_range_nm=(450, 2450), continuum_removal=True)
        d = match(library[0], [*library, other], cfg).to_dict()
        json.dumps(d, allow_nan=False)
        self._walk_types(d)
        assert d["excluded"][0]["error_type"] == "GridMismatchError"
        assert d["candidates"][0]["resolution_status"] == "fwhm_unknown"
        assert d["config"]["wavelength_range_nm"] == [450.0, 2450.0]

    def test_empty_report_serialises(self, library):
        zero = Spectrum.from_arrays(WL, np.zeros(WL.size), name="zero")
        d = match(zero, library, MatchConfig()).to_dict()
        assert d["status"] == "no_valid_comparison" and d["candidates"] == []
        json.dumps(d, allow_nan=False)

    def test_jsonable_rejects_non_finite_and_unknown_types(self):
        with pytest.raises(ValueError, match="non-finite"):
            _jsonable({"x": float("nan")})
        with pytest.raises(ValueError):
            _jsonable([np.float64("inf")])
        with pytest.raises(TypeError):
            _jsonable(object())

    def test_jsonable_converts_numpy_types(self):
        out = _jsonable({"a": np.float32(0.5), "b": np.int64(3), "c": np.bool_(True), "d": np.arange(2)})
        assert out == {"a": 0.5, "b": 3, "c": True, "d": [0, 1]}
        assert type(out["b"]) is int and type(out["c"]) is bool
