"""
Exceptions for EXPECTED comparison failures.

``match()`` excludes a reference (and records why) only when one of these is
raised.  Any other exception - a ``TypeError``, an ``AttributeError``, a plain
``ValueError`` from a programming mistake, or a bad ``MatchConfig`` - is not a
property of the data and propagates to the caller instead of being disguised as
an exclusion.

All subclass ``ValueError`` so existing ``except ValueError`` callers keep working.
"""

from __future__ import annotations


class ComparisonError(ValueError):
    """Base class: this unknown/reference pair cannot be given a meaningful score."""


class GridMismatchError(ComparisonError):
    """The two spectra are not on the same wavelength grid (resample explicitly first)."""


class InsufficientOverlapError(ComparisonError):
    """Too few channels valid in both spectra, or too narrow a wavelength span."""


class PreprocessingUndefinedError(ComparisonError):
    """A requested preprocessing step is undefined for this data
    (e.g. normalisation by a zero or negative scale, non-positive continuum)."""


class ScoreUndefinedError(ComparisonError):
    """The comparison score is undefined or non-finite for this data
    (e.g. spectral angle of an all-zero spectrum)."""
