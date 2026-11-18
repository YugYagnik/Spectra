"""
Unit tests for src.spectral.matching (synthetic, deterministic; no archive).
"""

from __future__ import annotations

import json
from dataclasses import fields

import numpy as np
import pytest

from src.data.usgs_schema import DELETED_CHANNEL_SENTINEL
from src.spectral.matching import (
    METHODS,
    ComparisonMethod,
    InsufficientOverlapError,
    MatchCandidate,
    MatchConfig,
    MatchReport,
    comparison_data,
    compare,
    match,
    register_method,
    root_mean_square_error,
    spectral_angle,
)
from src.spectral.preprocessing import GridMismatchError, resample_linear
from src.spectral.spectrum import Spectrum
from src.visualisation.plots import comparison_figure

WL = np.linspace(400.0, 2500.0, 211)


def band(centre, depth, width, wl=WL):
    return depth * np.exp(-0.5 * ((wl - centre) / width) ** 2)


def make(name, bands, base=0.5, wl=WL, mineral=None):
    r = np.full(wl.size, base, dtype=float)
    for c, d, w in bands:
        r = r - band(c, d, w, wl)
    return Spectrum.from_arrays(wl, r, name=name,
                                metadata={"mineral_name": mineral or name, "catalogue_key": name,
                                          "sample_id": f"S-{name}", "instrument_family": "SYNTH",
                                          "limitations": ("synthetic test spectrum",)})


@pytest.fixture
def library():
    return [
        make("alpha", [(900, 0.20, 60), (1900, 0.15, 80)]),
        make("beta", [(1400, 0.25, 40), (2200, 0.20, 50)]),
        make("gamma", [(1000, 0.35, 150)]),
        make("delta", [(2300, 0.10, 30)], base=0.6),
    ]


def noisy(s, sigma, seed=0):
    rng = np.random.default_rng(seed)
    return Spectrum.from_arrays(s.wavelength_nm, s.reflectance + rng.normal(0, sigma, s.n_channels),
                                name=f"{s.name}+noise{sigma}")


# ---------------------------------------------------------------------------
# Metric functions
# ---------------------------------------------------------------------------

class TestMetrics:
    def test_sam_identical_and_scaled_is_zero(self):
        a = np.array([0.1, 0.3, 0.5])
        assert spectral_angle(a, a) == pytest.approx(0.0, abs=1e-7)
        assert spectral_angle(a, 3.0 * a) == pytest.approx(0.0, abs=1e-7)

    def test_sam_orthogonal(self):
        assert spectral_angle(np.array([1.0, 0.0]), np.array([0.0, 1.0])) == pytest.approx(np.pi / 2)

    def test_sam_zero_vector_rejected(self):
        # An all-zero vector makes the angle undefined (a score problem, not an overlap problem).
        from src.spectral.errors import ComparisonError, ScoreUndefinedError
        with pytest.raises(ScoreUndefinedError) as exc:
            spectral_angle(np.zeros(3), np.ones(3))
        assert isinstance(exc.value, ComparisonError)

    def test_rmse_known_values(self):
        a = np.array([0.1, 0.2, 0.3, 0.4])
        assert root_mean_square_error(a, a) == 0.0
        assert root_mean_square_error(a, a + 0.05) == pytest.approx(0.05)
        assert root_mean_square_error(np.array([0.0, 0.0]), np.array([0.3, 0.4])) == pytest.approx(
            np.sqrt((0.09 + 0.16) / 2))

    @pytest.mark.parametrize("fn", [spectral_angle, root_mean_square_error])
    def test_shape_mismatch_rejected(self, fn):
        with pytest.raises(ValueError):
            fn(np.ones(3), np.ones(4))

    def test_score_definitions(self):
        assert METHODS["sam"].score_kind == "distance" and METHODS["sam"].lower_is_better
        assert METHODS["sam"].score_units == "radians"
        assert METHODS["rmse"].score_kind == "error" and METHODS["rmse"].lower_is_better
        assert METHODS["rmse"].brightness_sensitive and not METHODS["sam"].brightness_sensitive


# ---------------------------------------------------------------------------
# Matching behaviour
# ---------------------------------------------------------------------------

class TestSelfAndNoise:
    @pytest.mark.parametrize("method,norm", [("sam", None), ("rmse", None), ("rmse", "max"),
                                             ("sam", "mean")])
    def test_each_spectrum_matches_itself_first(self, library, method, norm):
        for s in library:
            rep = match(s, library, MatchConfig(method, normalisation=norm))
            assert rep.best.reference_name == s.name
            assert rep.best.score == pytest.approx(0.0, abs=1e-6)

    @pytest.mark.parametrize("method", ["sam", "rmse"])
    def test_noisy_spectrum_still_ranks_source_first(self, library, method):
        for s in library:
            rep = match(noisy(s, 0.005), library, MatchConfig(method, normalisation="max"))
            assert rep.best.reference_name == s.name
            assert rep.best.score > 0.0

    @pytest.mark.parametrize("method", ["sam", "rmse"])
    def test_score_grows_with_noise(self, library, method):
        src = library[0]
        scores = [compare(noisy(src, sig, seed=1), src, MatchConfig(method)).score
                  for sig in (0.001, 0.01, 0.05)]
        assert scores[0] < scores[1] < scores[2]

    def test_different_spectra_score_worse_than_noisy_self(self, library):
        a, b = library[0], library[1]
        cfg = MatchConfig("sam")
        assert compare(noisy(a, 0.005), a, cfg).score < compare(a, b, cfg).score


class TestRanking:
    def test_sam_ranking_order_matches_known_angles(self):
        base = make("u", [(1200, 0.2, 80)])
        refs = [make(f"r{k}", [(1200 + k * 60, 0.2, 80)]) for k in (3, 0, 1, 5, 2)]
        rep = match(base, refs, MatchConfig("sam"))
        assert [c.reference_name for c in rep.candidates] == ["r0", "r1", "r2", "r3", "r5"]
        scores = [c.score for c in rep.candidates]
        assert scores == sorted(scores)
        assert [c.rank for c in rep.candidates] == [1, 2, 3, 4, 5]
        manual = {r.name: spectral_angle(base.reflectance, r.reflectance) for r in refs}
        for c in rep.candidates:
            assert c.score == pytest.approx(manual[c.reference_name])

    def test_rmse_ranking_equals_constant_offsets(self):
        u = make("u", [(1200, 0.2, 80)])
        refs = [Spectrum.from_arrays(WL, u.reflectance + off, name=f"off{off}")
                for off in (0.10, 0.01, 0.05)]
        rep = match(u, refs, MatchConfig("rmse"))
        assert [c.reference_name for c in rep.candidates] == ["off0.01", "off0.05", "off0.1"]
        for c, off in zip(rep.candidates, (0.01, 0.05, 0.10)):
            assert c.score == pytest.approx(off)

    def test_score_gaps(self, library):
        rep = match(library[0], library, MatchConfig("sam"))
        for a, b in zip(rep.candidates, rep.candidates[1:]):
            assert a.score_gap_to_next == pytest.approx(b.score - a.score)
        assert rep.candidates[-1].score_gap_to_next is None

    def test_ties_broken_deterministically_by_name(self):
        u = make("u", [(1200, 0.2, 80)])
        refs = [Spectrum.from_arrays(WL, u.reflectance, name=n) for n in ("zeta", "eta", "beta")]
        rep = match(u, refs, MatchConfig("rmse"))
        assert [c.reference_name for c in rep.candidates] == ["beta", "eta", "zeta"]

    def test_sam_ignores_brightness_rmse_does_not(self):
        u = make("u", [(1200, 0.2, 80)])
        bright = Spectrum.from_arrays(WL, u.reflectance * 1.5, name="bright")
        assert compare(u, bright, MatchConfig("sam")).score == pytest.approx(0.0, abs=1e-6)
        assert compare(u, bright, MatchConfig("rmse")).score > 0.1
        assert compare(u, bright, MatchConfig("rmse", normalisation="max")).score == pytest.approx(0.0, abs=1e-9)


# ---------------------------------------------------------------------------
# Grids, invalid channels, insufficient overlap
# ---------------------------------------------------------------------------

class TestGridsAndCoverage:
    def test_different_grid_rejected_by_compare(self, library):
        other = make("other", [(900, 0.2, 60)], wl=np.linspace(400, 2500, 150))
        with pytest.raises(GridMismatchError):
            compare(other, library[0], MatchConfig())

    def test_different_grid_excluded_from_match_with_reason(self, library):
        other = make("other", [(900, 0.2, 60)], wl=np.linspace(400, 2500, 150))
        rep = match(other, library, MatchConfig())
        assert rep.candidates == ()
        assert rep.status == "no_valid_comparison"
        assert len(rep.excluded) == len(library)
        assert all("different wavelength grids" in e.reason for e in rep.excluded)

    def test_explicit_resampling_allows_comparison_and_is_reported(self, library):
        wl2 = np.linspace(405, 2495, 150)
        src = library[0]
        unknown = resample_linear(src, wl2, target_name="instrument-2 grid")
        refs2 = [resample_linear(r, wl2, target_name="instrument-2 grid") for r in library]
        rep = match(unknown, refs2, MatchConfig("sam"))
        assert rep.best.reference_name == src.name
        assert any("interpolated" in w for w in rep.best.warnings)
        assert any("explicit linear resampling" in op for op in rep.best.unknown_operations)

    def test_invalid_channels_excluded_and_counted(self):
        a = make("a", [(1200, 0.2, 80)])
        b = make("b", [(1250, 0.2, 80)])
        ra, rb = a.reflectance.copy(), b.reflectance.copy()
        ra[[3, 10, 20]] = [np.nan, np.inf, -np.inf]
        rb[[10, 50, 60]] = DELETED_CHANNEL_SENTINEL
        ua = Spectrum.from_arrays(WL, ra, name="a")
        ub = Spectrum.from_arrays(WL, rb, name="b")
        cand = compare(ua, ub, MatchConfig("sam"))
        keep = np.ones(WL.size, bool)
        keep[[3, 10, 20, 50, 60]] = False
        assert cand.n_channels == int(keep.sum()) == WL.size - 5
        assert cand.score == pytest.approx(spectral_angle(a.reflectance[keep], b.reflectance[keep]))

    def test_values_at_invalid_channels_cannot_affect_score(self):
        a = make("a", [(1200, 0.2, 80)])
        b = make("b", [(1250, 0.2, 80)])
        scores = []
        for junk in (np.nan, DELETED_CHANNEL_SENTINEL):
            r = b.reflectance.copy()
            r[[5, 6, 7]] = junk
            scores.append(compare(a, Spectrum.from_arrays(WL, r, name="b"), MatchConfig("rmse")).score)
        assert scores[0] == pytest.approx(scores[1])

    def test_too_few_channels_produces_no_score(self, library):
        cfg = MatchConfig("sam", wavelength_range_nm=(1000, 1100), min_channels=30)
        with pytest.raises(InsufficientOverlapError, match="at least 30"):
            compare(library[0], library[1], cfg)
        rep = match(library[0], library, cfg)
        assert rep.status == "no_valid_comparison"
        assert rep.best is None
        assert all("at least 30" in e.reason for e in rep.excluded)

    def test_too_narrow_span_produces_no_score(self, library):
        # Data valid only over 1000-1100 nm; the config itself is reasonable.
        narrow = Spectrum.from_arrays(
            WL, np.where((WL >= 1000) & (WL <= 1100), library[0].reflectance, np.nan), name="narrow")
        cfg = MatchConfig("sam", min_channels=5, min_span_nm=200)
        with pytest.raises(InsufficientOverlapError, match="span only"):
            compare(narrow, library[1], cfg)

    def test_range_narrower_than_min_span_is_rejected_as_config(self):
        with pytest.raises(ValueError, match="less than min_span_nm"):
            MatchConfig("sam", wavelength_range_nm=(1000, 1100), min_channels=5, min_span_nm=200)

    def test_disjoint_valid_ranges_produce_no_score(self):
        r1 = np.where(WL < 1400, 0.5, np.nan)
        r2 = np.where(WL >= 1500, 0.5, np.nan)
        u = Spectrum.from_arrays(WL, r1, name="vnir-only")
        ref = Spectrum.from_arrays(WL, r2, name="swir-only")
        with pytest.raises(InsufficientOverlapError, match="only 0 channel"):
            compare(u, ref, MatchConfig())

    def test_partial_overlap_warns(self):
        u = make("u", [(1200, 0.2, 80)])
        r = np.where(WL > 1600, make("r", [(1900, 0.2, 80)]).reflectance, np.nan)
        cand = compare(u, Spectrum.from_arrays(WL, r, name="r"), MatchConfig())
        assert any("overlap" in w for w in cand.warnings)


# ---------------------------------------------------------------------------
# Evidence, honesty and configuration
# ---------------------------------------------------------------------------

BANNED = ("prob", "confiden", "likelihood", "percent", "certain", "posterior")


class TestEvidenceAndHonesty:
    def test_candidate_contains_required_evidence(self, library):
        cfg = MatchConfig("sam", wavelength_range_nm=(500, 2400), continuum_removal=True)
        c = match(library[0], library, cfg).best
        assert c.mineral_name == "alpha"
        assert c.sample_id == "S-alpha"
        assert c.instrument_family == "SYNTH"
        assert c.method == "sam" and c.score_name == "spectral_angle_rad"
        assert c.score_kind == "distance" and c.lower_is_better is True
        assert c.n_channels > 0
        lo, hi = c.wavelength_range_nm
        assert 500 <= lo < hi <= 2400
        assert "continuum removal (upper convex hull)" in c.preprocessing
        assert "wavelength range 500-2400 nm" in c.preprocessing
        assert any("continuum removal" in op for op in c.reference_operations)
        assert c.limitations == ("synthetic test spectrum",)
        assert "spectral_angle_deg" in c.details
        assert "not a mineral identification" in c.interpretation

    def test_no_probability_or_confidence_fields(self, library):
        rep = match(library[0], library, MatchConfig())
        names = [f.name for f in fields(MatchCandidate)] + [f.name for f in fields(MatchReport)]
        for n in names:
            assert not any(b in n.lower() for b in BANNED), n
        d = rep.to_dict()
        json.dumps(d)                                  # serialisable for a future frontend

        def keys(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    yield k
                    yield from keys(v)
            elif isinstance(o, list):
                for v in o:
                    yield from keys(v)
        for k in keys(d):
            assert not any(b in k.lower() for b in BANNED), k

    def test_caveats_state_scores_are_not_identification(self, library):
        rep = match(library[0], library, MatchConfig())
        text = " ".join(rep.caveats)
        assert "not probabilities" in text
        assert "do not establish mineral identity" in text
        assert "elemental composition" in text
        assert "laboratory" in text
        assert "4 reference spectra were supplied; 4 were scored" in text

    def test_rmse_without_normalisation_warns(self, library):
        c = compare(library[0], library[1], MatchConfig("rmse"))
        assert any("sensitive to overall brightness" in w for w in c.warnings)
        c2 = compare(library[0], library[1], MatchConfig("rmse", normalisation="max"))
        assert not any("sensitive to overall brightness" in w for w in c2.warnings)

    def test_unknown_fwhm_is_flagged(self, library):
        c = compare(library[0], library[1], MatchConfig())
        assert any("FWHM" in w for w in c.warnings)

    def test_inputs_are_not_modified(self, library):
        before = [s.reflectance.copy() for s in library]
        match(library[0], library, MatchConfig("rmse", continuum_removal=True, normalisation="max"))
        for s, b in zip(library, before):
            np.testing.assert_array_equal(s.reflectance, b)

    @pytest.mark.parametrize("kwargs", [
        {"method": "cosine"}, {"normalisation": "median"}, {"min_channels": 1},
        {"wavelength_range_nm": (1000, 500)}, {"min_span_nm": -1},
    ])
    def test_invalid_config_rejected(self, kwargs):
        with pytest.raises(ValueError):
            MatchConfig(**kwargs)

    def test_new_method_can_be_registered(self, library):
        m = ComparisonMethod("test_l1", "Mean absolute difference", "mad", "error", "reflectance",
                             True, True, "test only", lambda a, b: float(np.mean(np.abs(a - b))))
        register_method(m)
        try:
            rep = match(library[0], library, MatchConfig("test_l1"))
            assert rep.best.reference_name == "alpha"
            with pytest.raises(ValueError, match="already registered"):
                register_method(m)
        finally:
            METHODS.pop("test_l1", None)


# ---------------------------------------------------------------------------
# Visualisation support
# ---------------------------------------------------------------------------

class TestComparisonData:
    def test_arrays_and_residual(self, library):
        cfg = MatchConfig("rmse", normalisation="max")
        cd = comparison_data(library[0], library[1], cfg)
        n = cd.wavelength_nm.size
        for arr in (cd.unknown_processed, cd.reference_processed, cd.residual,
                    cd.unknown_input, cd.reference_input):
            assert arr.shape == (n,)
        np.testing.assert_allclose(cd.residual, cd.unknown_processed - cd.reference_processed)
        assert cd.score == pytest.approx(compare(library[0], library[1], cfg).score)
        assert cd.unknown_processed.max() == pytest.approx(1.0)

    def test_comparison_figure(self, library):
        cd = comparison_data(library[0], library[1], MatchConfig())
        fig = comparison_figure(cd)
        assert len(fig.data) == 3
        assert "not a probability" in fig.layout.title.text
        assert list(fig.data[2].y) == pytest.approx(list(cd.residual))
