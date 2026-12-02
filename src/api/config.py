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


#: Allowance on top of the file limit for the other multipart form fields and
#: boundaries in an upload request.
REQUEST_OVERHEAD_BYTES = 64 * 1024


def max_request_bytes() -> int:
    """Largest request body accepted before any of it is read."""
    return max_upload_bytes() + REQUEST_OVERHEAD_BYTES


# -- cross-origin requests --------------------------------------------------------

#: Comma-separated browser origins allowed to call the API from another site,
#: e.g. "https://spectra.example.org,http://localhost:5173". Unset or empty: no
#: CORS headers are sent (same-origin use, such as the Vite proxy or the
#: single-service deployment, does not need them).
CORS_ORIGINS_ENV_VAR = "SPECTRA_CORS_ORIGINS"


def cors_origins() -> list[str]:
    """Allowed origins, validated. Raises ValueError on a malformed entry."""
    raw = os.environ.get(CORS_ORIGINS_ENV_VAR, "")
    origins: list[str] = []
    for item in raw.split(","):
        origin = item.strip().rstrip("/")      # browsers never send a trailing slash
        if not origin:
            continue
        if origin != "*" and not origin.startswith(("http://", "https://")):
            raise ValueError(
                f"{CORS_ORIGINS_ENV_VAR}: {item.strip()!r} is not an origin; use e.g. "
                "https://example.org (scheme and host, no path) or *.")
        if origin != "*" and "/" in origin.split("://", 1)[1]:
            raise ValueError(f"{CORS_ORIGINS_ENV_VAR}: {item.strip()!r} must not contain a path.")
        origins.append(origin)
    return origins


# -- serving the built frontend -----------------------------------------------------

#: Path to the React production build (web/dist). When set, the API also serves
#: the frontend, so one service hosts the whole app. Unset: API only.
WEB_DIST_ENV_VAR = "SPECTRA_WEB_DIST"


def web_dist_dir() -> str | None:
    value = os.environ.get(WEB_DIST_ENV_VAR, "").strip()
    return value or None
