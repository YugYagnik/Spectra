"""API settings.  Values can be overridden with environment variables."""

from __future__ import annotations

import os

API_TITLE = "Spectra API"
API_VERSION = "0.1.0"          # version of this HTTP API implementation
API_PREFIX_V1 = "/api/v1"      # versioned routes; /api/health is unversioned

#: Upload size limit in bytes.  A typical reflectance CSV (a few thousand rows)
#: is well under 200 kB.  Override with SPECTRA_API_MAX_UPLOAD_BYTES.
DEFAULT_MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_UPLOAD_ENV_VAR = "SPECTRA_API_MAX_UPLOAD_BYTES"

ALLOWED_EXTENSIONS = (".csv",)
#: Browsers and tools label CSV files inconsistently, so several types are
#: accepted.  The content itself is always checked by the CSV loader.
ALLOWED_CONTENT_TYPES = frozenset({
    "text/csv", "application/csv", "text/plain", "application/vnd.ms-excel",
    "application/octet-stream",
})


def max_upload_bytes() -> int:
    """The configured upload limit (read on every request, so it can be changed in tests)."""
    raw = os.environ.get(MAX_UPLOAD_ENV_VAR)
    if raw is None:
        return DEFAULT_MAX_UPLOAD_BYTES
    value = int(raw)
    if value <= 0:
        raise ValueError(f"{MAX_UPLOAD_ENV_VAR} must be a positive number of bytes.")
    return value
