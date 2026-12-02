"""
Request dependencies.

``reference_library`` returns the shared, cached reference library.  Tests
replace it with ``app.dependency_overrides[reference_library]``.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from fastapi import UploadFile

from src.api import config
from src.api.errors import FILE_TOO_LARGE, UNSUPPORTED_FILE_TYPE, ApiError
from src.services.reference_library import ReferenceLoad, get_reference_library, missing_archive_message
from src.spectral.references import PROJECT_ROOT


def public_archive_location(path: Path) -> str:
    """
    Where the archive was expected, safe to show to any client.

    Inside the project: the relative path (e.g. Data/usgs_splib07/...zip), which
    is already public in the README. Elsewhere: the file name only, so server
    directory names (user names, mount points) are never revealed.
    """
    try:
        return Path(path).resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return Path(path).name


def reference_library() -> ReferenceLoad:
    """
    The USGS reference library (loaded once per archive path, then cached).

    When the archive is missing, the message is rebuilt without the server's
    absolute path; the local Streamlit app keeps the full path for its user.
    """
    load = get_reference_library()
    if load.available:
        return load
    return replace(load, message=missing_archive_message(public_archive_location(load.archive_path)))


def read_csv_upload(file: UploadFile) -> tuple[bytes, str | None]:
    """
    Check the upload's name, declared type and size, and return its bytes.

    The CONTENT is not judged here: the shared workflow's CSV loader does that,
    exactly as for the Streamlit app.
    """
    name = file.filename or None
    if not name or not name.lower().endswith(config.ALLOWED_EXTENSIONS):
        raise ApiError(415, UNSUPPORTED_FILE_TYPE,
                       "Only CSV files (.csv) can be analysed.",
                       [f"received file name: {name!r}"])
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type and content_type not in config.ALLOWED_CONTENT_TYPES:
        raise ApiError(415, UNSUPPORTED_FILE_TYPE,
                       "The file was not sent as CSV or plain text.",
                       [f"received content type: {content_type!r}",
                        f"accepted: {sorted(config.ALLOWED_CONTENT_TYPES)}"])
    limit = config.max_upload_bytes()
    content = file.file.read(limit + 1)
    if len(content) > limit:
        raise ApiError(413, FILE_TOO_LARGE,
                       f"The file is larger than the {limit:,} byte limit.",
                       [f"limit_bytes: {limit}"])
    return content, name
