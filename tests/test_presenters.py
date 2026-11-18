"""Tests for src.ui.presenters (pure formatting of match results; no archive needed)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from src.spectral.matching import MatchConfig, match
from src.spectral.spectrum import Spectrum
from src.spectral.user_input import plan_grid_alignment, prepare_upload
from src.ui import presenters

WL = np.linspace(400, 2400, 120)


def _ref(name, depth, key, wl=WL):
    refl = 0.6 - depth * np.exp(-((wl - 1400) / 60) ** 2)
    return Spectrum.from_arrays(wl, refl, name=name, metadata={
        "mineral_name": name.title(), "catalogue_key": key, "sample_id": f"S-{key}",
        "limitations": ("Laboratory sample.",),
    })


@pytest.fixture(scope="module")
def reports():
    unknown = _ref("unknown", 0.2, None)
    refs = [_ref("alpha", 0.2, "a"), _ref("beta", 0.05, "b"),
            _ref("offgrid", 0.2, "c", wl=WL + 1.0)]
    return {m: match(unknown, refs, MatchConfig(method=m)) for m in ("sam", "rmse")}


class TestCandidatesTable:
    def test_columns_and_ranking(self, reports):
        df = presenters.candidates_table(reports["sam"])
        assert list(df.columns) == [
            "Rank", "Mineral", "Reference spectrum", "Sample ID", "Method", "Score",
            "Score units", "Angle (degrees)", "Channels compared",
            "Wavelengths compared (nm)", "Gap to next",
        ]
        assert list(df["Rank"]) == [1, 2]
        assert list(df["Mineral"]) == ["Alpha", "Beta"]
        assert set(df["Score units"]) == {"radians"}
        assert set(df["Channels compared"]) == {120}
        assert df["Wavelengths compared (nm)"][0] == "400.0 – 2400.0"
        assert df["Gap to next"].iloc[-1] == ""

    def test_rmse_units_and_no_angle(self, reports):
        df = presenters.candidates_table(reports["rmse"])
        assert "Angle (degrees)" not in df.columns
        assert set(df["Score units"]) == {"reflectance (after preprocessing)"}

    def test_no_probability_wording(self, reports):
        df = presenters.candidates_table(reports["sam"])
        text = " ".join(df.columns).lower()
        assert "probab" not in text and "confidence" not in text and "%" not in text

    def test_empty_report(self):
        report = match(_ref("u", 0.1, None), [_ref("x", 0.1, "x", wl=WL + 1)], MatchConfig())
        assert presenters.candidates_table(report).empty


class TestOtherPresenters:
    def test_exclusions_show_reason(self, reports):
        df = presenters.exclusions_table(reports["sam"])
        assert list(df["Reference spectrum"]) == ["offgrid"]
        assert "different wavelength grids" in df["Reason"][0]

    def test_unique_warnings_deduplicated(self, reports):
        warns = presenters.unique_warnings(reports["sam"])
        assert len(warns) == len(set(warns)) > 0
        assert any("FWHM" in w for w in warns)

    def test_interpretation_notes(self, reports):
        notes = " ".join(presenters.interpretation_notes(reports["sam"], 8))
        assert "Lower scores mean a closer" in notes and "radians" in notes
        assert "not probabilities" in notes
        assert "not a confirmed mineral identification" in notes
        assert "Only 8 laboratory reference spectra" in notes

    @pytest.mark.parametrize("key", ["sam", "rmse"])
    def test_method_explanation(self, key):
        text = presenters.method_explanation(key)
        assert "0 means" in text

    def test_config_summary(self):
        lines = presenters.config_summary(MatchConfig(method="rmse", wavelength_range_nm=(500, 2000),
                                                      continuum_removal=True, normalisation="max"))
        assert lines == ["Method: Root mean square error (RMSE)", "Wavelength range: 500 to 2000 nm",
                         "Continuum removal: yes", "Normalisation: max"]

    def test_grid_plan_summary_mentions_sparse_data(self):
        u = Spectrum.from_arrays(np.linspace(400, 2400, 40), np.full(40, 0.3))
        plan = plan_grid_alignment(u, _ref("r", 0.1, "r"), min_measured_points=30, target_name="grid")
        text = " ".join(presenters.grid_plan_summary(plan))
        assert "40 measured points" in text and "linear interpolation" in text
        assert "sparser than the reference grid" in text

    def test_resampling_limitations_cover_requirements(self):
        text = " ".join(presenters.RESAMPLING_LIMITATIONS)
        assert "No extrapolation" in text and "not an instrument-response" in text

    def test_export_payload_is_strict_json(self, reports):
        df = pd.DataFrame({"wavelength_nm": WL / 1000, "reflectance": np.full(WL.size, 30.0)})
        upload = prepare_upload(df, "um", "percent")
        payload = presenters.export_payload(reports["sam"], upload, resampled=True,
                                            file_name="x.csv", content_sha256="abc")
        decoded = json.loads(json.dumps(payload, allow_nan=False))
        assert decoded["input"]["wavelength_unit_as_uploaded"] == "um"
        assert len(decoded["input"]["conversions"]) == 2
        assert decoded["input"]["resampled_onto_reference_grid"] is True
        assert decoded["report"]["candidates"][0]["rank"] == 1
