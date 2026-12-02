"""
Build the small reference archive used for deployment.

Spectra reads only 10 files from the USGS splib07 ASCII archive: the 8 catalogue
spectra and the Beckman wavelength and bandpass grids. This script copies
exactly those members, byte for byte and at the same paths, from the full
archive into a small ZIP, so the existing loader reads it unchanged
(set SPECTRA_SPLIB07_ZIP to it). It also writes a manifest with the SHA-256 of
every member and of the source archive.

USGS Spectral Library Version 7 is U.S. public domain (17 U.S.C. 105);
redistribution is permitted and attribution is given in the manifest and README.

Usage (from the project root, with the full archive installed):
    python scripts/build_reference_subset.py
"""

from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data.catalogue import CATALOGUE  # noqa: E402
from src.data.usgs_schema import USGS_CITATION, USGS_LICENSE, ZIP_ROOT  # noqa: E402
from src.spectral.references import GRID_FILES, default_archive_path  # noqa: E402

OUT_DIR = ROOT / "Data" / "reference_subset"
OUT_ZIP = OUT_DIR / "ASCIIdata_splib07a_subset.zip"
MANIFEST = OUT_DIR / "MANIFEST.json"
# Fixed timestamp so rebuilding from the same source gives an identical ZIP.
FIXED_DATE = (2017, 1, 1, 0, 0, 0)


def members() -> list[str]:
    names = [f"{ZIP_ROOT}/{name}" for pair in GRID_FILES.values() for name in pair]
    names += [entry.zip_member for entry in CATALOGUE.values()]
    return names


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    source = default_archive_path()
    if not source.is_file():
        print(f"Full archive not found ({source.name}). See Data/README.md.", file=sys.stderr)
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    entries = []
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(OUT_ZIP, "w", zipfile.ZIP_DEFLATED) as dst:
        for name in members():
            data = src.read(name)                      # KeyError if a member is missing: fail loudly
            info = zipfile.ZipInfo(name, date_time=FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            dst.writestr(info, data)
            entries.append({"member": name, "bytes": len(data), "sha256": sha256(data)})
    manifest = {
        "description": "Byte-identical subset of the USGS splib07a ASCII archive: the members Spectra reads.",
        "source_archive": source.name,
        "source_archive_sha256": sha256(source.read_bytes()),
        "subset_archive": OUT_ZIP.name,
        "members": entries,
        "citation": USGS_CITATION,
        "license": USGS_LICENSE,
        "rebuild": "python scripts/build_reference_subset.py",
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_ZIP.relative_to(ROOT)} ({OUT_ZIP.stat().st_size:,} bytes, {len(entries)} members)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
