"""
Integration tests: the matching engine with REAL USGS splib07 reference spectra.

Skipped automatically when the archive is absent (see Data/README.md).
"""

from __future__ import annotations

import numpy as np
import pytest

from src.data.catalogue import CATALOGUE
from src.data.usgs_schema import BECKMAN_N_CHANNELS
from src.spectral.matching import MatchConfig, comparison_data, compare, match
from src.spectral.preprocessing import GridMismatchError, resample_linear
from src.spectral.references import default_archive_path, load_catalogue_references
from src.spectral.spectrum import Spectrum
from src.visualisation.plots import comparison_figure

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not default_archive_path().is_file(),
                       reason="USGS splib07 archive not present (see Data/README.md)"),
]

# Verified deleted-channel counts (same values as tests/test_usgs_integration.py).
EXPECTED_DELETED = {
    "hematite_gds27": 6, "olivine_gds71b": 13, "enstatite_nmnh128288": 5,
    "labradorite_hs17_3b": 3, "jarosite_jr2501": 1, "kaolinite_kga1": 2,
    "montmorillonite_swy1": 2, "gypsum_hs333_3b": 3,
}

CONFIGS = [
    MatchConfig("sam"),
    MatchConfig("rmse", normalisation="max"),
    MatchConfig("sam", continuum_removal=True),
    MatchConfig("rmse", continuum_removal=True),
]


@pytest.fixture(scope="module")
def refs():
    return load_catalogue_references()


def by_key(refs, key):
    return next(r for r in refs if r.metadata["catalogue_key"] == key)


def noisy_copy(ref, sigma, seed):
    rng = np.random.default_rng(seed)
    v = ref.reflectance.copy()
    v[ref.valid] += rng.normal(0.0, sigma, ref.n_valid)
    return Spectrum.from_arrays(ref.wavelength_nm, np.where(ref.valid, v, np.nan),
                                name=f"noisy {ref.name}")


class TestReferenceLoading:
    def test_all_catalogue_entries_load(self, refs):
        assert [r.metadata["catalogue_key"] for r in refs] == list(CATALOGUE)

    @pytest.mark.parametrize("key", list(CATALOGUE))
    def test_metadata_grid_and_masks_preserved(self, refs, key):
        r, e = by_key(refs, key), CATALOGUE[key]
        assert r.n_channels == BECKMAN_N_CHANNELS
        assert r.metadata["sample_id"] == e.sample_id
        assert r.metadata["spectrometer_code"] == e.spectrometer_code
        assert r.metadata["instrument_family"] == "BECK"
        assert r.metadata["origin"] == e.origin
        assert r.metadata["uncertainty_notes"] == e.uncertainty_notes
        assert r.metadata["reference_type"] == "laboratory"
        assert e.zip_member in r.metadata["archive_source"]
        assert r.fwhm_nm is not None and r.fwhm_nm.shape == (BECKMAN_N_CHANNELS,)
        # invalid channels kept in place and flagged, raw sentinels preserved
        assert r.n_channels - r.n_valid == EXPECTED_DELETED[key]
        assert r.metadata["n_deleted_channels"] == EXPECTED_DELETED[key]
        sentinel = np.isclose(r.original_reflectance, -1.23e34, rtol=1e-4)
        np.testing.assert_array_equal(sentinel, ~r.valid)
        # pairing: valid reflectance equals the raw file values at the same index
        np.testing.assert_array_equal(r.reflectance[r.valid], r.original_reflectance[r.valid])
        assert r.wavelength_nm.min() == pytest.approx(205.1)
        assert r.wavelength_nm.max() == pytest.approx(2976.0)

    def test_unknown_key_rejected(self):
        with pytest.raises(KeyError):
            load_catalogue_references(["not_a_key"])

    def test_missing_archive_reported(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            load_catalogue_references(archive_path=tmp_path / "missing.zip")


class TestRealMatching:
    @pytest.mark.parametrize("cfg", CONFIGS, ids=lambda c: f"{c.method}-cr{int(c.continuum_removal)}-{c.normalisation}")
    def test_every_reference_matches_itself_first(self, refs, cfg):
        for r in refs:
            rep = match(r, refs, cfg)
            assert rep.best.reference_name == r.name
            assert rep.best.score == pytest.approx(0.0, abs=1e-6)
            assert len(rep.candidates) == len(refs) and rep.excluded == ()

    @pytest.mark.parametrize("method,norm", [("sam", None), ("rmse", "max")])
    def test_noisy_reference_ranks_its_source_first(self, refs, method, norm):
        for i, r in enumerate(refs):
            rep = match(noisy_copy(r, 0.005, seed=i), refs, MatchConfig(method, normalisation=norm))
            assert rep.best.reference_name == r.name
            assert rep.best.score > 0

    def test_overlap_respects_each_references_invalid_channels(self, refs):
        olivine, hematite = by_key(refs, "olivine_gds71b"), by_key(refs, "hematite_gds27")
        c = compare(olivine, hematite, MatchConfig())
        assert c.n_channels == int((olivine.valid & hematite.valid).sum())
        assert c.wavelength_range_nm[1] < 2688.0          # olivine's deleted long-wave channels

    def test_wavelength_range_restricts_channels(self, refs):
        cfg = MatchConfig("sam", wavelength_range_nm=(400.0, 2500.0))
        c = compare(refs[0], refs[1], cfg)
        lo, hi = c.wavelength_range_nm
        assert lo >= 400.0 and hi <= 2500.0

    def test_evidence_fields_on_real_result(self, refs):
        rep = match(noisy_copy(by_key(refs, "kaolinite_kga1"), 0.005, seed=7), refs,
                    MatchConfig("sam", continuum_removal=True))
        b = rep.best
        assert b.catalogue_key == "kaolinite_kga1"
        assert b.sample_id == "KGa-1" and b.spectrometer_code == "BECKb"
        assert b.instrument_family == "BECK"
        assert any("Laboratory reflectance" in lim for lim in b.limitations)
        assert any("crystallinity" in lim for lim in b.limitations)    # catalogue note carried through
        assert any("FWHM" in w for w in b.warnings)                     # unknown has no FWHM
        assert rep.to_dict()["status"] == "candidates_ranked"

    def test_comparison_data_and_figure_from_real_spectra(self, refs):
        cd = comparison_data(by_key(refs, "gypsum_hs333_3b"), by_key(refs, "kaolinite_kga1"),
                             MatchConfig("sam", continuum_removal=True))
        assert cd.wavelength_nm.size > 400
        assert len(comparison_figure(cd).data) == 3


class TestRealHardening:
    def test_beckman_pairs_have_consistent_fwhm_and_no_resolution_warning(self, refs):
        c = compare(refs[0], refs[1], MatchConfig())
        assert c.resolution_status == "fwhm_consistent"
        assert not any("FWHM" in w for w in c.warnings)

    def test_unknown_without_fwhm_is_flagged(self, refs):
        c = compare(noisy_copy(refs[0], 0.005, seed=3), refs[0], MatchConfig())
        assert c.resolution_status == "fwhm_unknown"

    def test_resampled_real_spectra_are_never_reported_as_equivalent(self, refs):
        grid = np.linspace(400.0, 2500.0, 300)
        a, b = (resample_linear(r, grid, target_name="test grid") for r in refs[:2])
        assert a.metadata["resampled_from"]["source_fwhm_known"] is True
        assert compare(a, b, MatchConfig()).resolution_status == "resampled_without_convolution"

    @pytest.mark.parametrize("shift_nm", [0.001, 0.01, 1.0])
    def test_slightly_shifted_real_grid_rejected(self, refs, shift_nm):
        r = refs[0]
        shifted = Spectrum.from_arrays(r.wavelength_nm + shift_nm, r.original_reflectance, name="shifted")
        with pytest.raises(GridMismatchError):
            compare(shifted, r, MatchConfig())

    def test_real_report_is_strict_json(self, refs):
        import json
        rep = match(noisy_copy(refs[0], 0.005, seed=0), refs, MatchConfig("sam", continuum_removal=True))
        json.dumps(rep.to_dict(), allow_nan=False)
        assert rep.excluded == ()


class TestRealGridHandling:
    def test_spectrum_on_another_grid_is_rejected(self, refs):
        other_grid = np.linspace(400.0, 2500.0, 300)
        moved = resample_linear(by_key(refs, "hematite_gds27"), other_grid, target_name="test grid")
        with pytest.raises(GridMismatchError):
            compare(moved, refs[0], MatchConfig())
        rep = match(moved, refs, MatchConfig())
        assert rep.status == "no_valid_comparison"
        assert len(rep.excluded) == len(refs)

    def test_comparison_possible_only_after_explicit_resampling_of_both(self, refs):
        grid = np.linspace(400.0, 2500.0, 300)
        unknown = resample_linear(by_key(refs, "hematite_gds27"), grid, target_name="test grid")
        refs2 = [resample_linear(r, grid, target_name="test grid") for r in refs]
        rep = match(unknown, refs2, MatchConfig("sam"))
        assert rep.best.catalogue_key == "hematite_gds27"
        assert any("interpolated" in w for w in rep.best.warnings)
