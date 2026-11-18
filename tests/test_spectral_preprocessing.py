"""
Unit tests for src.spectral.spectrum and src.spectral.preprocessing.

Synthetic, deterministic data only; no archive needed.
"""

from __future__ import annotations

import numpy as np
import pytest

from src.data.usgs_schema import DELETED_CHANNEL_SENTINEL
from src.spectral.preprocessing import (
    GridMismatchError,
    bandpass_differs,
    check_grid_compatibility,
    grids_compatible,
    mask_channels,
    mask_invalid_channels,
    normalise,
    remove_continuum,
    resample_linear,
    select_wavelength_range,
)
from src.spectral.spectrum import Spectrum

WL = np.linspace(400.0, 2500.0, 211)          # 10 nm spacing


def band(wl, centre, depth, width):
    return depth * np.exp(-0.5 * ((wl - centre) / width) ** 2)


def synth(wl=WL, base=0.5, bands=((1000.0, 0.2, 60.0),), slope=0.0, name="synthetic"):
    r = base + slope * (wl - wl[0]) / (wl[-1] - wl[0])
    for c, d, w in bands:
        r = r - band(wl, c, d, w)
    return Spectrum.from_arrays(wl, r, name=name)


# ---------------------------------------------------------------------------
# Spectrum container
# ---------------------------------------------------------------------------

class TestSpectrumContainer:
    def test_invalid_values_are_flagged_and_logged(self):
        r = np.full(6, 0.4)
        r[[1, 2, 3, 4]] = [np.nan, np.inf, -np.inf, DELETED_CHANNEL_SENTINEL]
        s = Spectrum.from_arrays(np.arange(6) * 100.0 + 400, r)
        assert s.valid.tolist() == [True, False, False, False, False, True]
        assert s.n_valid == 2
        assert "4 of 6 channels flagged invalid" in s.operations[0]

    def test_original_values_preserved_exactly(self):
        r = np.array([0.1, np.nan, DELETED_CHANNEL_SENTINEL, 0.3])
        s = Spectrum.from_arrays([400, 500, 600, 700], r)
        np.testing.assert_array_equal(s.original_reflectance, r)

    def test_arrays_read_only_and_inputs_not_shared(self):
        wl, r = WL.copy(), np.full(WL.size, 0.5)
        s = Spectrum.from_arrays(wl, r)
        for arr in (s.wavelength_nm, s.reflectance, s.valid, s.original_reflectance):
            assert not arr.flags.writeable
        r[0] = 9.0
        assert s.reflectance[0] == 0.5

    def test_length_mismatch_rejected(self):
        with pytest.raises(ValueError, match="cannot be safely paired"):
            Spectrum.from_arrays([400, 500, 600], [0.1, 0.2])

    @pytest.mark.parametrize("wl", [[400, 400, 500], [500, 400, 600], [400, np.nan, 600]])
    def test_bad_wavelength_grid_rejected(self, wl):
        with pytest.raises(ValueError):
            Spectrum.from_arrays(wl, [0.1, 0.2, 0.3])

    def test_to_dataframe_has_valid_channels_only(self):
        s = Spectrum.from_arrays([400, 500, 600], [0.1, np.nan, 0.3])
        df = s.to_dataframe()
        assert df["wavelength_nm"].tolist() == [400, 600]
        assert df["reflectance"].tolist() == [0.1, 0.3]

    def test_from_dataframe(self):
        import pandas as pd
        s = Spectrum.from_dataframe(pd.DataFrame({"wavelength_nm": [400, 500], "reflectance": [0.2, 0.3]}))
        assert s.n_channels == 2
        with pytest.raises(ValueError, match="missing column"):
            Spectrum.from_dataframe(pd.DataFrame({"x": [1]}))


# ---------------------------------------------------------------------------
# Masking and range selection
# ---------------------------------------------------------------------------

class TestMaskingAndRange:
    def test_select_range_keeps_grid_and_masks_outside(self):
        s = synth()
        out = select_wavelength_range(s, 800, 1200)
        np.testing.assert_array_equal(out.wavelength_nm, s.wavelength_nm)   # grid unchanged
        inside = (WL >= 800) & (WL <= 1200)
        np.testing.assert_array_equal(out.valid, inside)
        np.testing.assert_array_equal(out.reflectance, s.reflectance)       # values unchanged
        assert s.valid.all()                                                # input untouched
        assert "wavelength-range selection: 800-1200 nm" in out.operations[-1]

    @pytest.mark.parametrize("lo,hi", [(1200, 800), (900, 900), (np.nan, 1000)])
    def test_select_range_rejects_bad_range(self, lo, hi):
        with pytest.raises(ValueError):
            select_wavelength_range(synth(), lo, hi)

    def test_mask_channels_requires_reason_and_shape(self):
        s = synth()
        with pytest.raises(ValueError, match="reason"):
            mask_channels(s, np.zeros(s.n_channels, bool), "")
        with pytest.raises(ValueError, match="shape"):
            mask_channels(s, np.zeros(3, bool), "x")
        ex = np.zeros(s.n_channels, bool)
        ex[:5] = True
        out = mask_channels(s, ex, "detector edge")
        assert out.n_valid == s.n_channels - 5
        assert "detector edge" in out.operations[-1]

    def test_mask_invalid_channels_is_idempotent(self):
        s = Spectrum.from_arrays([400, 500, 600], [0.1, np.nan, 0.3])
        out = mask_invalid_channels(s)
        np.testing.assert_array_equal(out.valid, s.valid)
        assert "0 additional" in out.operations[-1]


# ---------------------------------------------------------------------------
# Normalisation
# ---------------------------------------------------------------------------

class TestNormalise:
    def test_max_and_mean(self):
        s = Spectrum.from_arrays([400, 500, 600], [0.2, 0.4, 0.6])
        np.testing.assert_allclose(normalise(s, "max").reflectance, [1 / 3, 2 / 3, 1.0])
        np.testing.assert_allclose(normalise(s, "mean").reflectance, [0.5, 1.0, 1.5])

    def test_scale_uses_valid_channels_only(self):
        s = Spectrum.from_arrays([400, 500, 600], [0.2, 0.4, 0.8])
        s = select_wavelength_range(s, 400, 500)            # 0.8 excluded
        out = normalise(s, "max")
        assert out.reflectance[1] == pytest.approx(1.0)
        assert out.valid.tolist() == [True, True, False]

    def test_does_not_mutate_input(self):
        s = synth()
        before = s.reflectance.copy()
        normalise(s)
        np.testing.assert_array_equal(s.reflectance, before)

    def test_invalid_scale_rejected(self):
        with pytest.raises(ValueError, match="finite positive"):
            normalise(Spectrum.from_arrays([400, 500], [0.0, 0.0]), "max")
        with pytest.raises(ValueError, match="unknown normalisation"):
            normalise(synth(), "median")
        with pytest.raises(ValueError, match="no valid channels"):
            normalise(Spectrum.from_arrays([400, 500], [np.nan, np.nan]))


# ---------------------------------------------------------------------------
# Continuum removal
# ---------------------------------------------------------------------------

class TestContinuumRemoval:
    def test_straight_line_becomes_one(self):
        s = Spectrum.from_arrays(WL, 0.2 + 0.0001 * WL)
        np.testing.assert_allclose(remove_continuum(s).reflectance, 1.0)

    def test_absorption_band_depth_recovered(self):
        s = synth(base=0.6, bands=((1500.0, 0.3, 50.0),), slope=0.2)
        out = remove_continuum(s)
        assert out.reflectance.max() == pytest.approx(1.0)
        i = int(np.argmin(out.reflectance))
        assert out.wavelength_nm[i] == pytest.approx(1500.0, abs=10.0)
        assert out.reflectance[0] == pytest.approx(1.0)       # endpoints on the hull
        assert out.reflectance[-1] == pytest.approx(1.0)
        assert (out.reflectance <= 1.0 + 1e-12).all()

    def test_removes_slope_but_not_band(self):
        flat = remove_continuum(synth(slope=0.0))
        sloped = remove_continuum(synth(slope=0.3))
        assert flat.reflectance.min() < 0.8 and sloped.reflectance.min() < 0.8

    def test_invalid_channels_untouched(self):
        r = (0.5 - band(WL, 1000, 0.2, 60)).copy()
        r[[10, 50]] = np.nan
        s = Spectrum.from_arrays(WL, r)
        out = remove_continuum(s)
        assert not out.valid[10] and not out.valid[50]
        assert np.isnan(out.reflectance[10])

    def test_needs_three_valid_channels(self):
        with pytest.raises(ValueError, match="at least 3"):
            remove_continuum(Spectrum.from_arrays([400, 500], [0.2, 0.3]))

    def test_non_positive_continuum_rejected(self):
        with pytest.raises(ValueError, match="not strictly positive"):
            remove_continuum(Spectrum.from_arrays([400, 500, 600], [-0.1, -0.05, -0.2]))


# ---------------------------------------------------------------------------
# Grid compatibility and explicit resampling
# ---------------------------------------------------------------------------

class TestGridCompatibility:
    def test_same_grid_ok(self):
        check_grid_compatibility(synth(), synth(name="b"))
        assert grids_compatible(synth(), synth())

    def test_different_length_rejected(self):
        other = synth(wl=np.linspace(400, 2500, 100), name="other")
        with pytest.raises(GridMismatchError, match="211 vs 100 channels") as exc:
            check_grid_compatibility(synth(), other)
        assert "resample_linear" in str(exc.value)

    def test_same_length_shifted_grid_rejected(self):
        other = synth(wl=WL + 1.0, name="shifted")
        with pytest.raises(GridMismatchError, match="channel 0"):
            check_grid_compatibility(synth(), other)

    def test_grid_mismatch_is_a_value_error(self):
        assert issubclass(GridMismatchError, ValueError)

    def test_bandpass_comparison(self):
        a = Spectrum.from_arrays(WL, np.full(WL.size, 0.5), fwhm_nm=np.full(WL.size, 10.0))
        b = Spectrum.from_arrays(WL, np.full(WL.size, 0.5), fwhm_nm=np.full(WL.size, 10.2))
        c = Spectrum.from_arrays(WL, np.full(WL.size, 0.5), fwhm_nm=np.full(WL.size, 20.0))
        assert bandpass_differs(a, b) is False
        assert bandpass_differs(a, c) is True
        assert bandpass_differs(a, synth()) is None


class TestResampleLinear:
    def test_identity_grid_reproduces_values(self):
        s = synth()
        out = resample_linear(s, WL)
        np.testing.assert_allclose(out.reflectance, s.reflectance)
        assert out.valid.all()

    def test_linear_spectrum_interpolated_exactly(self):
        s = Spectrum.from_arrays(WL, 0.1 + 0.0002 * WL)
        tgt = np.arange(405.0, 2495.0, 10.0)
        out = resample_linear(s, tgt)
        np.testing.assert_allclose(out.reflectance, 0.1 + 0.0002 * tgt)

    def test_no_extrapolation(self):
        s = synth()
        out = resample_linear(s, [300.0, 350.0, 1000.0, 2600.0])
        assert out.valid.tolist() == [False, False, True, False]
        assert np.isnan(out.reflectance[0])

    def test_never_bridges_an_invalid_channel(self):
        r = np.full(5, 0.5)
        r[2] = np.nan                                          # 600 nm invalid
        s = Spectrum.from_arrays([400, 500, 600, 700, 800], r)
        out = resample_linear(s, [450, 550, 650, 750])
        assert out.valid.tolist() == [True, False, False, True]

    def test_records_operation_warning_and_unknown_fwhm(self):
        s = Spectrum.from_arrays(WL, np.full(WL.size, 0.5), fwhm_nm=np.full(WL.size, 10.0))
        out = resample_linear(s, WL[::2] + 5.0, target_name="test grid")
        assert "explicit linear resampling onto test grid" in out.operations[-1]
        assert any("bandpass" in w for w in out.warnings)
        assert out.fwhm_nm is None
        assert np.isnan(out.original_reflectance).all()
        assert out.metadata["resampled_from"]["n_channels"] == WL.size
        assert s.n_channels == WL.size                         # input untouched

    def test_rejects_bad_target(self):
        with pytest.raises(ValueError):
            resample_linear(synth(), [500, 400])
        with pytest.raises(ValueError):
            resample_linear(synth(), [])
