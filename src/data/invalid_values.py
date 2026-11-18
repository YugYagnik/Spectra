"""
Single source of truth for detecting invalid measurement values.

A value is invalid if it is:
  * the USGS deleted-channel sentinel (-1.23e34, matched within a narrow band so
    single-precision rounding of the sentinel is still caught), or
  * NaN, +inf or -inf.

Used by ``src.data.usgs_loader`` (loading) and ``src.spectral`` (analysis).
This module depends only on ``src.data.usgs_schema`` constants, so importing it
cannot create a circular import.
"""

from __future__ import annotations

import numpy as np

from src.data.usgs_schema import DELETED_CHANNEL_LOWER, DELETED_CHANNEL_UPPER

__all__ = ["deleted_channel_mask", "nonfinite_mask", "invalid_value_mask"]


def deleted_channel_mask(values) -> np.ndarray:
    """
    True where a value is the USGS deleted-channel sentinel.

    ``DELETED_CHANNEL_LOWER <= value <= DELETED_CHANNEL_UPPER``.  NaN and
    +/-inf are never inside the band.
    """
    arr = np.asarray(values, dtype=float)
    with np.errstate(invalid="ignore"):
        return (arr >= DELETED_CHANNEL_LOWER) & (arr <= DELETED_CHANNEL_UPPER)


def nonfinite_mask(values) -> np.ndarray:
    """True where a value is NaN, +inf or -inf."""
    return ~np.isfinite(np.asarray(values, dtype=float))


def invalid_value_mask(values) -> np.ndarray:
    """True where a value is the deleted-channel sentinel, NaN, +inf or -inf."""
    return deleted_channel_mask(values) | nonfinite_mask(values)
