"""
Serve the React production build from the API (optional single-service deployment).

* Real files (``/assets/index-abc.js``, ``/spectra-icon-dark.svg``) are served as is.
* Client-side routes (``/explore``, ``/analyse/spectrum``) return ``index.html``,
  so refreshing any page or opening a deep link works.
* A missing file with an extension (``/assets/missing.js``) is a real 404, not
  ``index.html``, so broken asset references are visible.
* Anything under ``/api`` is never answered with the frontend: unknown API paths
  get the API's JSON 404.
"""

from __future__ import annotations

from pathlib import Path

from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles
from starlette.types import Scope


class SpaStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope):
        rel = path.replace("\\", "/")            # StaticFiles uses OS separators
        if rel == "api" or rel.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            last = rel.rsplit("/", 1)[-1]
            if exc.status_code != 404 or "." in last:
                raise
            return await super().get_response("index.html", scope)


def spa_files(directory: str) -> SpaStaticFiles:
    """Validate the build directory and return the static app."""
    root = Path(directory)
    if not (root / "index.html").is_file():
        raise RuntimeError(
            f"SPECTRA_WEB_DIST is set but {root.name or directory!r} contains no index.html. "
            "Run `npm run build` in web/ first, or unset SPECTRA_WEB_DIST to serve the API only."
        )
    return SpaStaticFiles(directory=str(root), html=True)
