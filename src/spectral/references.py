"""
Reference spectra from the existing mineral catalogue.

This module does not define minerals or parse files itself.  It:
  * reads the catalogue entries in ``src.data.catalogue``;
  * extracts each entry's files from the USGS ZIP (read-only) into a temporary
    folder;
  * loads them with the existing ``src.data.usgs_loader`` functions;
  * wraps each result in a ``Spectrum`` that keeps the FULL instrument grid,
    the raw values, the invalid-channel mask and the catalogue provenance.

Each instrument family needs its own wavelength/bandpass files.  Only the
Beckman grid is configured, because every current catalogue entry is Beckman.
An entry on any other instrument raises instead of being silently placed on
the wrong grid.
"""

from __future__ import annotations

import os
import tempfile
import zipfile
from pathlib import Path
from typing import Iterable

from src.data.catalogue import CATALOGUE, MineralEntry
from src.data.usgs_loader import (
    Splib07Spectrum,
    load_instrument_grid,
    load_spectrum,
    parse_spectrum_filename,
)
from src.data.usgs_schema import (
    ARCHIVE_ZIP_ENV_VAR,
    ARCHIVE_ZIP_RELPATH,
    BECKMAN_BANDPASS_FILE,
    BECKMAN_WAVELENGTH_FILE,
    CHAPTER_MINERALS,
    NATIVE_WAVELENGTH_UNIT,
    ZIP_ROOT,
)
from src.spectral.spectrum import Spectrum

PROJECT_ROOT = Path(__file__).resolve().parents[2]

#: instrument family -> (wavelength file, bandpass file), both under ZIP_ROOT.
GRID_FILES: dict[str, tuple[str, str]] = {
    "BECK": (BECKMAN_WAVELENGTH_FILE, BECKMAN_BANDPASS_FILE),
}

LABORATORY_REFERENCE_NOTE = (
    "Laboratory reflectance of a prepared sample (USGS splib07). It is not "
    "equivalent to a remote or planetary observation, which is affected by "
    "illumination geometry, atmosphere, mixing, grain size, coatings and "
    "instrument response."
)


def default_archive_path() -> Path:
    """The archive location: ``SPECTRA_SPLIB07_ZIP`` if set, else the documented default."""
    env = os.environ.get(ARCHIVE_ZIP_ENV_VAR)
    return Path(env) if env else PROJECT_ROOT / ARCHIVE_ZIP_RELPATH


def spectrum_from_splib07(spec: Splib07Spectrum, entry: MineralEntry | None = None,
                          *, archive_source: str | None = None) -> Spectrum:
    """
    Wrap a loaded USGS spectrum as a ``Spectrum`` on its full instrument grid.

    Nothing is dropped: invalid channels stay in place (flagged invalid) and
    ``original_reflectance`` is the raw array, sentinels included.
    """
    meta = {
        "source": "USGS Spectral Library Version 7 (splib07a)",
        "reference_type": "laboratory",
        "spectrum_id": spec.spectrum_id,
        "mineral_name": spec.mineral_name,
        "sample_id": spec.sample_id,
        "spectrometer_code": spec.spectrometer_code,
        "instrument_family": parse_spectrum_filename(spec.spectrum_id)["instrument_family"],
        "spectrometer_description": spec.spectrometer_description,
        "chapter": spec.chapter,
        "native_wavelength_unit": NATIVE_WAVELENGTH_UNIT,
        "n_deleted_channels": spec.n_deleted_channels,
        "n_nonfinite_channels": spec.n_nonfinite_channels,
        "archive_source": archive_source,
        "limitations": (LABORATORY_REFERENCE_NOTE,),
    }
    name = spec.spectrum_id
    if entry is not None:
        name = entry.display_name
        meta.update(
            catalogue_key=entry.key,
            display_name=entry.display_name,
            mineral_class=entry.mineral_class,
            archive_record=entry.archive_record,
            archive_title=entry.archive_title,
            composition_label=entry.composition_label,
            other_labels=entry.other_labels,
            origin=entry.origin,
            mars_context=entry.mars_context,
            uncertainty_notes=entry.uncertainty_notes,
            limitations=(LABORATORY_REFERENCE_NOTE, *entry.uncertainty_notes),
        )
    # The loader has already verified len(raw) == len(grid); keep the full grid.
    return Spectrum.from_arrays(
        spec.grid.wavelengths_nm,
        spec.reflectance_raw,
        fwhm_nm=spec.grid.fwhm_nm,
        name=name,
        metadata=meta,
    )


def load_catalogue_references(
    keys: Iterable[str] | None = None,
    *,
    archive_path: str | os.PathLike | None = None,
) -> list[Spectrum]:
    """
    Load catalogue entries (all by default) as reference ``Spectrum`` objects.

    Raises
    ------
    FileNotFoundError
        If the USGS archive is not present.
    KeyError
        For an unknown catalogue key.
    NotImplementedError
        If an entry uses an instrument family whose grid files are not configured.
    """
    zip_path = Path(archive_path) if archive_path else default_archive_path()
    if not zip_path.is_file():
        raise FileNotFoundError(
            f"USGS splib07 archive not found at {zip_path}. See Data/README.md."
        )
    keys = list(CATALOGUE) if keys is None else list(keys)
    entries = []
    for k in keys:
        if k not in CATALOGUE:
            raise KeyError(f"unknown catalogue key {k!r}")
        entries.append(CATALOGUE[k])

    out: list[Spectrum] = []
    with zipfile.ZipFile(zip_path) as z, tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        grids: dict[str, object] = {}
        for entry in entries:
            family = parse_spectrum_filename(entry.splib07_filename)["instrument_family"]
            if family not in GRID_FILES:
                raise NotImplementedError(
                    f"catalogue entry {entry.key!r} uses instrument family {family!r}, "
                    "whose wavelength/bandpass files are not configured."
                )
            if family not in grids:
                wl_name, bp_name = GRID_FILES[family]
                for name in (wl_name, bp_name):
                    (tmpdir / name).write_bytes(z.read(f"{ZIP_ROOT}/{name}"))
                grids[family] = load_instrument_grid(tmpdir / wl_name, tmpdir / bp_name, family)
            (tmpdir / entry.splib07_filename).write_bytes(z.read(entry.zip_member))
            spec = load_spectrum(tmpdir / entry.splib07_filename, grids[family], chapter=CHAPTER_MINERALS)
            out.append(spectrum_from_splib07(
                spec, entry, archive_source=f"{zip_path.name}::{entry.zip_member}"
            ))
    return out
