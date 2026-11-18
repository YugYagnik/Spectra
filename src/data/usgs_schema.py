"""
Constants, sentinel values and archive layout for the USGS Spectral Library
Version 7 (splib07), measured-spectra ASCII archive ``ASCIIdata_splib07a.zip``.

Every path and filename below was read from the real archive (not assumed).
Facts that came from the USGS data-release description rather than from the
files themselves are marked "(DS1035)" or "(data release)".

Source:
    Kokaly, R.F., et al. (2017), USGS Spectral Library Version 7:
    U.S. Geological Survey Data Series 1035, 61 p.
    https://doi.org/10.3133/ds1035
Data release:
    https://doi.org/10.5066/F7RR1WDJ
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Deleted-channel sentinel
# ---------------------------------------------------------------------------

# (data release) deleted channels are marked with -1.23e34.  Values are stored
# in single precision, so a small tolerance band is used for the comparison.
DELETED_CHANNEL_SENTINEL: float = -1.23e34
DELETED_CHANNEL_LOWER: float = -1.23001e34
DELETED_CHANNEL_UPPER: float = -1.22999e34

# ---------------------------------------------------------------------------
# Wavelength units
# ---------------------------------------------------------------------------

# Wavelength and bandpass files in this archive are in MICROMETRES (the file
# titles say "microns").  Spectra's internal unit is nanometres.
NATIVE_WAVELENGTH_UNIT = "micrometres"
NATIVE_TO_NM_FACTOR: float = 1000.0

# ---------------------------------------------------------------------------
# Archive layout (verified against ASCIIdata_splib07a.zip, 3,147 files)
# ---------------------------------------------------------------------------

# Default location of the downloaded archive, relative to the project root.
# It is NOT committed to Git (see .gitignore).  Tests may override it with the
# SPECTRA_SPLIB07_ZIP environment variable.
ARCHIVE_ZIP_RELPATH = "Data/usgs_splib07/ASCIIdata/ASCIIdata_splib07a.zip"
ARCHIVE_ZIP_ENV_VAR = "SPECTRA_SPLIB07_ZIP"

# Single top-level folder inside the ZIP.
ZIP_ROOT = "ASCIIdata_splib07a"

# Chapter folders sit directly under ZIP_ROOT.
CHAPTER_MINERALS = "ChapterM_Minerals"

# Spectrum files are named splib07a_<title>_<instrument><variant>_AREF.txt
MEASURED_SAMPLING_TAG = "splib07a"
REFLECTANCE_SUFFIX = "AREF"  # absolute reflectance

# Each ASCII data file starts with exactly one title line, then one value per
# line.  Verified: every file used here parsed to exactly 480 floats after
# skipping one line.
ASCII_HEADER_LINES: int = 1

# ---------------------------------------------------------------------------
# Instrument families in spectrum filenames (verified)
# ---------------------------------------------------------------------------

# Every one of the 2,457 spectrum files under the Chapter* folders ends with
# ``_<family><variant>_<SUFFIX>.txt`` where <family> is one of these six and
# <variant> is one or more letters (e.g. BECKb, ASDFRa, NIC4bbb, AVIRISb).
# Suffixes seen: AREF, RREF, TRAN, RTGC (always four capital letters).
# A filename with any other instrument family is rejected by the parser rather
# than guessed at.
INSTRUMENT_FAMILIES: tuple[str, ...] = ("ASDFR", "ASDHR", "ASDNG", "AVIRIS", "BECK", "NIC4")

# ---------------------------------------------------------------------------
# Beckman grid (shared by all Beckman spectra: variants a, b and c)
# ---------------------------------------------------------------------------

# Grid files live directly under ZIP_ROOT.  The archive provides ONE Beckman
# wavelength file and ONE Beckman bandpass file; there are no per-variant grids.
BECKMAN_WAVELENGTH_FILE = "splib07a_Wavelengths_BECK_Beckman_0.2-3.0_microns.txt"
BECKMAN_BANDPASS_FILE = "splib07a_Bandpass_(FWHM)_BECK_Beckman_in_microns.txt"

# Verified properties of the Beckman grid:
#   480 channels; wavelengths 0.2051-2.9760 um; strictly increasing;
#   NOT uniformly spaced (step 0.0016-0.032 um); bandpass (FWHM) 0.0008-0.032 um.
BECKMAN_N_CHANNELS: int = 480

# ---------------------------------------------------------------------------
# Instrument codes as they appear in filenames
# ---------------------------------------------------------------------------

# Only the Beckman codes used by the prototype catalogue are described.  The
# archive does not define what the trailing variant letter (a/b/c) means, so
# the descriptions say so instead of guessing.  Unknown codes fall back to the
# raw code in the loader.
_BECKMAN_DESC = (
    "Beckman 5270 (0.2-3 um); variant letter '{v}' not defined in the ASCII archive"
)
SPECTROMETER_CODES: dict[str, str] = {
    "BECKa": _BECKMAN_DESC.format(v="a"),
    "BECKb": _BECKMAN_DESC.format(v="b"),
    "BECKc": _BECKMAN_DESC.format(v="c"),
}

# ---------------------------------------------------------------------------
# Attribution strings for display in the UI
# ---------------------------------------------------------------------------

USGS_CITATION = (
    "Kokaly, R.F., Clark, R.N., Swayze, G.A., Livo, K.E., Hoefen, T.M., "
    "Pearson, N.C., Wise, R.A., Benzel, W.M., Lowers, H.A., Driscoll, R.L., "
    "and Klein, A.J., 2017, USGS Spectral Library Version 7: "
    "U.S. Geological Survey Data Series 1035, 61 p., "
    "https://doi.org/10.3133/ds1035. "
    "Data release: https://doi.org/10.5066/F7RR1WDJ"
)

USGS_LICENSE = (
    "U.S. public domain (17 U.S.C. 105). "
    "USGS data are freely usable; attribution is requested but not legally required."
)
