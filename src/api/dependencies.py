"""
Request dependencies.

``reference_library`` returns the shared, cached reference library.  Tests
replace it with ``app.dependency_overrides[reference_library]``.
"""

from __future__ import annotations

from fastapi import UploadFile

from src.api import config
from src.api.errors import FILE_TOO_LARGE, UNSUPPORTED_FILE_TYPE, ApiError
from src.services.reference_library import ReferenceLoad, get_reference_library


def reference_library() -> ReferenceLoad:
    """The USGS reference library (loaded once per archive path, then cached)."""
    return get_reference_library()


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
