"""
Loader for USGS Spectral Library Version 7 (splib07) ASCII text files.

Format facts (verified against ``ASCIIdata_splib07a.zip``):
  - ASCII text, one title line, then one value per line.
  - Wavelengths and bandpass (FWHM) are in SEPARATE companion files, in
    MICROMETRES.  Spectra converts to nanometres for internal use and keeps the
    original values.
  - Deleted channels are marked with the sentinel -1.23e34 (data release).
  - Inside the ZIP, spectra live under
    ``ASCIIdata_splib07a/ChapterM_Minerals/`` (and the other Chapter folders).

Invalid channels
----------------
A channel is invalid if its reflectance is the deleted-channel sentinel, NaN,
+inf or -inf.  ``Splib07Spectrum.reflectance_raw`` always keeps the values
exactly as read (it is read-only); ``to_dataframe()`` drops invalid channels
using ONE boolean mask applied to both the wavelength and the reflectance
arrays, so the two can never fall out of step.

Alignment
---------
A spectrum must have exactly one reflectance value per wavelength-grid channel.
If the counts differ, the loader raises ``ValueError``: it cannot know which
wavelength a value belongs to, and it never truncates, pads or interpolates.
Resampling between instruments is a separate, explicit step.

This module never fabricates spectral values.  It only reads what is on disk.

Attribution:
    Kokaly et al. (2017) USGS Spectral Library Version 7, DS1035.
    https://doi.org/10.3133/ds1035 | Data: https://doi.org/10.5066/F7RR1WDJ
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.data.invalid_values import (
    deleted_channel_mask,
    invalid_value_mask,
    nonfinite_mask,
)
from src.data.usgs_schema import (
    ASCII_HEADER_LINES,
    INSTRUMENT_FAMILIES,
    NATIVE_TO_NM_FACTOR,
    SPECTROMETER_CODES,
)

# ---------------------------------------------------------------------------
# Invalid-value masks
# ---------------------------------------------------------------------------
# Defined once in src.data.invalid_values.  These module-level names are kept as
# aliases (not copies) so existing callers and tests behave exactly as before.
_deleted_mask = deleted_channel_mask      # USGS sentinel -1.23e34
_nonfinite_mask = nonfinite_mask          # NaN, +inf, -inf
_invalid_mask = invalid_value_mask        # union of the two


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class InstrumentGrid:
    """
    Wavelength positions and bandpass (FWHM) for one spectrometer.

    Wavelengths and FWHM are preserved in their native units (um) as well as in
    the application's internal unit (nm).  Both arrays are read directly from
    the archive; no values are computed or estimated here.
    """
    spectrometer_code: str
    wavelengths_um: np.ndarray   # native um, as stored in archive
    fwhm_um: np.ndarray          # FWHM bandpass, native um
    wavelengths_nm: np.ndarray   # converted for internal use (um x 1000)
    fwhm_nm: np.ndarray          # converted for internal use

    @property
    def n_channels(self) -> int:
        return len(self.wavelengths_um)

    @property
    def wavelength_range_um(self) -> tuple[float, float]:
        return float(self.wavelengths_um.min()), float(self.wavelengths_um.max())


@dataclass
class Splib07Spectrum:
    """
    A single spectrum loaded from the splib07 ASCII archive.

    Attributes
    ----------
    spectrum_id:
        The filename stem, e.g. ``splib07a_Hematite_GDS27_BECKa_AREF``.
    mineral_name:
        Name tokens that precede the sample ID in the filename (the whole body
        if no sample ID could be identified).
    sample_id:
        Sample identifier identified from the filename, or ``None`` when the
        filename does not contain a recognisable one (see
        ``parse_spectrum_filename``).
    spectrometer_code:
        Instrument code with variant letter(s), e.g. ``BECKb``.
    spectrometer_description:
        Human-readable instrument description.
    chapter:
        Chapter folder the file came from (e.g. ``ChapterM_Minerals``).
    source_file:
        Absolute path to the spectrum text file on disk.
    reflectance_raw:
        Values exactly as read from the file, including any sentinel, NaN or
        infinite values.  A read-only float64 copy; it is never modified.
    grid:
        The instrument grid (wavelengths + FWHM) this spectrum was measured on.
        Its wavelength count must equal the number of reflectance values, or
        construction raises ``ValueError``.
    """

    spectrum_id: str
    mineral_name: str
    sample_id: str | None
    spectrometer_code: str
    spectrometer_description: str
    chapter: str
    source_file: Path

    reflectance_raw: np.ndarray
    grid: InstrumentGrid

    def __post_init__(self) -> None:
        raw = np.array(self.reflectance_raw, dtype=np.float64, copy=True)
        if raw.ndim != 1:
            raise ValueError(
                f"reflectance_raw must be 1-D (one value per channel); got shape {raw.shape}."
            )
        raw.flags.writeable = False
        self.reflectance_raw = raw
        self._check_alignment()

    def _check_alignment(self) -> None:
        """
        Require one reflectance value per wavelength-grid channel.

        If the lengths differ, it is impossible to tell which wavelength each
        reflectance value belongs to (a channel could be missing anywhere), so
        the data are rejected.  Nothing is truncated, padded, interpolated or
        guessed.  Invalid values (sentinel, NaN, +/-inf) are NOT a length
        problem: they occupy a channel and are masked later.
        """
        n_wavelengths = len(self.grid.wavelengths_nm)
        n_reflectance = len(self.reflectance_raw)
        if n_wavelengths == n_reflectance:
            return
        name = Path(self.source_file).name or self.spectrum_id or "<unnamed spectrum>"
        raise ValueError(
            f"Cannot align spectrum '{name}' to its wavelength grid "
            f"'{self.grid.spectrometer_code}': the wavelength grid has "
            f"{n_wavelengths} channels but the reflectance array has "
            f"{n_reflectance} values. Which wavelength each measurement belongs "
            "to cannot be determined, so the data cannot be safely aligned. "
            "No truncation, padding or interpolation was applied; use the "
            "correct grid for this spectrum or resample explicitly."
        )

    # -- masks and counts (all computed from reflectance_raw on demand) -------

    @property
    def deleted_channel_mask(self) -> np.ndarray:
        """True for channels equal to the USGS deleted-channel sentinel."""
        return _deleted_mask(self.reflectance_raw)

    @property
    def nonfinite_channel_mask(self) -> np.ndarray:
        """True for channels that are NaN, +inf or -inf."""
        return _nonfinite_mask(self.reflectance_raw)

    @property
    def invalid_channel_mask(self) -> np.ndarray:
        """True for channels that are sentinel or non-finite."""
        return _invalid_mask(self.reflectance_raw)

    @property
    def n_deleted_channels(self) -> int:
        """Channels flagged by the -1.23e34 sentinel."""
        return int(self.deleted_channel_mask.sum())

    @property
    def n_nonfinite_channels(self) -> int:
        """Channels that are NaN or +/-inf."""
        return int(self.nonfinite_channel_mask.sum())

    @property
    def n_invalid_channels(self) -> int:
        """Channels that are sentinel or non-finite."""
        return int(self.invalid_channel_mask.sum())

    # -- processed representation ---------------------------------------------

    def _aligned(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        Return ``(wavelength_nm, reflectance, keep)``, one entry per channel.

        ``keep`` is True where BOTH the reflectance and the wavelength are
        usable.  One mask is applied to both arrays, so they stay aligned.

        Raises ``ValueError`` if the two arrays differ in length (checked again
        here because ``grid`` can be reassigned after construction).
        """
        self._check_alignment()
        wl = np.asarray(self.grid.wavelengths_nm, dtype=float)
        refl = self.reflectance_raw
        keep = ~_invalid_mask(refl) & ~_invalid_mask(wl)
        return wl, refl, keep

    @property
    def n_valid_channels(self) -> int:
        """Channels that survive masking (``len(to_dataframe())``)."""
        return int(self._aligned()[2].sum())

    def to_dataframe(self) -> pd.DataFrame:
        """
        Return the processed spectrum: ``wavelength_nm`` and ``reflectance``.

        Sentinel, NaN and infinite channels are removed.  ``reflectance_raw``
        is not modified.  The result is a new DataFrame each call.
        """
        wl, refl, keep = self._aligned()
        return pd.DataFrame(
            {"wavelength_nm": wl[keep].copy(), "reflectance": refl[keep].copy()}
        ).reset_index(drop=True)

    @property
    def wavelength_range_nm(self) -> tuple[float, float]:
        df = self.to_dataframe()
        return float(df["wavelength_nm"].min()), float(df["wavelength_nm"].max())


# ---------------------------------------------------------------------------
# Filename parsing
# ---------------------------------------------------------------------------
#
# Structure (verified on all 2,457 spectrum files in ASCIIdata_splib07a.zip):
#
#   splib07{a|b}_<body>_<instrument family><variant letters>_<SUFFIX>[.txt]
#
# The tag, instrument and suffix are validated strictly.  The <body> is NOT
# regular: it holds the mineral/material name, the sample ID and any extra
# labels, separated by underscores, and the sample ID is NOT always the second
# token (it is not in 414 of the 2,457 files, e.g. ``Clinochlore_Fe_GDS157``,
# ``Hornblende_Mg_NMNH117329``, ``Topaz_Wigwam_Area_2_#12``).  Names can also be
# several words (``Carbon_Black_GDS68``) or contain no ID at all
# (``Cyanide_Cadmium_Potassium``).  So the sample ID is found by token SHAPE,
# not by position, and ``None`` is returned when nothing matches.

_FILENAME_RE = re.compile(
    r"^(?P<tag>splib07[ab])_"
    r"(?P<body>.+)_"
    r"(?P<instrument>(?P<family>" + "|".join(INSTRUMENT_FAMILIES) + r")(?P<variant>[A-Za-z]+))_"
    r"(?P<suffix>[A-Z]{4})$"
)

# Accession-style sample code: starts with a letter, contains at least one digit,
# and uses only letters, digits, '.' and '-'  (GDS27, HS17.3B, KGa-1, JR2501).
# Tokens that start with a digit (size/grade labels such as 165um, 90C, 5-9s),
# contain '+' or parentheses (mixtures, qualifiers such as (K)) never match.
_ACCESSION_RE = re.compile(r"^(?=[A-Za-z])(?=.*\d)[A-Za-z0-9][A-Za-z0-9.\-]*$")
# Numbered specimen, e.g. "#42".
_HASH_NUMBER_RE = re.compile(r"^#\d+[A-Za-z]?$")


def _is_sample_id_token(token: str) -> bool:
    return bool(_ACCESSION_RE.match(token) or _HASH_NUMBER_RE.match(token))


def parse_spectrum_filename(filename: str) -> dict[str, Any]:
    """
    Parse a splib07 ASCII spectrum filename.

    The filename STRUCTURE is validated (library tag, known instrument family
    plus variant letters, four-capital-letter suffix, no empty segments).  The
    sample ID is the first token after the first that looks like an accession
    code (see ``_ACCESSION_RE``); this is a convention of the USGS naming, not
    a guarantee, so ``sample_id`` is ``None`` when no token qualifies.

    Parameters
    ----------
    filename:
        A bare filename or a path, e.g.
        ``splib07a_Olivine_GDS71.b_Fo91_lt60um_BECKb_AREF.txt``.  Only a
        trailing ``.txt`` is removed, so dots inside sample IDs are safe.

    Returns
    -------
    dict with keys:
        ``spectrum_id``       filename stem
        ``library_tag``       ``splib07a`` or ``splib07b``
        ``specimen_name``     everything between the tag and the instrument
        ``mineral_name``      tokens before the sample ID (whole body if none)
        ``sample_id``         identified sample ID or ``None``
        ``qualifiers``        tuple of tokens after the sample ID, verbatim
        ``spectrometer_code`` e.g. ``BECKb``
        ``instrument_family`` e.g. ``BECK``
        ``instrument_variant``e.g. ``b``
        ``suffix``            e.g. ``AREF``

    Raises
    ------
    ValueError
        If the structure is not a valid splib07 spectrum filename (this
        includes the ``errorbars_for_...`` files, which are not spectra).
    """
    name = re.split(r"[\\/]", str(filename))[-1]
    stem = name[:-4] if name.lower().endswith(".txt") else name

    m = _FILENAME_RE.match(stem)
    if not m:
        raise ValueError(
            f"filename '{filename}' does not match the splib07 spectrum naming "
            "pattern: splib07a_<name...>_<BECK|ASDFR|ASDHR|ASDNG|AVIRIS|NIC4><variant>_<SUFFIX>"
        )

    body = m.group("body")
    tokens = body.split("_")
    if any(t == "" for t in tokens):
        raise ValueError(f"filename '{filename}' contains an empty name segment.")

    sample_idx = next(
        (i for i in range(1, len(tokens)) if _is_sample_id_token(tokens[i])), None
    )
    if sample_idx is None:
        mineral_name, sample_id, qualifiers = body, None, ()
    else:
        mineral_name = "_".join(tokens[:sample_idx])
        sample_id = tokens[sample_idx]
        qualifiers = tuple(tokens[sample_idx + 1:])

    return {
        "spectrum_id": stem,
        "library_tag": m.group("tag"),
        "specimen_name": body,
        "mineral_name": mineral_name,
        "sample_id": sample_id,
        "qualifiers": qualifiers,
        "spectrometer_code": m.group("instrument"),
        "instrument_family": m.group("family"),
        "instrument_variant": m.group("variant"),
        "suffix": m.group("suffix"),
    }


# ---------------------------------------------------------------------------
# Low-level file readers
# ---------------------------------------------------------------------------

def load_ascii_array(path: Path) -> np.ndarray:
    """
    Read a single-column splib07 ASCII data file into a 1-D float64 array.

    The file has one title line followed by one value per line.  Values are
    returned exactly as stored: sentinel, NaN and infinite values are NOT
    filtered here.

    Raises
    ------
    FileNotFoundError
        If the file does not exist.
    ValueError
        If a line is not numeric, the file has more than one column, or it
        holds no numeric data after the title line.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"splib07 data file not found: {path}")

    try:
        with warnings.catch_warnings():
            # numpy warns (rather than raising) on a title-only file; we raise below.
            warnings.filterwarnings(
                "ignore", message="loadtxt: input contained no data", category=UserWarning
            )
            data = np.loadtxt(path, skiprows=ASCII_HEADER_LINES, ndmin=2)
    except ValueError as exc:
        raise ValueError(f"Could not parse numeric data in '{path.name}': {exc}") from exc

    if data.size == 0:
        raise ValueError(f"No numeric data found in '{path.name}' after the title line.")
    if data.shape[1] != 1:
        raise ValueError(
            f"'{path.name}' must contain one value per line; found {data.shape[1]} columns."
        )
    return np.asarray(data[:, 0], dtype=np.float64)


def load_instrument_grid(
    wavelength_file: Path,
    bandpass_file: Path,
    spectrometer_code: str,
) -> InstrumentGrid:
    """
    Load the wavelength positions and FWHM bandpass for one instrument.

    Both arrays are stored in native um and converted to nm.  A grid must be
    fully usable: it is rejected if the two arrays differ in length or hold any
    NaN, infinite or deleted-channel value.
    """
    wavelength_file, bandpass_file = Path(wavelength_file), Path(bandpass_file)
    wavelengths_um = load_ascii_array(wavelength_file)
    fwhm_um = load_ascii_array(bandpass_file)

    if len(wavelengths_um) != len(fwhm_um):
        raise ValueError(
            f"Wavelength array length ({len(wavelengths_um)}) does not match "
            f"FWHM array length ({len(fwhm_um)}) for instrument '{spectrometer_code}'."
        )

    for label, path, arr in (
        ("wavelength", wavelength_file, wavelengths_um),
        ("bandpass (FWHM)", bandpass_file, fwhm_um),
    ):
        bad = _invalid_mask(arr)
        if bad.any():
            raise ValueError(
                f"{label} file '{path.name}' has {int(bad.sum())} non-finite or "
                f"deleted-channel value(s) (first at index {int(np.argmax(bad))}); "
                "an instrument grid must be fully finite."
            )

    return InstrumentGrid(
        spectrometer_code=spectrometer_code,
        wavelengths_um=wavelengths_um,
        fwhm_um=fwhm_um,
        wavelengths_nm=wavelengths_um * NATIVE_TO_NM_FACTOR,
        fwhm_nm=fwhm_um * NATIVE_TO_NM_FACTOR,
    )


# ---------------------------------------------------------------------------
# High-level spectrum loader
# ---------------------------------------------------------------------------

def load_spectrum(
    spectrum_file: Path,
    grid: InstrumentGrid,
    chapter: str = "",
) -> Splib07Spectrum:
    """
    Load a single splib07 spectrum from its ASCII file.

    ``reflectance_raw`` keeps the values exactly as read (sentinel, NaN and
    infinity included).  Call ``.to_dataframe()`` for the masked, aligned
    representation.

    Parameters
    ----------
    spectrum_file:
        Path to the spectrum ``.txt`` file.  Its name must be a valid splib07
        spectrum filename.
    grid:
        The instrument grid for this spectrometer (``load_instrument_grid``).
    chapter:
        Archive chapter name for provenance tracking.

    Raises
    ------
    FileNotFoundError, ValueError
        If the file is missing, malformed, its name is not a valid splib07
        spectrum filename, or the number of reflectance values differs from
        the number of grid channels (the spectrum cannot be safely aligned to
        the wavelengths; nothing is truncated or padded).
    """
    spectrum_file = Path(spectrum_file)
    meta = parse_spectrum_filename(spectrum_file.name)
    reflectance_raw = load_ascii_array(spectrum_file)

    # Splib07Spectrum rejects a length mismatch with a ValueError naming this file.
    return Splib07Spectrum(
        spectrum_id=meta["spectrum_id"],
        mineral_name=meta["mineral_name"],
        sample_id=meta["sample_id"],
        spectrometer_code=meta["spectrometer_code"],
        spectrometer_description=SPECTROMETER_CODES.get(
            meta["spectrometer_code"], meta["spectrometer_code"]
        ),
        chapter=chapter,
        source_file=spectrum_file.resolve(),
        reflectance_raw=reflectance_raw,
        grid=grid,
    )
