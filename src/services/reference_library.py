"""
Framework-independent access to the USGS reference spectra.

Moved from ``src/ui/services.py`` (Stage 1).  Behaviour is unchanged:

* the archive location is ``default_archive_path()`` unless one is given;
* a missing archive is an EXPECTED situation, reported as a ``ReferenceLoad``
  with ``references=None`` and a message;
* every other failure (corrupt ZIP, parser error, unknown instrument family)
  propagates, so programming or data errors are never disguised.

Caching: ``load_references`` is cached per archive path with
``functools.lru_cache``.  Only successful loads are cached (``lru_cache`` does
not cache exceptions), so installing the archive later works without a
restart.  The cached tuple holds immutable ``Spectrum`` objects (read-only
arrays), so sharing it between sessions or requests is safe.  Extraction is
done by ``load_catalogue_references`` inside its own ``TemporaryDirectory``,
which is removed after loading; concurrent first loads each use a separate
directory.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable

from src.services.messages import missing_archive_message as _missing_archive_message
from src.spectral.references import default_archive_path, load_catalogue_references
from src.spectral.spectrum import Spectrum

__all__ = [
    "ReferenceLoad", "load_references", "get_reference_library",
    "missing_archive_message", "clear_reference_cache",
]


@dataclass(frozen=True)
class ReferenceLoad:
    """References, or ``None`` with an explanation of what is missing."""

    references: tuple[Spectrum, ...] | None
    archive_path: Path
    message: str | None = None

    @property
    def available(self) -> bool:
        return self.references is not None


def missing_archive_message(path: Path | str | None = None) -> str:
    """Explain that the archive is missing (default: the configured location)."""
    return _missing_archive_message(default_archive_path() if path is None else path)


@lru_cache(maxsize=8)
def load_references(archive_path: str) -> tuple[Spectrum, ...]:
    """
    Load every catalogue reference from the archive at ``archive_path`` (cached).

    Raises ``FileNotFoundError`` if the archive does not exist; other errors
    from the loader propagate unchanged.
    """
    return tuple(load_catalogue_references(archive_path=archive_path))


def clear_reference_cache() -> None:
    """Forget cached references (e.g. after replacing the archive file)."""
    load_references.cache_clear()


def get_reference_library(
    archive_path: str | os.PathLike | None = None,
    *,
    loader: Callable[[str], tuple[Spectrum, ...]] | None = None,
) -> ReferenceLoad:
    """
    Load the catalogue references once per archive path.

    ``loader`` lets a frontend wrap the cached loader (Streamlit adds its
    spinner this way); it must behave like ``load_references``.
    """
    path = default_archive_path() if archive_path is None else Path(archive_path)
    if not path.is_file():
        return ReferenceLoad(None, path, missing_archive_message(path))
    try:
        refs = (loader or load_references)(str(path))
    except FileNotFoundError:          # removed between the check and the read
        return ReferenceLoad(None, path, missing_archive_message(path))
    return ReferenceLoad(refs, path)
