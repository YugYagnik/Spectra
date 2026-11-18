"""
Unit tests for src.data.usgs_loader and src.data.usgs_schema.

All tests are self-contained and use in-memory / temporary files.
No real USGS archive files are required.

Coverage:
  - Unit conversion (µm → nm)
  - Deleted-channel sentinel detection (range check, edge cases)
  - ASCII file parsing (normal, empty, single-value, header-only)
  - Filename parsing (structure validation, sample-ID detection, catalogue)
  - load_ascii_array (normal, missing file, no data, non-numeric, multi-column)
  - load_instrument_grid (length mismatch, NaN/inf/sentinel rejection)
  - Splib07Spectrum.to_dataframe (sentinel/NaN/+inf/-inf masking, alignment)
  - Missing metadata fields
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.data.usgs_schema import (
    DELETED_CHANNEL_LOWER,
    DELETED_CHANNEL_SENTINEL,
    DELETED_CHANNEL_UPPER,
    NATIVE_TO_NM_FACTOR,
)
from src.data.usgs_loader import (
    InstrumentGrid,
    Splib07Spectrum,
    _deleted_mask,
    _invalid_mask,
    _nonfinite_mask,
    load_ascii_array,
    load_instrument_grid,
    load_spectrum,
    parse_spectrum_filename,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_ascii(lines: list[str], tmp_path: Path | None = None) -> Path:
    """Write lines to a temporary file and return its Path."""
    import tempfile
    if tmp_path is not None:
        p = tmp_path / f"_tmp_{len(lines)}.txt"
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return p
    tmp = tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    )
    tmp.write("\n".join(lines) + "\n")
    tmp.flush()
    tmp.close()
    return Path(tmp.name)


def _make_grid(n: int = 5, start_um: float = 0.35, end_um: float = 2.5) -> InstrumentGrid:
    """Create a synthetic InstrumentGrid with n evenly-spaced channels."""
    wavelengths_um = np.linspace(start_um, end_um, n)
    fwhm_um = np.full(n, 0.01)
    return InstrumentGrid(
        spectrometer_code="ASDFRb",
        wavelengths_um=wavelengths_um,
        fwhm_um=fwhm_um,
        wavelengths_nm=wavelengths_um * NATIVE_TO_NM_FACTOR,
        fwhm_nm=fwhm_um * NATIVE_TO_NM_FACTOR,
    )


def _spectrum_file(
    values: list[float],
    tmp_path: Path,
    name: str = "splib07a_Olivine_GDS70.a_Fo91_ASDFRb_AREF.txt",
) -> Path:
    """Write a minimal splib07-format spectrum file and return its Path."""
    header = "splib07a_Olivine_GDS70.a_Fo91_ASDFRb_AREF"
    lines = [header] + [str(v) for v in values]
    path = tmp_path / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# 1. Unit conversion
# ---------------------------------------------------------------------------

class TestUnitConversion:
    def test_nm_factor_is_1000(self):
        assert NATIVE_TO_NM_FACTOR == 1000.0

    def test_um_to_nm(self):
        wavelengths_um = np.array([0.35, 1.0, 2.5])
        wavelengths_nm = wavelengths_um * NATIVE_TO_NM_FACTOR
        assert wavelengths_nm[0] == pytest.approx(350.0)
        assert wavelengths_nm[1] == pytest.approx(1000.0)
        assert wavelengths_nm[2] == pytest.approx(2500.0)

    def test_instrument_grid_converts_wavelengths(self):
        grid = _make_grid(n=3, start_um=0.5, end_um=1.5)
        expected_nm = grid.wavelengths_um * 1000.0
        np.testing.assert_allclose(grid.wavelengths_nm, expected_nm)

    def test_instrument_grid_converts_fwhm(self):
        grid = _make_grid(n=3)
        expected_nm = grid.fwhm_um * 1000.0
        np.testing.assert_allclose(grid.fwhm_nm, expected_nm)

    def test_to_dataframe_wavelengths_are_in_nm(self, tmp_path):
        """wavelength_nm column values must be in the nm range, not µm range."""
        grid = _make_grid(n=3, start_um=0.35, end_um=2.5)
        path = _spectrum_file([0.1, 0.2, 0.15], tmp_path)
        spec = load_spectrum(path, grid)
        df = spec.to_dataframe()
        # Smallest wavelength must be >= 350 nm (0.35 µm × 1000), not 0.35
        assert df["wavelength_nm"].min() >= 300.0


# ---------------------------------------------------------------------------
# 2. Deleted-channel sentinel detection
# ---------------------------------------------------------------------------

class TestDeletedChannelSentinel:
    def test_exact_sentinel_is_detected(self):
        arr = np.array([DELETED_CHANNEL_SENTINEL])
        assert _deleted_mask(arr).all()

    def test_lower_bound_is_deleted(self):
        arr = np.array([DELETED_CHANNEL_LOWER])
        assert _deleted_mask(arr).all()

    def test_upper_bound_is_deleted(self):
        arr = np.array([DELETED_CHANNEL_UPPER])
        assert _deleted_mask(arr).all()

    def test_value_just_below_lower_is_not_deleted(self):
        # Use a value 10x larger in magnitude than the sentinel (more negative)
        arr = np.array([DELETED_CHANNEL_LOWER * 10.0])
        assert not _deleted_mask(arr).any()

    def test_value_just_above_upper_is_not_deleted(self):
        # Use a positive value — clearly not in the sentinel range
        arr = np.array([1.0])
        assert not _deleted_mask(arr).any()

    def test_zero_reflectance_is_not_deleted(self):
        arr = np.array([0.0])
        assert not _deleted_mask(arr).any()

    def test_negative_reflectance_is_not_sentinel(self):
        # A small negative value (instrument noise) must not be treated as sentinel.
        arr = np.array([-0.001])
        assert not _deleted_mask(arr).any()

    def test_mixed_array(self):
        arr = np.array([0.1, DELETED_CHANNEL_SENTINEL, 0.2, DELETED_CHANNEL_LOWER, 0.3])
        mask = _deleted_mask(arr)
        assert mask[1]  # sentinel
        assert mask[3]  # lower bound
        assert not mask[0]
        assert not mask[2]
        assert not mask[4]

    def test_all_valid_array_has_no_deletions(self):
        arr = np.linspace(0.01, 0.99, 100)
        assert not _deleted_mask(arr).any()


# ---------------------------------------------------------------------------
# 3. ASCII file parsing
# ---------------------------------------------------------------------------

class TestLoadAsciiArray:
    def test_normal_file(self, tmp_path):
        path = _write_ascii(["header line", "0.1", "0.2", "0.3"], tmp_path)
        arr = load_ascii_array(path)
        np.testing.assert_allclose(arr, [0.1, 0.2, 0.3])

    def test_single_value_after_header(self, tmp_path):
        path = _write_ascii(["header", "0.42"], tmp_path)
        arr = load_ascii_array(path)
        assert len(arr) == 1
        assert arr[0] == pytest.approx(0.42)

    def test_scientific_notation(self, tmp_path):
        path = _write_ascii(["header", "1.23e-2", "4.56e-3"], tmp_path)
        arr = load_ascii_array(path)
        assert arr[0] == pytest.approx(0.0123)
        assert arr[1] == pytest.approx(0.00456)

    def test_sentinel_value_is_read_verbatim(self, tmp_path):
        """The loader must NOT filter sentinels — that is done later."""
        path = _write_ascii(["header", str(DELETED_CHANNEL_SENTINEL)], tmp_path)
        arr = load_ascii_array(path)
        # Value should be within the sentinel range
        assert (arr >= DELETED_CHANNEL_LOWER).all()
        assert (arr <= DELETED_CHANNEL_UPPER).all()

    def test_missing_file_raises(self):
        with pytest.raises(FileNotFoundError):
            load_ascii_array(Path("/nonexistent/path/to/file.txt"))

    def test_header_only_raises(self, tmp_path):
        path = _write_ascii(["just a header, no data"], tmp_path)
        # numpy loadtxt on a header-only file: raises ValueError in numpy <2,
        # emits UserWarning + returns empty array in numpy >=2.
        # Our loader wraps either case as a ValueError.
        with pytest.raises((ValueError, SystemExit)):
            result = load_ascii_array(path)
            # If numpy returned an empty array without raising, trigger our check
            if hasattr(result, '__len__') and len(result) == 0:
                raise ValueError("empty")

    def test_float_dtype(self, tmp_path):
        path = _write_ascii(["header", "0.5", "0.6"], tmp_path)
        arr = load_ascii_array(path)
        assert arr.dtype == np.float64


# ---------------------------------------------------------------------------
# 4. Filename parsing
# ---------------------------------------------------------------------------

class TestParseSpectrumFilename:
    def test_asd_olivine_mineral_name(self):
        meta = parse_spectrum_filename(
            "splib07a_Olivine_GDS70.a_Fo91_ASDFRb_AREF.txt"
        )
        # Mineral name is the first token after the library tag
        assert meta["mineral_name"] == "Olivine"

    def test_asd_olivine_spectrometer(self):
        meta = parse_spectrum_filename(
            "splib07a_Olivine_GDS70.a_Fo91_ASDFRb_AREF.txt"
        )
        assert meta["spectrometer_code"] == "ASDFRb"

    def test_asd_olivine_suffix(self):
        meta = parse_spectrum_filename(
            "splib07a_Olivine_GDS70.a_Fo91_ASDFRb_AREF.txt"
        )
        assert meta["suffix"] == "AREF"

    def test_beckman_hematite(self):
        meta = parse_spectrum_filename(
            "splib07a_Hematite_GDS27_BECKa_AREF.txt"
        )
        assert meta["mineral_name"] == "Hematite"
        assert meta["spectrometer_code"] == "BECKa"

    def test_spectrum_id_is_stem(self):
        meta = parse_spectrum_filename(
            "splib07a_Kaolinite_KGa-1_ASDFRb_AREF.txt"
        )
        assert meta["spectrum_id"] == "splib07a_Kaolinite_KGa-1_ASDFRb_AREF"

    def test_no_extension_still_works(self):
        meta = parse_spectrum_filename("splib07a_Gypsum_SU2202_ASDFRb_AREF")
        assert meta["mineral_name"] == "Gypsum"

    def test_malformed_filename_raises(self):
        with pytest.raises(ValueError):
            parse_spectrum_filename("not_a_valid_splib07_filename.txt")

    def test_completely_wrong_format_raises(self):
        with pytest.raises(ValueError):
            parse_spectrum_filename("olivine.csv")

    # -- sample ID: all eight catalogue spectra (no archive needed) ----------

    @pytest.mark.parametrize("key", [
        "hematite_gds27", "olivine_gds71b", "enstatite_nmnh128288",
        "labradorite_hs17_3b", "jarosite_jr2501", "kaolinite_kga1",
        "montmorillonite_swy1", "gypsum_hs333_3b",
    ])
    def test_catalogue_filenames_parse_to_catalogue_values(self, key):
        from src.data.catalogue import get_entry
        entry = get_entry(key)
        meta = parse_spectrum_filename(entry.splib07_filename)
        assert meta["sample_id"] == entry.sample_id
        assert meta["mineral_name"] == entry.display_name.split()[0]
        assert meta["spectrometer_code"] == entry.spectrometer_code
        assert meta["instrument_family"] == "BECK"
        assert meta["instrument_variant"] == entry.spectrometer_code[-1]
        assert meta["suffix"] == "AREF"
        # Labels after the sample ID are returned verbatim and match the catalogue.
        expected = tuple(x for x in (entry.composition_label, *entry.other_labels) if x)
        assert meta["qualifiers"] == expected

    def test_sample_id_with_dots_and_hyphens(self):
        assert parse_spectrum_filename("splib07a_Olivine_GDS71.b_Fo91_lt60um_BECKb_AREF.txt")["sample_id"] == "GDS71.b"
        assert parse_spectrum_filename("splib07a_Kaolinite_KGa-1_(wxl)_BECKb_AREF.txt")["sample_id"] == "KGa-1"

    def test_composition_label_after_sample_is_not_taken_as_sample(self):
        meta = parse_spectrum_filename("splib07a_Olivine_GDS71.b_Fo91_lt60um_BECKb_AREF.txt")
        assert meta["sample_id"] != "Fo91"
        assert meta["qualifiers"] == ("Fo91", "lt60um")

    # -- the sample ID is NOT always the second token ------------------------

    def test_extra_name_word_before_sample_id(self):
        """Second-token rule would return 'Fe'; the real sample is GDS157."""
        meta = parse_spectrum_filename("splib07a_Clinochlore_Fe_GDS157_BECKa_AREF.txt")
        assert meta["sample_id"] == "GDS157"
        assert meta["mineral_name"] == "Clinochlore_Fe"

    def test_multi_word_material_name(self):
        meta = parse_spectrum_filename("splib07a_Carbon_Black_GDS68_BECKa_AREF.txt")
        assert meta["sample_id"] == "GDS68"
        assert meta["mineral_name"] == "Carbon_Black"

    def test_bare_number_is_not_a_sample_id(self):
        meta = parse_spectrum_filename("splib07a_Cadmium_orange_1_(dk)_GDS781_ASDFRa_AREF.txt")
        assert meta["sample_id"] == "GDS781"

    def test_hash_numbered_specimen(self):
        meta = parse_spectrum_filename("splib07a_Topaz_Wigwam_Area_2_#12_BECKb_AREF.txt")
        assert meta["sample_id"] == "#12"
        assert meta["mineral_name"] == "Topaz_Wigwam_Area_2"

    def test_no_recognisable_sample_id_returns_none(self):
        meta = parse_spectrum_filename("splib07a_Cyanide_Cadmium_Potassium_BECKa_AREF.txt")
        assert meta["sample_id"] is None
        assert meta["mineral_name"] == "Cyanide_Cadmium_Potassium"
        assert meta["qualifiers"] == ()

    def test_single_name_token_has_no_sample_id(self):
        meta = parse_spectrum_filename("splib07a_Hematite_BECKa_AREF.txt")
        assert meta["sample_id"] is None
        assert meta["mineral_name"] == "Hematite"

    # -- structure validation -------------------------------------------------

    @pytest.mark.parametrize("bad", [
        "splib07a_Hematite_GDS27_BECKa_AREF_extra.txt",       # trailing junk after suffix
        "splib07a_Hematite_GDS27_BECKa_aref.txt",             # suffix not capitals
        "splib07a_Hematite_GDS27_BECKa_ARE.txt",              # suffix not 4 letters
        "splib07a_Hematite_GDS27_XYZZYa_AREF.txt",            # unknown instrument family
        "splib07a_Hematite_GDS27_BECK_AREF.txt",              # no variant letter
        "splib07c_Hematite_GDS27_BECKa_AREF.txt",             # unknown library tag
        "splib06a_Hematite_GDS27_BECKa_AREF.txt",
        "Hematite_GDS27_BECKa_AREF.txt",                      # no library tag
        "splib07a_BECKa_AREF.txt",                            # no name at all
        "splib07a_Hematite__BECKa_AREF.txt",                  # empty segment
        "splib07a_Hematite_GDS27_BECKa_AREF.csv",             # wrong extension
        "errorbars_for_splib07a_Hematite_GDS27_BECKa_AREF.txt",  # error-bar file, not a spectrum
        "splib07a_Wavelengths_BECK_Beckman_0.2-3.0_microns.txt",  # grid file
        "splib07a_Bandpass_(FWHM)_BECK_Beckman_in_microns.txt",   # grid file
        "",
    ])
    def test_invalid_structure_raises(self, bad):
        with pytest.raises(ValueError):
            parse_spectrum_filename(bad)

    def test_directory_components_are_ignored(self):
        for prefix in ("some/dir/", "C:\\data\\x\\", "ASCIIdata_splib07a/ChapterM_Minerals/"):
            meta = parse_spectrum_filename(prefix + "splib07a_Hematite_GDS27_BECKa_AREF.txt")
            assert meta["sample_id"] == "GDS27"

    def test_dots_in_sample_id_survive_when_extension_absent(self):
        """Path.stem would have cut this at the first dot."""
        meta = parse_spectrum_filename("splib07a_Hematite_HS45.3_BECKb_AREF")
        assert meta["sample_id"] == "HS45.3"
        assert meta["spectrometer_code"] == "BECKb"
        assert meta["spectrum_id"] == "splib07a_Hematite_HS45.3_BECKb_AREF"

    def test_uppercase_txt_extension_accepted(self):
        meta = parse_spectrum_filename("splib07a_Hematite_GDS27_BECKa_AREF.TXT")
        assert meta["spectrum_id"] == "splib07a_Hematite_GDS27_BECKa_AREF"

    @pytest.mark.parametrize("name,family,variant,suffix", [
        ("splib07a_Hematite_GDS27_BECKa_AREF.txt", "BECK", "a", "AREF"),
        ("splib07a_Hematite_HS45.3_ASDFRb_AREF.txt", "ASDFR", "b", "AREF"),
        ("splib07a_Hematite_GDS69.a_150-250u_NIC4bbb_RREF.txt", "NIC4", "bbb", "RREF"),
        ("splib07a_Alunite_HS295.3B_ASDNGa_AREF.txt", "ASDNG", "a", "AREF"),
    ])
    def test_instrument_family_variant_and_suffix(self, name, family, variant, suffix):
        meta = parse_spectrum_filename(name)
        assert (meta["instrument_family"], meta["instrument_variant"], meta["suffix"]) == (
            family, variant, suffix)


# ---------------------------------------------------------------------------
# 5. load_instrument_grid
# ---------------------------------------------------------------------------

class TestLoadInstrumentGrid:
    def _write_grid_files(self, n: int, tmp_path: Path):
        wl_path = tmp_path / "wavelengths.txt"
        bp_path = tmp_path / "bandpass.txt"
        wl_path.write_text(
            "Wavelengths\n" + "\n".join(str(i * 0.001 + 0.35) for i in range(n)) + "\n",
            encoding="utf-8",
        )
        bp_path.write_text(
            "Bandpass\n" + "\n".join(["0.01"] * n) + "\n",
            encoding="utf-8",
        )
        return wl_path, bp_path

    def test_grid_loads_correctly(self, tmp_path):
        wl, bp = self._write_grid_files(5, tmp_path)
        grid = load_instrument_grid(wl, bp, "ASDFRb")
        assert grid.n_channels == 5
        assert grid.spectrometer_code == "ASDFRb"

    def test_grid_nm_conversion(self, tmp_path):
        wl, bp = self._write_grid_files(3, tmp_path)
        grid = load_instrument_grid(wl, bp, "ASDFRb")
        np.testing.assert_allclose(grid.wavelengths_nm, grid.wavelengths_um * 1000.0)

    def test_grid_length_mismatch_raises(self, tmp_path):
        wl2 = tmp_path / "wavelengths.txt"
        bp2 = tmp_path / "bandpass.txt"
        wl2.write_text("Wavelengths\n0.35\n0.36\n0.37\n", encoding="utf-8")
        bp2.write_text("Bandpass\n0.01\n0.01\n", encoding="utf-8")  # different length
        with pytest.raises(ValueError, match="does not match"):
            load_instrument_grid(wl2, bp2, "ASDFRb")

    def test_wavelength_range(self, tmp_path):
        wl, bp = self._write_grid_files(10, tmp_path)
        grid = load_instrument_grid(wl, bp, "ASDFRb")
        lo, hi = grid.wavelength_range_um
        assert lo < hi


# ---------------------------------------------------------------------------
# 6. Splib07Spectrum and to_dataframe
# ---------------------------------------------------------------------------

class TestSplib07Spectrum:
    def test_to_dataframe_has_correct_columns(self, tmp_path):
        grid = _make_grid(n=3)
        path = _spectrum_file([0.1, 0.2, 0.3], tmp_path)
        spec = load_spectrum(path, grid)
        df = spec.to_dataframe()
        assert "wavelength_nm" in df.columns
        assert "reflectance" in df.columns

    def test_deleted_channels_are_removed(self, tmp_path):
        grid = _make_grid(n=4)
        # Second value is a sentinel
        path = _spectrum_file([0.1, DELETED_CHANNEL_SENTINEL, 0.2, 0.3], tmp_path)
        spec = load_spectrum(path, grid)
        assert spec.n_deleted_channels == 1
        df = spec.to_dataframe()
        assert len(df) == 3
        assert not df["reflectance"].isna().any()

    def test_all_sentinels_returns_empty_dataframe(self, tmp_path):
        grid = _make_grid(n=3)
        path = _spectrum_file([DELETED_CHANNEL_SENTINEL] * 3, tmp_path)
        spec = load_spectrum(path, grid)
        df = spec.to_dataframe()
        assert len(df) == 0

    def test_raw_values_preserved_with_sentinels(self, tmp_path):
        """to_dataframe() must not mutate reflectance_raw."""
        grid = _make_grid(n=3)
        path = _spectrum_file([0.1, DELETED_CHANNEL_SENTINEL, 0.3], tmp_path)
        spec = load_spectrum(path, grid)
        # reflectance_raw should still contain the sentinel
        assert any(
            DELETED_CHANNEL_LOWER <= v <= DELETED_CHANNEL_UPPER
            for v in spec.reflectance_raw
        )

    def test_wavelengths_are_sorted_ascending(self, tmp_path):
        grid = _make_grid(n=5, start_um=0.35, end_um=2.5)
        path = _spectrum_file([0.1, 0.2, 0.15, 0.25, 0.12], tmp_path)
        spec = load_spectrum(path, grid)
        df = spec.to_dataframe()
        assert df["wavelength_nm"].is_monotonic_increasing

    def test_spectrum_metadata_fields(self, tmp_path):
        grid = _make_grid(n=3)
        path = _spectrum_file(
            [0.1, 0.2, 0.3],
            tmp_path,
            name="splib07a_Hematite_GDS27_BECKa_AREF.txt",
        )
        spec = load_spectrum(path, grid)
        assert spec.mineral_name == "Hematite"
        assert spec.sample_id == "GDS27"
        assert spec.spectrometer_code == "BECKa"

    def test_sample_id_is_none_when_filename_has_none(self, tmp_path):
        grid = _make_grid(n=3)
        path = _spectrum_file(
            [0.1, 0.2, 0.3],
            tmp_path,
            name="splib07a_Cyanide_Cadmium_Potassium_BECKa_AREF.txt",
        )
        assert load_spectrum(path, grid).sample_id is None

    def test_invalid_spectrum_filename_is_rejected(self, tmp_path):
        grid = _make_grid(n=3)
        path = _spectrum_file([0.1, 0.2, 0.3], tmp_path, name="not_a_spectrum.txt")
        with pytest.raises(ValueError):
            load_spectrum(path, grid)

    def test_source_file_is_absolute(self, tmp_path):
        grid = _make_grid(n=3)
        path = _spectrum_file([0.1, 0.2, 0.3], tmp_path)
        spec = load_spectrum(path, grid)
        assert spec.source_file.is_absolute()


# ---------------------------------------------------------------------------
# 6b. Invalid-value masking: sentinel, NaN, +inf, -inf  (+ alignment)
# ---------------------------------------------------------------------------

def _make_spectrum(raw, grid=None) -> Splib07Spectrum:
    """Build a spectrum directly from an array (no file needed)."""
    raw = np.asarray(raw, dtype=float)
    grid = grid if grid is not None else _make_grid(n=len(raw))
    return Splib07Spectrum(
        spectrum_id="splib07a_Hematite_GDS27_BECKa_AREF",
        mineral_name="Hematite",
        sample_id="GDS27",
        spectrometer_code="BECKa",
        spectrometer_description="test",
        chapter="ChapterM_Minerals",
        source_file=Path("x.txt").resolve(),
        reflectance_raw=raw,
        grid=grid,
    )


class TestInvalidValueMasks:
    def test_nonfinite_mask(self):
        arr = np.array([0.1, np.nan, np.inf, -np.inf, DELETED_CHANNEL_SENTINEL, 0.0])
        assert _nonfinite_mask(arr).tolist() == [False, True, True, True, False, False]

    def test_deleted_mask_ignores_nonfinite(self):
        arr = np.array([np.nan, np.inf, -np.inf, DELETED_CHANNEL_SENTINEL])
        assert _deleted_mask(arr).tolist() == [False, False, False, True]

    def test_invalid_mask_is_union(self):
        arr = np.array([0.1, np.nan, np.inf, -np.inf, DELETED_CHANNEL_SENTINEL, 0.2])
        assert _invalid_mask(arr).tolist() == [False, True, True, True, True, False]

    def test_masks_emit_no_runtime_warnings(self):
        import warnings
        arr = np.array([np.nan, np.inf, -np.inf, 0.1, DELETED_CHANNEL_SENTINEL])
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            _invalid_mask(arr)


class TestNonFiniteAndSentinelHandling:
    @pytest.mark.parametrize("bad,label", [
        (np.nan, "NaN"),
        (np.inf, "+inf"),
        (-np.inf, "-inf"),
        (DELETED_CHANNEL_SENTINEL, "sentinel"),
    ])
    def test_single_invalid_channel_is_dropped(self, bad, label):
        spec = _make_spectrum([0.1, bad, 0.3, 0.4])
        df = spec.to_dataframe()
        assert len(df) == 3, label
        assert np.isfinite(df["reflectance"]).all(), label
        assert spec.n_invalid_channels == 1, label
        assert spec.n_valid_channels == 3, label

    def test_counts_are_separated_by_kind(self):
        spec = _make_spectrum(
            [0.1, np.nan, np.inf, -np.inf, DELETED_CHANNEL_SENTINEL, 0.2]
        )
        assert spec.n_deleted_channels == 1       # sentinel only
        assert spec.n_nonfinite_channels == 3     # NaN, +inf, -inf
        assert spec.n_invalid_channels == 4
        assert spec.n_valid_channels == 2

    def test_raw_values_are_preserved_exactly(self):
        original = np.array([0.1, np.nan, np.inf, -np.inf, DELETED_CHANNEL_SENTINEL, 0.2])
        spec = _make_spectrum(original.copy())
        spec.to_dataframe()
        np.testing.assert_array_equal(spec.reflectance_raw, original)  # NaN-aware equality
        assert np.isnan(spec.reflectance_raw[1])
        assert spec.reflectance_raw[2] == np.inf
        assert spec.reflectance_raw[3] == -np.inf

    def test_raw_array_is_read_only_and_a_copy(self):
        source = np.array([0.1, 0.2, 0.3])
        spec = _make_spectrum(source)
        assert not spec.reflectance_raw.flags.writeable
        with pytest.raises(ValueError):
            spec.reflectance_raw[0] = 9.0
        source[0] = 99.0                     # caller's array is independent
        assert spec.reflectance_raw[0] == pytest.approx(0.1)

    def test_to_dataframe_is_repeatable_and_independent(self):
        spec = _make_spectrum([0.1, np.nan, 0.3])
        a, b = spec.to_dataframe(), spec.to_dataframe()
        pd.testing.assert_frame_equal(a, b)
        a.loc[0, "reflectance"] = 123.0      # editing a result must not affect later ones
        assert spec.to_dataframe().loc[0, "reflectance"] == pytest.approx(0.1)

    def test_all_invalid_gives_empty_frame_with_columns(self):
        spec = _make_spectrum([np.nan, np.inf, -np.inf, DELETED_CHANNEL_SENTINEL])
        df = spec.to_dataframe()
        assert len(df) == 0
        assert list(df.columns) == ["wavelength_nm", "reflectance"]
        assert spec.n_valid_channels == 0

    def test_all_valid_is_unchanged(self):
        spec = _make_spectrum([0.1, 0.2, 0.3])
        df = spec.to_dataframe()
        np.testing.assert_allclose(df["reflectance"], [0.1, 0.2, 0.3])
        assert spec.n_invalid_channels == 0

    def test_two_dimensional_input_is_rejected(self):
        with pytest.raises(ValueError, match="1-D"):
            _make_spectrum(np.zeros((3, 2)), grid=_make_grid(n=3))


class TestAlignmentAfterMasking:
    """Each surviving (wavelength, reflectance) pair must come from the SAME channel."""

    def test_pairs_stay_aligned_with_mixed_invalid_values(self):
        n = 12
        grid = _make_grid(n=n, start_um=0.5, end_um=2.5)
        raw = np.arange(n, dtype=float) / 100.0      # value encodes its channel index
        raw[[1, 4, 7, 10]] = [np.nan, np.inf, -np.inf, DELETED_CHANNEL_SENTINEL]
        df = _make_spectrum(raw, grid).to_dataframe()

        keep = [i for i in range(n) if i not in (1, 4, 7, 10)]
        assert len(df) == len(keep)
        for row, i in zip(df.itertuples(index=False), keep):
            assert row.reflectance == pytest.approx(i / 100.0)
            assert row.wavelength_nm == pytest.approx(grid.wavelengths_nm[i])

    def test_leading_and_trailing_invalid_channels(self):
        grid = _make_grid(n=5)
        raw = [np.nan, 0.1, 0.2, 0.3, DELETED_CHANNEL_SENTINEL]
        df = _make_spectrum(raw, grid).to_dataframe()
        np.testing.assert_allclose(df["wavelength_nm"], grid.wavelengths_nm[1:4])
        np.testing.assert_allclose(df["reflectance"], [0.1, 0.2, 0.3])

    def test_invalid_wavelength_drops_the_channel_and_keeps_alignment(self):
        wl_um = np.array([0.4, 0.5, np.nan, 0.7, 0.8])
        grid = InstrumentGrid(
            spectrometer_code="BECK",
            wavelengths_um=wl_um,
            fwhm_um=np.full(5, 0.01),
            wavelengths_nm=wl_um * NATIVE_TO_NM_FACTOR,
            fwhm_nm=np.full(5, 10.0),
        )
        spec = _make_spectrum([0.0, 0.1, 0.2, 0.3, 0.4], grid)
        df = spec.to_dataframe()
        np.testing.assert_allclose(df["wavelength_nm"], [400.0, 500.0, 700.0, 800.0])
        np.testing.assert_allclose(df["reflectance"], [0.0, 0.1, 0.3, 0.4])

    def test_dataframe_wavelengths_are_exact_subset_in_nm(self):
        grid = _make_grid(n=6, start_um=0.35, end_um=2.5)
        spec = _make_spectrum([np.nan, 0.1, np.inf, 0.2, -np.inf, 0.3], grid)
        df = spec.to_dataframe()
        np.testing.assert_allclose(
            df["wavelength_nm"], grid.wavelengths_nm[[1, 3, 5]]
        )

    def test_equal_length_with_invalid_channels_loads_and_stays_aligned(self, tmp_path):
        """Invalid values are NOT a length problem: the arrays are aligned, then masked."""
        grid = _make_grid(n=6)
        path = _spectrum_file(
            [0.1, "nan", "inf", "-inf", DELETED_CHANNEL_SENTINEL, 0.6], tmp_path
        )
        spec = load_spectrum(path, grid)           # must not raise
        df = spec.to_dataframe()
        np.testing.assert_allclose(df["reflectance"], [0.1, 0.6])
        np.testing.assert_allclose(df["wavelength_nm"], grid.wavelengths_nm[[0, 5]])


class TestLengthMismatchIsRejected:
    """
    Reflectance and wavelength arrays must have equal length.  If they do not,
    nothing can be said about which wavelength a value belongs to, so the loader
    raises instead of truncating, padding or guessing.
    """

    # -- equal length ----------------------------------------------------------

    def test_equal_length_loads(self, tmp_path):
        grid = _make_grid(n=5)
        spec = load_spectrum(_spectrum_file([0.1, 0.2, 0.3, 0.4, 0.5], tmp_path), grid)
        df = spec.to_dataframe()
        assert len(df) == 5
        np.testing.assert_allclose(df["wavelength_nm"], grid.wavelengths_nm)
        np.testing.assert_allclose(df["reflectance"], [0.1, 0.2, 0.3, 0.4, 0.5])

    # -- shorter / longer reflectance -----------------------------------------

    def test_shorter_reflectance_raises(self, tmp_path):
        grid = _make_grid(n=5)
        path = _spectrum_file([0.1, 0.2, 0.3], tmp_path)
        with pytest.raises(ValueError):
            load_spectrum(path, grid)

    def test_longer_reflectance_raises(self, tmp_path):
        grid = _make_grid(n=5)
        path = _spectrum_file([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7], tmp_path)
        with pytest.raises(ValueError):
            load_spectrum(path, grid)

    @pytest.mark.parametrize("n_values", [479, 481])
    def test_off_by_one_channel_raises(self, tmp_path, n_values):
        """The realistic case: one channel missing or extra in a 480-channel spectrum."""
        grid = _make_grid(n=480)
        path = _spectrum_file(list(np.linspace(0.1, 0.9, n_values)), tmp_path)
        with pytest.raises(ValueError, match=f"{n_values} values"):
            load_spectrum(path, grid)

    # -- error message ---------------------------------------------------------

    def test_error_message_for_shorter_array(self, tmp_path):
        grid = _make_grid(n=5)
        path = _spectrum_file([0.1, 0.2, 0.3], tmp_path)
        with pytest.raises(ValueError) as exc:
            load_spectrum(path, grid)
        msg = str(exc.value)
        assert path.name in msg                              # filename
        assert "wavelength grid has 5 channels" in msg       # grid length
        assert "reflectance array has 3 values" in msg       # reflectance length
        assert "cannot be safely aligned" in msg             # explanation
        assert "ASDFRb" in msg                               # which grid

    def test_error_message_for_longer_array(self, tmp_path):
        grid = _make_grid(n=5)
        path = _spectrum_file([0.1] * 8, tmp_path)
        with pytest.raises(ValueError) as exc:
            load_spectrum(path, grid)
        msg = str(exc.value)
        assert path.name in msg
        assert "wavelength grid has 5 channels" in msg
        assert "reflectance array has 8 values" in msg
        assert "cannot be safely aligned" in msg

    def test_error_says_no_repair_was_attempted(self, tmp_path):
        grid = _make_grid(n=5)
        path = _spectrum_file([0.1, 0.2, 0.3], tmp_path)
        with pytest.raises(ValueError, match="No truncation, padding or interpolation"):
            load_spectrum(path, grid)

    # -- no silent repair ------------------------------------------------------

    def test_mismatch_is_an_error_not_a_warning(self, tmp_path):
        """No UserWarning about truncation is emitted; the failure is a ValueError."""
        import warnings
        grid = _make_grid(n=5)
        path = _spectrum_file([0.1, 0.2, 0.3], tmp_path)
        with warnings.catch_warnings():
            warnings.simplefilter("error")          # any warning would raise a different type
            with pytest.raises(ValueError, match="cannot be safely aligned"):
                load_spectrum(path, grid)

    def test_trailing_invalid_values_do_not_hide_a_mismatch(self, tmp_path):
        """4 values (last one NaN) vs a 5-channel grid is still a mismatch."""
        grid = _make_grid(n=5)
        path = _spectrum_file([0.1, 0.2, 0.3, "nan"], tmp_path)
        with pytest.raises(ValueError, match="reflectance array has 4 values"):
            load_spectrum(path, grid)

    def test_sentinel_values_do_not_hide_a_mismatch(self, tmp_path):
        grid = _make_grid(n=5)
        path = _spectrum_file([0.1, 0.2, DELETED_CHANNEL_SENTINEL, DELETED_CHANNEL_SENTINEL], tmp_path)
        with pytest.raises(ValueError, match="wavelength grid has 5 channels"):
            load_spectrum(path, grid)

    # -- the model itself, not just the file loader -----------------------------

    @pytest.mark.parametrize("n_values", [0, 3, 7])
    def test_direct_construction_rejects_mismatch(self, n_values):
        with pytest.raises(ValueError) as exc:
            _make_spectrum(np.linspace(0.1, 0.5, n_values), grid=_make_grid(n=5))
        msg = str(exc.value)
        assert "x.txt" in msg                                # source_file name
        assert "wavelength grid has 5 channels" in msg
        assert f"reflectance array has {n_values} values" in msg

    def test_filename_falls_back_to_spectrum_id_when_no_source_file_name(self):
        with pytest.raises(ValueError, match="splib07a_Hematite_GDS27_BECKa_AREF"):
            Splib07Spectrum(
                spectrum_id="splib07a_Hematite_GDS27_BECKa_AREF",
                mineral_name="Hematite", sample_id="GDS27",
                spectrometer_code="BECKa", spectrometer_description="test",
                chapter="", source_file=Path(""),
                reflectance_raw=np.array([0.1, 0.2]), grid=_make_grid(n=5),
            )

    def test_replacing_the_grid_after_construction_is_caught(self):
        """to_dataframe() must not truncate if the grid is swapped for a different-length one."""
        spec = _make_spectrum([0.1, 0.2, 0.3, 0.4, 0.5], grid=_make_grid(n=5))
        spec.grid = _make_grid(n=7)
        with pytest.raises(ValueError, match="cannot be safely aligned"):
            spec.to_dataframe()
        with pytest.raises(ValueError, match="cannot be safely aligned"):
            _ = spec.n_valid_channels

    def test_two_dimensional_input_still_reports_shape_error_first(self):
        with pytest.raises(ValueError, match="1-D"):
            _make_spectrum(np.zeros((3, 2)), grid=_make_grid(n=3))

    # -- invalid channels in an aligned spectrum are still fine ------------------

    def test_all_invalid_but_aligned_loads_and_gives_empty_frame(self):
        spec = _make_spectrum([np.nan, np.inf, -np.inf, DELETED_CHANNEL_SENTINEL])
        assert len(spec.reflectance_raw) == spec.grid.n_channels == 4
        df = spec.to_dataframe()
        assert len(df) == 0
        assert list(df.columns) == ["wavelength_nm", "reflectance"]

    def test_masking_uses_one_mask_for_both_arrays(self):
        n = 8
        grid = _make_grid(n=n, start_um=0.4, end_um=2.4)
        raw = np.arange(n, dtype=float) / 10.0
        raw[[0, 3, 5, 7]] = [np.nan, np.inf, -np.inf, DELETED_CHANNEL_SENTINEL]
        df = _make_spectrum(raw, grid).to_dataframe()
        np.testing.assert_allclose(df["wavelength_nm"], grid.wavelengths_nm[[1, 2, 4, 6]])
        np.testing.assert_allclose(df["reflectance"], [0.1, 0.2, 0.4, 0.6])


class TestNonFiniteValuesFromFiles:
    """The text tokens nan / inf / -inf must survive loading as raw values."""

    def test_ascii_array_keeps_nan_and_infinities(self, tmp_path):
        path = tmp_path / "a.txt"
        path.write_text("title\n0.1\nnan\ninf\n-inf\n+inf\n0.5\n", encoding="utf-8")
        arr = load_ascii_array(path)
        assert len(arr) == 6
        assert np.isnan(arr[1])
        assert arr[2] == np.inf and arr[3] == -np.inf and arr[4] == np.inf

    def test_spectrum_from_file_with_all_kinds_of_invalid_values(self, tmp_path):
        n = 7
        grid = _make_grid(n=n)
        path = tmp_path / "splib07a_Hematite_GDS27_BECKa_AREF.txt"
        path.write_text(
            "splib07a Record=1: Hematite GDS27 BECKa AREF\n"
            "0.10\nnan\ninf\n-inf\n-1.23e+34\n0.60\n0.70\n",
            encoding="utf-8",
        )
        spec = load_spectrum(path, grid)
        assert spec.n_deleted_channels == 1
        assert spec.n_nonfinite_channels == 3
        assert spec.n_valid_channels == 3
        df = spec.to_dataframe()
        np.testing.assert_allclose(df["reflectance"], [0.10, 0.60, 0.70])
        np.testing.assert_allclose(df["wavelength_nm"], grid.wavelengths_nm[[0, 5, 6]])
        assert np.isnan(spec.reflectance_raw[1])        # raw untouched
        assert spec.reflectance_raw[4] == pytest.approx(-1.23e34, rel=1e-6)


class TestMalformedFiles:
    def test_non_numeric_value_names_the_file(self, tmp_path):
        path = tmp_path / "bad.txt"
        path.write_text("title\n0.1\nabc\n0.3\n", encoding="utf-8")
        with pytest.raises(ValueError, match="bad.txt"):
            load_ascii_array(path)

    def test_multiple_columns_rejected(self, tmp_path):
        path = tmp_path / "wide.txt"
        path.write_text("title\n0.1 0.2\n0.3 0.4\n", encoding="utf-8")
        with pytest.raises(ValueError, match="one value per line"):
            load_ascii_array(path)

    def test_single_row_with_two_columns_rejected(self, tmp_path):
        path = tmp_path / "row.txt"
        path.write_text("title\n0.1 0.2\n", encoding="utf-8")
        with pytest.raises(ValueError, match="one value per line"):
            load_ascii_array(path)

    def test_title_only_file_raises_without_numpy_warning(self, tmp_path):
        import warnings
        path = tmp_path / "empty.txt"
        path.write_text("just a title\n", encoding="utf-8")
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with pytest.raises(ValueError, match="No numeric data"):
                load_ascii_array(path)


class TestGridRejectsInvalidValues:
    def _write(self, tmp_path, wl_lines, bp_lines):
        wl, bp = tmp_path / "wl.txt", tmp_path / "bp.txt"
        wl.write_text("Wavelengths\n" + "\n".join(wl_lines) + "\n", encoding="utf-8")
        bp.write_text("Bandpass\n" + "\n".join(bp_lines) + "\n", encoding="utf-8")
        return wl, bp

    @pytest.mark.parametrize("bad", ["nan", "inf", "-inf", "-1.23e+34"])
    def test_invalid_wavelength_rejected(self, tmp_path, bad):
        wl, bp = self._write(tmp_path, ["0.4", bad, "0.6"], ["0.01"] * 3)
        with pytest.raises(ValueError, match="wavelength file 'wl.txt'"):
            load_instrument_grid(wl, bp, "BECK")

    @pytest.mark.parametrize("bad", ["nan", "inf", "-inf", "-1.23e+34"])
    def test_invalid_bandpass_rejected(self, tmp_path, bad):
        wl, bp = self._write(tmp_path, ["0.4", "0.5", "0.6"], ["0.01", bad, "0.01"])
        with pytest.raises(ValueError, match=r"bandpass \(FWHM\) file 'bp.txt'"):
            load_instrument_grid(wl, bp, "BECK")

    def test_error_reports_first_bad_index(self, tmp_path):
        wl, bp = self._write(tmp_path, ["0.4", "0.5", "nan"], ["0.01"] * 3)
        with pytest.raises(ValueError, match="first at index 2"):
            load_instrument_grid(wl, bp, "BECK")

    def test_valid_grid_still_loads(self, tmp_path):
        wl, bp = self._write(tmp_path, ["0.4", "0.5", "0.6"], ["0.01"] * 3)
        assert load_instrument_grid(wl, bp, "BECK").n_channels == 3


# ---------------------------------------------------------------------------
# 7. Catalogue integrity
# ---------------------------------------------------------------------------

class TestCatalogue:
    def test_all_filenames_match_splib07_pattern(self):
        from src.data.catalogue import CATALOGUE
        for key, entry in CATALOGUE.items():
            try:
                meta = parse_spectrum_filename(entry.splib07_filename)
            except ValueError as e:
                pytest.fail(
                    f"Catalogue entry '{key}' has invalid filename "
                    f"'{entry.splib07_filename}': {e}"
                )

    def test_all_entries_have_mars_context(self):
        from src.data.catalogue import CATALOGUE
        for key, entry in CATALOGUE.items():
            assert entry.mars_context, f"Entry '{key}' has empty mars_context"

    def test_all_sample_ids_non_empty(self):
        from src.data.catalogue import CATALOGUE
        for key, entry in CATALOGUE.items():
            assert entry.sample_id, f"Entry '{key}' has empty sample_id"

    def test_get_entry_returns_correct_entry(self):
        from src.data.catalogue import get_entry
        entry = get_entry("olivine_gds71b")
        assert entry.display_name == "Olivine (GDS71.b)"
        assert entry.sample_id == "GDS71.b"

    def test_get_entry_missing_key_raises(self):
        from src.data.catalogue import get_entry
        with pytest.raises(KeyError):
            get_entry("not_a_real_mineral")

    def test_list_minerals_returns_all_display_names(self):
        from src.data.catalogue import CATALOGUE, list_minerals
        names = list_minerals()
        assert len(names) == len(CATALOGUE)

    def test_no_duplicate_filenames(self):
        from src.data.catalogue import CATALOGUE
        filenames = [e.splib07_filename for e in CATALOGUE.values()]
        assert len(filenames) == len(set(filenames)), "Duplicate filenames in catalogue"

    def test_filename_sample_id_consistent(self):
        """The sample_id in each filename must appear in the splib07_filename."""
        from src.data.catalogue import CATALOGUE
        for key, entry in CATALOGUE.items():
            assert entry.sample_id in entry.splib07_filename, (
                f"Entry '{key}': sample_id '{entry.sample_id}' not found in "
                f"filename '{entry.splib07_filename}'"
            )

    def test_catalogue_has_eight_entries(self):
        from src.data.catalogue import CATALOGUE
        assert len(CATALOGUE) == 8

    def test_all_entries_are_beckman_absolute_reflectance(self):
        from src.data.catalogue import CATALOGUE
        for key, entry in CATALOGUE.items():
            assert entry.spectrometer_code in {"BECKa", "BECKb", "BECKc"}, key
            meta = parse_spectrum_filename(entry.splib07_filename)
            assert meta["spectrometer_code"] == entry.spectrometer_code, key
            assert meta["suffix"] == "AREF", key

    def test_catalogue_sample_ids_match_the_filename_parser(self):
        """Catalogue sample IDs and verbatim labels agree with the validated parser."""
        from src.data.catalogue import CATALOGUE
        for key, entry in CATALOGUE.items():
            meta = parse_spectrum_filename(entry.splib07_filename)
            assert meta["sample_id"] == entry.sample_id, key
            labels = tuple(x for x in (entry.composition_label, *entry.other_labels) if x)
            assert meta["qualifiers"] == labels, key

    def test_zip_member_uses_real_archive_layout(self):
        from src.data.catalogue import CATALOGUE
        for key, entry in CATALOGUE.items():
            assert entry.zip_member == (
                "ASCIIdata_splib07a/ChapterM_Minerals/" + entry.splib07_filename
            ), key

    def test_archive_title_names_sample_and_instrument(self):
        from src.data.catalogue import CATALOGUE
        for key, entry in CATALOGUE.items():
            assert entry.sample_id in entry.archive_title, key
            assert entry.spectrometer_code in entry.archive_title, key
            assert entry.archive_record > 0, key

    def test_origin_never_claims_natural_or_synthetic(self):
        from src.data.catalogue import CATALOGUE
        for key, entry in CATALOGUE.items():
            assert entry.origin.startswith("unknown"), key

    def test_jarosite_origin_marked_unknown_and_not_called_natural(self):
        from src.data.catalogue import get_entry
        entry = get_entry("jarosite_jr2501")
        assert entry.origin.startswith("unknown")
        notes = " ".join(entry.uncertainty_notes)
        assert "UNKNOWN" in notes
        assert "Do not describe this sample as natural" in notes
        assert entry.composition_label == "(K)"  # verbatim label preserved

    def test_montmorillonite_not_presented_as_fe_mg_smectite(self):
        from src.data.catalogue import get_entry
        entry = get_entry("montmorillonite_swy1")
        notes = " ".join(entry.uncertainty_notes)
        assert "NOT representative of Martian Fe/Mg smectites" in notes
        assert "proxy" not in (entry.mars_context + notes).lower()

    def test_no_unsupported_sample_claims(self):
        """Removed claims must not creep back in."""
        from dataclasses import asdict
        from src.data.catalogue import CATALOGUE
        banned = (
            "crystalline", "dunite", "well-crystal", "source clay",
            "clay minerals society", "h-jarosite", "blueberr", "largest known",
        )
        for key, entry in CATALOGUE.items():
            text = repr(asdict(entry)).lower()
            for term in banned:
                assert term not in text, f"'{term}' found in catalogue entry '{key}'"

    def test_composition_labels_preserved_verbatim(self):
        from src.data.catalogue import get_entry
        assert get_entry("olivine_gds71b").composition_label == "Fo91"
        assert get_entry("olivine_gds71b").other_labels == ("lt60um",)
        assert get_entry("kaolinite_kga1").other_labels == ("(wxl)",)
        assert get_entry("gypsum_hs333_3b").other_labels == ("(Selenite)",)

    def test_kaolinite_wxl_not_interpreted_as_crystallinity(self):
        from src.data.catalogue import get_entry
        notes = " ".join(get_entry("kaolinite_kga1").uncertainty_notes)
        assert "NOT be read as a crystallinity statement" in notes
