"""
Beckman-only mineral reference catalogue for the Spectra prototype.

Each entry points to one real spectrum inside the official USGS Spectral
Library Version 7 archive ``ASCIIdata_splib07a.zip`` (Kokaly et al., 2017,
https://doi.org/10.3133/ds1035; data release https://doi.org/10.5066/F7RR1WDJ).

What is and is not recorded here
--------------------------------
* Filenames, sample IDs, instrument variants, archive record numbers and
  archive titles were read from the real archive and are checked against it by
  ``tests/test_usgs_integration.py``.
* Labels such as ``Fo91``, ``(K)``, ``(wxl)`` and ``(Selenite)`` are reproduced
  VERBATIM from the filename.  The ASCII archive contains no metadata files, so
  their meaning is not defined there and is not interpreted here.
* The archive does not state whether any of these samples is natural or
  synthetic, nor their crystallinity or grain size.  None of that is claimed.
* No spectral values are stored in this module.

``mars_context`` strings are short background notes written from recall.  The
cited papers have not been re-checked as part of this project; treat them as
pointers, not verified claims.

The Beckman wavelength/bandpass grid is shared by variants a, b and c: the
archive provides a single Beckman grid and does not document the variant letter.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.data.usgs_schema import CHAPTER_MINERALS, ZIP_ROOT

ORIGIN_UNKNOWN = "unknown (not stated in the ASCII archive)"


@dataclass(frozen=True)
class MineralEntry:
    """
    A pointer to one spectrum in the splib07 ASCII archive, plus provenance.

    Attributes
    ----------
    key:
        Short machine-readable identifier used within Spectra.
    display_name:
        Name for the UI.
    mineral_class:
        Broad mineralogical class of the named mineral (general classification,
        not a statement about the sample).
    splib07_filename:
        Exact filename inside ``<ZIP_ROOT>/<CHAPTER_MINERALS>/``.
    sample_id:
        Sample identifier as it appears in the filename (second token).
    spectrometer_code:
        Instrument code with variant letter, e.g. ``BECKb``.
    archive_record:
        The ``Record=`` number in the file's title line.
    archive_title:
        The file's title line with the ``splib07a Record=N:`` prefix removed and
        whitespace collapsed.
    composition_label:
        Composition label from the filename, verbatim, or None if absent.
    other_labels:
        Any other filename labels, verbatim (e.g. size/qualifier tokens).
    origin:
        Natural/synthetic origin.  ``ORIGIN_UNKNOWN`` unless the archive says.
    mars_context:
        Background note (see module docstring).
    uncertainty_notes:
        Explicit statements of what is not known or not verified.
    """

    key: str
    display_name: str
    mineral_class: str
    splib07_filename: str
    sample_id: str
    spectrometer_code: str
    archive_record: int
    archive_title: str
    composition_label: str | None
    other_labels: tuple[str, ...]
    origin: str
    mars_context: str
    uncertainty_notes: tuple[str, ...]

    @property
    def zip_member(self) -> str:
        """Full path of the spectrum file inside the ZIP."""
        return f"{ZIP_ROOT}/{CHAPTER_MINERALS}/{self.splib07_filename}"


_LABEL_NOTE = (
    "Filename labels are reproduced verbatim; their meaning is not defined in the "
    "ASCII archive and is not interpreted here."
)
_ORIGIN_NOTE = (
    "Natural vs synthetic origin, crystallinity and grain size are not stated in "
    "the ASCII archive and are not claimed."
)

# ---------------------------------------------------------------------------
# Catalogue: eight Beckman AREF spectra (provisional MVP set)
# ---------------------------------------------------------------------------

CATALOGUE: dict[str, MineralEntry] = {
    "hematite_gds27": MineralEntry(
        key="hematite_gds27",
        display_name="Hematite (GDS27)",
        mineral_class="Oxide",
        splib07_filename="splib07a_Hematite_GDS27_BECKa_AREF.txt",
        sample_id="GDS27",
        spectrometer_code="BECKa",
        archive_record=4865,
        archive_title="Hematite GDS27 BECKa AREF",
        composition_label=None,
        other_labels=(),
        origin=ORIGIN_UNKNOWN,
        mars_context=(
            "Hematite has been reported on Mars from orbital and in-situ data "
            "(e.g. Christensen et al. 2004, Science 306, Meridiani Planum)."
        ),
        uncertainty_notes=(
            _ORIGIN_NOTE,
            "10 other Beckman hematite spectra exist (e.g. GDS69.a-g size-labelled "
            "series, WS161, HS45.3, FE2602); this one was chosen provisionally.",
        ),
    ),
    "olivine_gds71b": MineralEntry(
        key="olivine_gds71b",
        display_name="Olivine (GDS71.b)",
        mineral_class="Silicate (nesosilicate)",
        splib07_filename="splib07a_Olivine_GDS71.b_Fo91_lt60um_BECKb_AREF.txt",
        sample_id="GDS71.b",
        spectrometer_code="BECKb",
        archive_record=8125,
        archive_title="Olivine GDS71.b Fo91 <60um BECKb AREF",
        composition_label="Fo91",
        other_labels=("lt60um",),
        origin=ORIGIN_UNKNOWN,
        mars_context=(
            "Olivine-bearing units have been reported on Mars from orbital data "
            "(e.g. Hoefen et al. 2003, Science 302, Nili Fossae)."
        ),
        uncertainty_notes=(
            _LABEL_NOTE,
            "'Fo91' is a label in the filename/title; the composition measurement "
            "behind it is not part of this archive.",
            _ORIGIN_NOTE,
            "This sample has 13 deleted channels (3 near 0.21-0.22 um, 10 at "
            "2.688-2.976 um), more than most catalogue entries.",
            "GDS71.a (Fo91, '65um') is the sibling Beckman spectrum; GDS70.a-d are "
            "labelled Fo89, not Fo91.",
        ),
    ),
    "enstatite_nmnh128288": MineralEntry(
        key="enstatite_nmnh128288",
        display_name="Enstatite (NMNH128288)",
        mineral_class="Silicate (inosilicate, pyroxene)",
        splib07_filename="splib07a_Enstatite_NMNH128288_BECKc_AREF.txt",
        sample_id="NMNH128288",
        spectrometer_code="BECKc",
        archive_record=3859,
        archive_title="Enstatite NMNH128288 BECKc AREF",
        composition_label=None,
        other_labels=(),
        origin=ORIGIN_UNKNOWN,
        mars_context=(
            "Pyroxene has been reported in the Martian crust from orbital data "
            "(e.g. Mustard et al. 2005, Science 307)."
        ),
        uncertainty_notes=(
            _ORIGIN_NOTE,
            "UNRESOLVED: whether an Fe-bearing orthopyroxene (Bronzite HS9.3B, "
            "BECKc, Record 2033; Hypersthene NMNHC2368, BECKb, Record 5268; or the "
            "Hypersthene PYX02.a-h BECKc series) is a better Mars-relevant "
            "reference cannot be decided from this archive, which carries no "
            "compositions. This enstatite is the only Beckman enstatite.",
        ),
    ),
    "labradorite_hs17_3b": MineralEntry(
        key="labradorite_hs17_3b",
        display_name="Labradorite (HS17.3B)",
        mineral_class="Silicate (tectosilicate, plagioclase)",
        splib07_filename="splib07a_Labradorite_HS17.3B_BECKc_AREF.txt",
        sample_id="HS17.3B",
        spectrometer_code="BECKc",
        archive_record=6257,
        archive_title="Labradorite HS17.3B BECKc AREF",
        composition_label=None,
        other_labels=(),
        origin=ORIGIN_UNKNOWN,
        mars_context=(
            "Plagioclase feldspar has been reported on Mars, mainly from "
            "thermal-infrared (TES) observations."
        ),
        uncertainty_notes=(
            _ORIGIN_NOTE,
            "This is the only Beckman labradorite. It has one deleted channel at "
            "0.843 um in addition to two at the short-wavelength end.",
            "Plagioclase generally shows few strong VNIR absorptions, so this "
            "entry may be of limited use for VNIR discrimination (general "
            "expectation; not tested on this spectrum).",
        ),
    ),
    "jarosite_jr2501": MineralEntry(
        key="jarosite_jr2501",
        display_name="Jarosite (JR2501)",
        mineral_class="Sulfate",
        splib07_filename="splib07a_Jarosite_JR2501_(K)_BECKb_AREF.txt",
        sample_id="JR2501",
        spectrometer_code="BECKb",
        archive_record=5820,
        archive_title="Jarosite JR2501 (K) BECKb AREF",
        composition_label="(K)",
        other_labels=(),
        origin=ORIGIN_UNKNOWN,
        mars_context=(
            "Jarosite has been reported at Meridiani Planum from Opportunity "
            "Moessbauer data (Klingelhoefer et al. 2004, Science 306)."
        ),
        uncertainty_notes=(
            _LABEL_NOTE,
            "NATURAL/SYNTHETIC ORIGIN IS UNKNOWN. Do not describe this sample as "
            "natural. Four other Beckman jarosite spectra (GDS98, GDS99, GDS100, "
            "GDS101) are labelled 'Syn'; this one is not, which does not establish "
            "that it is natural.",
            "Chosen provisionally; GDS99 'K_200C_Syn' (BECKa) was the earlier "
            "candidate.",
        ),
    ),
    "kaolinite_kga1": MineralEntry(
        key="kaolinite_kga1",
        display_name="Kaolinite (KGa-1)",
        mineral_class="Silicate (phyllosilicate)",
        splib07_filename="splib07a_Kaolinite_KGa-1_(wxl)_BECKb_AREF.txt",
        sample_id="KGa-1",
        spectrometer_code="BECKb",
        archive_record=6043,
        archive_title="Kaolinite KGa-1 (wxl) BECKb AREF",
        composition_label=None,
        other_labels=("(wxl)",),
        origin=ORIGIN_UNKNOWN,
        mars_context=(
            "Kaolinite-group minerals have been reported on Mars from CRISM data "
            "(e.g. Mustard et al. 2008, Nature 454)."
        ),
        uncertainty_notes=(
            _LABEL_NOTE,
            "'(wxl)' must NOT be read as a crystallinity statement; the archive "
            "does not define it.",
            _ORIGIN_NOTE,
        ),
    ),
    "montmorillonite_swy1": MineralEntry(
        key="montmorillonite_swy1",
        display_name="Montmorillonite (SWy-1)",
        mineral_class="Silicate (phyllosilicate, smectite)",
        splib07_filename="splib07a_Montmorillonite_SWy-1_BECKb_AREF.txt",
        sample_id="SWy-1",
        spectrometer_code="BECKb",
        archive_record=7333,
        archive_title="Montmorillonite SWy-1 BECKb AREF",
        composition_label=None,
        other_labels=(),
        origin=ORIGIN_UNKNOWN,
        mars_context=(
            "Smectite-group phyllosilicates have been reported on Mars from OMEGA "
            "and CRISM data (e.g. Poulet et al. 2005, Nature 438; Bibring et al. "
            "2006, Science 312), predominantly Fe/Mg-bearing varieties."
        ),
        uncertainty_notes=(
            "NOT representative of Martian Fe/Mg smectites. Montmorillonite is an "
            "Al-rich smectite species; Fe/Mg smectites such as nontronite and "
            "saponite are different minerals. This entry is a montmorillonite "
            "reference only.",
            _ORIGIN_NOTE,
        ),
    ),
    "gypsum_hs333_3b": MineralEntry(
        key="gypsum_hs333_3b",
        display_name="Gypsum (HS333.3B)",
        mineral_class="Sulfate",
        splib07_filename="splib07a_Gypsum_HS333.3B_(Selenite)_BECKa_AREF.txt",
        sample_id="HS333.3B",
        spectrometer_code="BECKa",
        archive_record=4570,
        archive_title="Gypsum HS333.3B (Selenite) BECKa AREF",
        composition_label=None,
        other_labels=("(Selenite)",),
        origin=ORIGIN_UNKNOWN,
        mars_context=(
            "Gypsum has been reported on Mars from OMEGA data in the north polar "
            "dunes (Langevin et al. 2005, Science 307)."
        ),
        uncertainty_notes=(
            _LABEL_NOTE,
            _ORIGIN_NOTE,
            "SU2202 (BECKa) is the only other Beckman gypsum. HS333.3B was chosen "
            "provisionally because the same sample also appears in the ASD and "
            "Nicolet files (not used here).",
        ),
    ),
}


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def get_entry(key: str) -> MineralEntry:
    """
    Retrieve a catalogue entry by its key.

    Raises
    ------
    KeyError
        If the key is not in the catalogue.
    """
    if key not in CATALOGUE:
        raise KeyError(
            f"Mineral key '{key}' not found in catalogue. "
            f"Available keys: {list(CATALOGUE.keys())}"
        )
    return CATALOGUE[key]


def list_minerals() -> list[str]:
    """Return all mineral display names in catalogue order."""
    return [entry.display_name for entry in CATALOGUE.values()]


def list_keys() -> list[str]:
    """Return all catalogue keys."""
    return list(CATALOGUE.keys())
