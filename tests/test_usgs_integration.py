"""
Integration tests against the REAL USGS Spectral Library Version 7 archive
``ASCIIdata_splib07a.zip`` (https://doi.org/10.5066/F7RR1WDJ).

* The archive is NOT in Git (see .gitignore). Place it at
  ``Data/usgs_splib07/ASCIIdata/ASCIIdata_splib07a.zip`` or point the
  ``SPECTRA_SPLIB07_ZIP`` environment variable at it.
* If the ZIP is absent, every archive-backed test is skipped, so the unit tests
  stay independent of downloaded files.
* The ZIP is opened read-only. Only the 10 files the catalogue needs are copied
  to a pytest temp folder; nothing is written to the project.

Run just these with:  python -m pytest tests/test_usgs_integration.py -v
"""

from __future__ import annotations

import os
import re
import zipfile
from pathlib import Path

import numpy as np
import pytest

from src.data.catalogue import CATALOGUE
from src.data.usgs_loader import (
    load_instrument_grid,
    load_spectrum,
    parse_spectrum_filename,
)
from src.data.usgs_schema import (
    ARCHIVE_ZIP_ENV_VAR,
    ARCHIVE_ZIP_RELPATH,
    BECKMAN_BANDPASS_FILE,
    BECKMAN_N_CHANNELS,
    BECKMAN_WAVELENGTH_FILE,
    DELETED_CHANNEL_LOWER,
    DELETED_CHANNEL_UPPER,
    NATIVE_TO_NM_FACTOR,
    ZIP_ROOT,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ZIP_PATH = Path(os.environ.get(ARCHIVE_ZIP_ENV_VAR) or PROJECT_ROOT / ARCHIVE_ZIP_RELPATH)

integration = pytest.mark.integration
requires_archive = pytest.mark.skipif(
    not ZIP_PATH.is_file(),
    reason=(
        f"USGS splib07 archive not found at {ZIP_PATH}. Download "
        "ASCIIdata_splib07a.zip from https://doi.org/10.5066/F7RR1WDJ "
        "(see Data/README.md)."
    ),
)

# Verified against the real archive (see Data/README.md).
EXPECTED_DELETED = {
    "hematite_gds27": 6,
    "olivine_gds71b": 13,
    "enstatite_nmnh128288": 5,
    "labradorite_hs17_3b": 3,
    "jarosite_jr2501": 1,
    "kaolinite_kga1": 2,
    "montmorillonite_swy1": 2,
    "gypsum_hs333_3b": 3,
}

_TITLE_RE = re.compile(r"^\s*splib07a Record=(\d+):\s*(.*)$")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def zip_names() -> set[str]:
    with zipfile.ZipFile(ZIP_PATH) as z:
        return set(z.namelist())


@pytest.fixture(scope="module")
def extracted(tmp_path_factory) -> Path:
    """Copy only the files the catalogue needs into a temp folder."""
    out = tmp_path_factory.mktemp("splib07")
    wanted = [
        f"{ZIP_ROOT}/{BECKMAN_WAVELENGTH_FILE}",
        f"{ZIP_ROOT}/{BECKMAN_BANDPASS_FILE}",
        *(e.zip_member for e in CATALOGUE.values()),
    ]
    with zipfile.ZipFile(ZIP_PATH) as z:
        for member in wanted:
            (out / Path(member).name).write_bytes(z.read(member))
    return out


@pytest.fixture(scope="module")
def grid(extracted):
    return load_instrument_grid(
        extracted / BECKMAN_WAVELENGTH_FILE,
        extracted / BECKMAN_BANDPASS_FILE,
        "BECK",
    )


@pytest.fixture(scope="module")
def spectra(extracted, grid):
    return {
        key: load_spectrum(
            extracted / entry.splib07_filename, grid, chapter="ChapterM_Minerals"
        )
        for key, entry in CATALOGUE.items()
    }


def _title(path: Path) -> tuple[int, str]:
    first = path.read_text(encoding="utf-8", errors="replace").splitlines()[0]
    m = _TITLE_RE.match(first)
    assert m, f"unexpected title line in {path.name}: {first!r}"
    return int(m.group(1)), " ".join(m.group(2).split())


# ---------------------------------------------------------------------------
# Archive structure
# ---------------------------------------------------------------------------

@integration
@requires_archive
class TestArchiveStructure:
    def test_zip_is_not_corrupt(self):
        with zipfile.ZipFile(ZIP_PATH) as z:
            assert z.testzip() is None

    def test_single_top_level_folder(self, zip_names):
        assert all(n.startswith(ZIP_ROOT + "/") for n in zip_names)

    def test_beckman_grid_files_exist(self, zip_names):
        assert f"{ZIP_ROOT}/{BECKMAN_WAVELENGTH_FILE}" in zip_names
        assert f"{ZIP_ROOT}/{BECKMAN_BANDPASS_FILE}" in zip_names

    @pytest.mark.parametrize("key", list(CATALOGUE))
    def test_catalogue_file_exists_in_archive(self, key, zip_names):
        assert CATALOGUE[key].zip_member in zip_names

    def test_every_spectrum_filename_in_archive_passes_structure_validation(self, zip_names):
        """The parser must accept every real spectrum file (no false rejections)."""
        spectra_files = [n for n in zip_names if "/Chapter" in n and n.endswith(".txt")]
        assert len(spectra_files) == 2457
        rejected = []
        for n in spectra_files:
            try:
                parse_spectrum_filename(n)
            except ValueError:
                rejected.append(n)
        assert rejected == []

    def test_error_bar_and_grid_files_are_not_mistaken_for_spectra(self, zip_names):
        others = [
            n for n in zip_names
            if n.endswith(".txt") and "/Chapter" not in n
        ]
        assert len(others) == 679 + 11          # errorbars + instrument grid files
        for n in others:
            with pytest.raises(ValueError):
                parse_spectrum_filename(n)


# ---------------------------------------------------------------------------
# Shared Beckman grid
# ---------------------------------------------------------------------------

@integration
@requires_archive
class TestBeckmanGrid:
    def test_title_lines_identify_beckman(self, extracted):
        wl = (extracted / BECKMAN_WAVELENGTH_FILE).read_text().splitlines()[0]
        bp = (extracted / BECKMAN_BANDPASS_FILE).read_text().splitlines()[0]
        assert "Wavelengths BECK" in wl
        assert "Bandpass (FWHM) BECK" in bp

    def test_channel_count(self, grid):
        assert grid.n_channels == BECKMAN_N_CHANNELS == 480
        assert len(grid.fwhm_um) == 480

    def test_wavelengths_finite_and_strictly_increasing(self, grid):
        assert np.isfinite(grid.wavelengths_um).all()
        assert (np.diff(grid.wavelengths_um) > 0).all()

    def test_wavelengths_are_micrometres(self, grid):
        assert grid.wavelengths_um.min() == pytest.approx(0.2051, abs=1e-6)
        assert grid.wavelengths_um.max() == pytest.approx(2.976, abs=1e-6)

    def test_nanometre_conversion_is_exact(self, grid):
        np.testing.assert_allclose(
            grid.wavelengths_nm, grid.wavelengths_um * NATIVE_TO_NM_FACTOR, rtol=0, atol=1e-9
        )
        assert grid.wavelengths_nm.min() == pytest.approx(205.1, abs=1e-3)
        assert grid.wavelengths_nm.max() == pytest.approx(2976.0, abs=1e-3)

    def test_bandpass_finite_positive_in_micrometres(self, grid):
        assert np.isfinite(grid.fwhm_um).all()
        assert (grid.fwhm_um > 0).all()
        assert grid.fwhm_um.max() < 0.1  # micrometres, not nanometres
        np.testing.assert_allclose(
            grid.fwhm_nm, grid.fwhm_um * NATIVE_TO_NM_FACTOR, rtol=0, atol=1e-9
        )

    def test_grid_is_not_uniformly_spaced(self, grid):
        steps = np.diff(grid.wavelengths_um)
        assert steps.max() / steps.min() > 10  # 0.0016 .. 0.032 um observed

    def test_grid_has_no_sentinel_values(self, grid):
        for arr in (grid.wavelengths_um, grid.fwhm_um):
            assert not ((arr >= DELETED_CHANNEL_LOWER) & (arr <= DELETED_CHANNEL_UPPER)).any()


# ---------------------------------------------------------------------------
# Every catalogue spectrum
# ---------------------------------------------------------------------------

@integration
@requires_archive
@pytest.mark.parametrize("key", list(CATALOGUE))
class TestCatalogueSpectra:
    def test_title_matches_catalogue(self, key, extracted):
        entry = CATALOGUE[key]
        record, title = _title(extracted / entry.splib07_filename)
        assert record == entry.archive_record
        assert title == entry.archive_title

    def test_wavelength_array_matches_spectrum_channel_count(self, key, spectra, grid):
        raw = spectra[key].reflectance_raw
        assert len(raw) == len(grid.wavelengths_um) == BECKMAN_N_CHANNELS

    def test_raw_values_finite_and_only_sentinel_is_extreme(self, key, spectra):
        raw = spectra[key].reflectance_raw
        assert np.isfinite(raw).all()
        sentinel = (raw >= DELETED_CHANNEL_LOWER) & (raw <= DELETED_CHANNEL_UPPER)
        assert not ((np.abs(raw) > 1e3) & ~sentinel).any()

    def test_deleted_channel_count(self, key, spectra):
        assert spectra[key].n_deleted_channels == EXPECTED_DELETED[key]

    def test_masked_dataframe(self, key, spectra, grid):
        spec = spectra[key]
        raw = spec.reflectance_raw
        sentinel = (raw >= DELETED_CHANNEL_LOWER) & (raw <= DELETED_CHANNEL_UPPER)
        df = spec.to_dataframe()
        assert len(df) == BECKMAN_N_CHANNELS - EXPECTED_DELETED[key]
        assert np.isfinite(df["wavelength_nm"]).all()
        assert np.isfinite(df["reflectance"]).all()
        assert (df["reflectance"] > -0.1).all() and (df["reflectance"] < 1.5).all()
        assert (np.diff(df["wavelength_nm"]) > 0).all()
        # Surviving wavelengths/reflectances are exactly the non-deleted grid slots.
        np.testing.assert_allclose(df["wavelength_nm"], grid.wavelengths_nm[~sentinel])
        np.testing.assert_allclose(df["reflectance"], raw[~sentinel])

    def test_wavelengths_converted_to_nanometres(self, key, spectra):
        df = spectra[key].to_dataframe()
        assert df["wavelength_nm"].min() >= 205.0
        assert df["wavelength_nm"].max() <= 2976.001

    def test_original_micrometre_values_preserved(self, key, spectra):
        assert spectra[key].grid.wavelengths_um.max() < 3.0
        assert spectra[key].grid.fwhm_um.max() < 0.1

    def test_loader_metadata(self, key, spectra):
        entry, spec = CATALOGUE[key], spectra[key]
        assert spec.spectrometer_code == entry.spectrometer_code
        assert spec.mineral_name == entry.display_name.split()[0]
        assert spec.spectrum_id == Path(entry.splib07_filename).stem
        assert spec.chapter == "ChapterM_Minerals"
        assert spec.source_file.name == entry.splib07_filename

    def test_instrument_description_is_not_just_the_raw_code(self, key, spectra):
        spec = spectra[key]
        assert spec.spectrometer_description != spec.spectrometer_code
        assert "Beckman" in spec.spectrometer_description

    def test_loader_sample_id_matches_catalogue(self, key, spectra):
        """Formerly an expected failure: the loader returned a label, not the sample ID."""
        assert spectra[key].sample_id == CATALOGUE[key].sample_id

    def test_parsed_filename_matches_catalogue(self, key):
        entry = CATALOGUE[key]
        meta = parse_spectrum_filename(entry.splib07_filename)
        assert meta["sample_id"] == entry.sample_id
        assert meta["spectrometer_code"] == entry.spectrometer_code
        labels = tuple(x for x in (entry.composition_label, *entry.other_labels) if x)
        assert meta["qualifiers"] == labels

    def test_no_nonfinite_values_in_real_data(self, key, spectra):
        spec = spectra[key]
        assert spec.n_nonfinite_channels == 0
        assert spec.n_invalid_channels == spec.n_deleted_channels == EXPECTED_DELETED[key]
        assert spec.n_valid_channels == BECKMAN_N_CHANNELS - EXPECTED_DELETED[key]

    def test_raw_array_is_read_only(self, key, spectra):
        assert not spectra[key].reflectance_raw.flags.writeable


# ---------------------------------------------------------------------------
# Length-mismatch guard on real data
# ---------------------------------------------------------------------------

@integration
@requires_archive
class TestRealSpectrumLengthGuard:
    """A real spectrum with a channel removed anywhere must be rejected, never shifted."""

    ENTRY = "hematite_gds27"

    def _write_variant(self, extracted, tmp_path, edit):
        entry = CATALOGUE[self.ENTRY]
        lines = (extracted / entry.splib07_filename).read_text().splitlines()
        title, values = lines[0], [ln for ln in lines[1:] if ln.strip()]
        assert len(values) == BECKMAN_N_CHANNELS
        if edit == "drop_first":
            values = values[1:]
        elif edit == "drop_middle":
            values = values[:240] + values[241:]
        elif edit == "drop_last":
            values = values[:-1]
        elif edit == "append":
            values = values + ["0.5"]
        path = tmp_path / entry.splib07_filename
        path.write_text("\n".join([title, *values]) + "\n", encoding="utf-8")
        return path, len(values)

    def test_unmodified_copy_loads(self, extracted, grid, tmp_path):
        path, n = self._write_variant(extracted, tmp_path, "none")
        spec = load_spectrum(path, grid)
        assert n == len(spec.reflectance_raw) == grid.n_channels == 480

    @pytest.mark.parametrize("edit", ["drop_first", "drop_middle", "drop_last", "append"])
    def test_wrong_length_is_rejected_with_details(self, edit, extracted, grid, tmp_path):
        path, n = self._write_variant(extracted, tmp_path, edit)
        assert n != 480
        with pytest.raises(ValueError) as exc:
            load_spectrum(path, grid)
        msg = str(exc.value)
        assert CATALOGUE[self.ENTRY].splib07_filename in msg
        assert "wavelength grid has 480 channels" in msg
        assert f"reflectance array has {n} values" in msg
        assert "cannot be safely aligned" in msg


# ---------------------------------------------------------------------------
# Repository hygiene (does NOT need the archive)
# ---------------------------------------------------------------------------

class TestArchiveKeptOutOfGit:
    def test_default_zip_path_is_under_ignored_folder(self):
        assert ARCHIVE_ZIP_RELPATH.startswith("Data/usgs_splib07/")

    def test_gitignore_excludes_archive_folder(self):
        gitignore = (PROJECT_ROOT / ".gitignore").read_text().splitlines()
        assert "Data/usgs_splib07/" in [line.strip() for line in gitignore]
