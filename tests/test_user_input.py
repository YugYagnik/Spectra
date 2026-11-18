"""Tests for src.spectral.user_input (upload → Spectrum, units, grid plan)."""

from __future__ import annotations

import io

import numpy as np
import pandas as pd
import pytest

from src.data.loader import load_spectral_csv
from src.spectral.matching import MatchConfig, match
from src.spectral.preprocessing import resample_linear
from src.spectral.references import default_archive_path, load_catalogue_references
from src.spectral.spectrum import Spectrum
from src.spectral.user_input import (
    assess_units,
    plan_grid_alignment,
    prepare_upload,
)

HAS_ARCHIVE = default_archive_path().is_file()
needs_archive = pytest.mark.skipif(not HAS_ARCHIVE, reason="USGS archive not present")


def _df(wl, refl) -> pd.DataFrame:
    return pd.DataFrame({"wavelength_nm": np.asarray(wl, float),
                         "reflectance": np.asarray(refl, float)})


def _load(csv: str):
    return load_spectral_csv(io.StringIO(csv))


NM = np.linspace(400, 2500, 50)
FRAC = 0.2 + 0.3 * np.sin(NM / 300) ** 2


# -- unit assessment ----------------------------------------------------------------

class TestAssessUnits:
    def test_nanometres_fraction_unambiguous(self):
        a = assess_units(_df(NM, FRAC))
        assert (a.wavelength_unit, a.reflectance_scale) == ("nm", "fraction")
        assert not a.needs_user_choice
        assert "nanometres" in a.wavelength_reason

    def test_micrometres_need_confirmation(self):
        a = assess_units(_df(NM / 1000, FRAC))
        assert a.wavelength_unit is None          # never applied automatically
        assert "micrometres" in a.wavelength_reason
        assert a.needs_user_choice

    def test_percent_unambiguous(self):
        a = assess_units(_df(NM, FRAC * 100))
        assert a.reflectance_scale == "percent"

    @pytest.mark.parametrize("peak", [1.8, 3.0, 4.9])
    def test_ambiguous_reflectance_scale(self, peak):
        a = assess_units(_df(NM, np.linspace(0.1, peak, NM.size)))
        assert a.reflectance_scale is None
        assert "choose" in a.reflectance_reason

    def test_ambiguous_wavelength_range(self):
        a = assess_units(_df(np.linspace(50, 500, 20), np.full(20, 0.3)))
        assert a.wavelength_unit is None
        assert "not a typical range" in a.wavelength_reason

    def test_implausible_reflectance(self):
        a = assess_units(_df(NM, np.linspace(1, 5000, NM.size)))
        assert a.reflectance_scale is None
        assert "not plausible" in a.reflectance_reason

    def test_all_non_positive_reflectance(self):
        a = assess_units(_df(NM, np.zeros(NM.size)))
        assert a.reflectance_scale is None


# -- conversion -----------------------------------------------------------------------

class TestPrepareUpload:
    def test_nm_fraction_no_conversion(self):
        p = prepare_upload(_df(NM, FRAC), "nm", "fraction")
        assert p.ok and p.conversions == ()
        np.testing.assert_array_equal(p.spectrum.wavelength_nm, NM)
        np.testing.assert_array_equal(p.spectrum.reflectance, FRAC)
        assert p.spectrum.operations[0].startswith("no unit conversion")

    def test_micrometres_converted_and_recorded(self):
        df = _df(NM / 1000, FRAC)
        p = prepare_upload(df, "um", "fraction")
        assert p.ok
        np.testing.assert_allclose(p.spectrum.wavelength_nm, NM, rtol=1e-12)
        assert any("micrometres" in c for c in p.conversions)
        assert p.spectrum.metadata["input_wavelength_unit"] == "um"
        assert p.spectrum.operations[0].startswith("unit conversion: Wavelength")

    def test_percent_converted_and_recorded(self):
        p = prepare_upload(_df(NM, FRAC * 100), "nm", "percent")
        assert p.ok
        np.testing.assert_allclose(p.spectrum.reflectance, FRAC, rtol=1e-12)
        assert p.spectrum.metadata["input_reflectance_scale"] == "percent"
        assert any("percent" in c for c in p.conversions)

    def test_original_data_preserved(self):
        df = _df(NM / 1000, FRAC * 100)
        before = df.copy()
        p = prepare_upload(df, "um", "percent")
        pd.testing.assert_frame_equal(df, before)             # input not modified
        pd.testing.assert_frame_equal(p.original, before)     # kept as uploaded
        assert p.original is not df
        assert p.converted["wavelength_nm"].max() == pytest.approx(2500)

    def test_wrong_scale_choice_rejected(self):
        p = prepare_upload(_df(NM, FRAC * 100), "nm", "fraction")
        assert not p.ok and p.spectrum is None
        assert "reflectance scale" in p.errors[0]

    def test_wrong_wavelength_choice_rejected(self):
        p = prepare_upload(_df(NM, FRAC), "um", "fraction")    # 400 µm .. 2500 µm
        assert not p.ok
        assert "wavelength unit" in p.errors[0]

    def test_override_of_detected_unit_warns(self):
        df = _df(NM, FRAC)
        p = prepare_upload(df, "nm", "percent", assessment=assess_units(df))
        assert p.ok
        assert any("suggested" in w for w in p.warnings)

    def test_duplicate_wavelengths_rejected(self):
        res = _load("wavelength_nm,reflectance\n400,0.1\n500,0.2\n500,0.25\n600,0.3\n")
        assert res.data is not None                           # loader only warns
        p = prepare_upload(res.data, "nm", "fraction")
        assert not p.ok
        assert "more than once" in p.errors[0] and "500" in p.errors[0]
        assert len(p.original) == 4                           # nothing dropped

    @pytest.mark.parametrize("bad", ["inf", "-inf"])
    def test_non_finite_values_rejected(self, bad):
        res = _load(f"wavelength_nm,reflectance\n400,0.1\n500,{bad}\n600,0.3\n")
        p = prepare_upload(res.data, "nm", "fraction")
        assert not p.ok and "infinite" in p.errors[0]

    def test_infinite_wavelength_rejected(self):
        res = _load("wavelength_nm,reflectance\n400,0.1\ninf,0.2\n")
        p = prepare_upload(res.data, "nm", "fraction")
        assert not p.ok and "wavelength" in p.errors[0]

    def test_sentinel_rejected(self):
        p = prepare_upload(_df([400, 500, 600], [0.1, -1.23e34, 0.3]), "nm", "fraction")
        assert not p.ok
        assert any("deleted-channel" in e for e in p.errors)

    def test_negative_wavelength_rejected(self):
        p = prepare_upload(_df([-5, 400, 500], [0.1, 0.2, 0.3]), "nm", "fraction")
        assert not p.ok and "greater than zero" in p.errors[0]

    def test_small_negative_reflectance_kept_with_warning(self):
        refl = FRAC.copy()
        refl[3] = -0.02
        p = prepare_upload(_df(NM, refl), "nm", "fraction")
        assert p.ok
        assert p.spectrum.reflectance[3] == -0.02           # not clipped
        assert any("negative" in w for w in p.warnings)

    def test_invalid_choice_is_a_programming_error(self):
        with pytest.raises(ValueError):
            prepare_upload(_df(NM, FRAC), "angstrom", "fraction")


class TestLoaderEdgeCases:
    """The loader's existing behaviour that the upload workflow depends on."""

    def test_header_only_file(self):
        res = _load("wavelength_nm,reflectance\n")
        assert res.data is None and "no data rows" in res.validation.errors[0]

    def test_zero_byte_file(self):
        res = _load("")
        assert res.data is None and "Could not parse CSV" in res.validation.errors[0]

    def test_malformed_csv(self):
        res = load_spectral_csv(io.StringIO('wavelength_nm,reflectance\n"400,0.1\n'))
        assert res.data is None and res.validation.errors

    def test_missing_column(self):
        res = _load("wavelength,reflectance\n400,0.1\n")
        assert res.data is None and "Missing required column" in res.validation.errors[0]

    def test_non_numeric(self):
        res = _load("wavelength_nm,reflectance\n400,abc\n")
        assert res.data is None and "non-numeric" in res.validation.errors[0]

    def test_unsorted_is_sorted_with_warning(self):
        res = _load("wavelength_nm,reflectance\n600,0.3\n400,0.1\n500,0.2\n")
        assert list(res.data["wavelength_nm"]) == [400, 500, 600]
        assert any("ascending" in w for w in res.validation.warnings)
        assert prepare_upload(res.data, "nm", "fraction").ok


# -- grid plan --------------------------------------------------------------------------

def _grid_ref(wl) -> Spectrum:
    return Spectrum.from_arrays(wl, np.full(len(wl), 0.4), name="ref")


class TestGridPlan:
    REF_WL = np.linspace(300, 2600, 200)

    def test_same_grid_needs_no_resampling(self):
        u = Spectrum.from_arrays(self.REF_WL, np.full(200, 0.3))
        plan = plan_grid_alignment(u, _grid_ref(self.REF_WL), min_measured_points=30,
                                   target_name="t")
        assert not plan.needs_resampling and plan.blocking_reason is None

    def test_different_grid_described(self):
        u = Spectrum.from_arrays(NM, FRAC)
        plan = plan_grid_alignment(u, _grid_ref(self.REF_WL), min_measured_points=30,
                                   target_name="t")
        assert plan.needs_resampling and plan.blocking_reason is None
        assert plan.input_n_points == 50
        assert plan.target_channels_in_range == int(((self.REF_WL >= 400) & (self.REF_WL <= 2500)).sum())
        assert plan.interpolated_per_measured > 1

    def test_too_few_points_blocks(self):
        u = Spectrum.from_arrays([400, 500, 600, 700], [0.1, 0.2, 0.15, 0.3])
        plan = plan_grid_alignment(u, _grid_ref(self.REF_WL), min_measured_points=30,
                                   target_name="t")
        assert plan.blocking_reason and "interpolated rather than measured" in plan.blocking_reason

    def test_no_overlap_blocks(self):
        u = Spectrum.from_arrays(np.linspace(5000, 9000, 40), np.full(40, 0.3))
        plan = plan_grid_alignment(u, _grid_ref(self.REF_WL), min_measured_points=30,
                                   target_name="t")
        assert plan.blocking_reason and "does not overlap" in plan.blocking_reason


# -- end to end with the real archive ---------------------------------------------------

@pytest.fixture(scope="module")
def references():
    return load_catalogue_references()


def kaolinite_csv(refs, *, micrometres=False, percent=False) -> str:
    """A kaolinite-like upload on a regular 5 nm grid (not the reference grid)."""
    ref = next(r for r in refs if r.metadata["catalogue_key"] == "kaolinite_kga1")
    wl = np.arange(400.0, 2500.0 + 1e-9, 5.0)
    refl = 0.8 * np.interp(wl, ref.wavelength_nm[ref.valid], ref.reflectance[ref.valid])
    out_wl = wl / 1000 if micrometres else wl
    out_rf = refl * 100 if percent else refl
    return pd.DataFrame({"wavelength_nm": out_wl, "reflectance": out_rf}).to_csv(index=False)


@needs_archive
class TestEndToEnd:
    @pytest.mark.parametrize("micrometres,percent", [(False, False), (True, True)])
    def test_upload_to_ranked_candidates(self, references, micrometres, percent):
        res = _load(kaolinite_csv(references, micrometres=micrometres, percent=percent))
        a = assess_units(res.data)
        if micrometres:
            assert a.wavelength_unit is None                  # user must confirm µm
        p = prepare_upload(res.data, "um" if micrometres else "nm",
                           "percent" if percent else "fraction", assessment=a)
        assert p.ok
        target = references[0]
        plan = plan_grid_alignment(p.spectrum, target, min_measured_points=30, target_name="Beckman")
        assert plan.needs_resampling and plan.blocking_reason is None
        unknown = resample_linear(p.spectrum, target.wavelength_nm, target_name="Beckman")
        report = match(unknown, references, MatchConfig(method="sam"))
        assert report.status == "candidates_ranked"
        assert report.best.catalogue_key == "kaolinite_kga1"
        assert all(c.resolution_status == "resampled_without_convolution" for c in report.candidates)
        assert all(any("interpolated" in w for w in c.warnings) for c in report.candidates)

    def test_without_resampling_every_reference_is_excluded(self, references):
        res = _load(kaolinite_csv(references))
        p = prepare_upload(res.data, "nm", "fraction")
        report = match(p.spectrum, references, MatchConfig())
        assert report.status == "no_valid_comparison"
        assert {e.error_type for e in report.excluded} == {"GridMismatchError"}
