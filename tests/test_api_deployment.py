"""
Deployment and security configuration of the FastAPI app.

Covers CORS settings, the request-size guard, public (path-free) error
messages, serving the built frontend with client-side routing, and the
deployment reference subset.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.api import config
from src.api.dependencies import public_archive_location, reference_library
from src.api.main import create_app
from src.services.reference_library import ReferenceLoad, clear_reference_cache
from src.spectral.references import PROJECT_ROOT, default_archive_path, load_catalogue_references

ROOT = Path(__file__).resolve().parents[1]
SUBSET = ROOT / "Data" / "reference_subset" / "ASCIIdata_splib07a_subset.zip"
CSV = b"wavelength_nm,reflectance\n400,0.1\n500,0.2\n600,0.3\n"
GOOD_ORIGIN = "https://spectra.example.org"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for var in (config.CORS_ORIGINS_ENV_VAR, config.WEB_DIST_ENV_VAR, config.MAX_UPLOAD_ENV_VAR):
        monkeypatch.delenv(var, raising=False)


def _error(r, status, code):
    assert r.status_code == status, r.text
    err = r.json()["error"]
    assert err["status"] == status and err["code"] == code
    return err


# -- CORS -------------------------------------------------------------------------

class TestCors:
    def _preflight(self, client, origin):
        return client.options("/api/v1/spectra/inspect", headers={
            "Origin": origin, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type"})

    def test_no_cors_headers_by_default(self):
        client = TestClient(create_app())
        r = client.get("/api/health", headers={"Origin": GOOD_ORIGIN})
        assert r.status_code == 200
        assert "access-control-allow-origin" not in r.headers

    def test_configured_origin_allowed(self, monkeypatch):
        monkeypatch.setenv(config.CORS_ORIGINS_ENV_VAR, f" {GOOD_ORIGIN}/ , http://localhost:5173")
        client = TestClient(create_app())
        pre = self._preflight(client, GOOD_ORIGIN)
        assert pre.status_code == 200
        assert pre.headers["access-control-allow-origin"] == GOOD_ORIGIN
        assert "POST" in pre.headers["access-control-allow-methods"]
        assert "access-control-allow-credentials" not in pre.headers
        r = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        assert r.headers["access-control-allow-origin"] == "http://localhost:5173"

    def test_other_origins_refused(self, monkeypatch):
        monkeypatch.setenv(config.CORS_ORIGINS_ENV_VAR, GOOD_ORIGIN)
        client = TestClient(create_app())
        assert "access-control-allow-origin" not in self._preflight(client, "https://evil.example").headers
        r = client.get("/api/health", headers={"Origin": "https://evil.example"})
        assert "access-control-allow-origin" not in r.headers

    def test_error_responses_carry_cors_headers(self, monkeypatch):
        monkeypatch.setenv(config.CORS_ORIGINS_ENV_VAR, GOOD_ORIGIN)
        monkeypatch.setenv(config.MAX_UPLOAD_ENV_VAR, "10")
        client = TestClient(create_app())
        r = client.post("/api/v1/spectra/inspect", files={"file": ("a.csv", CSV, "text/csv")},
                        headers={"Origin": GOOD_ORIGIN})
        _error(r, 413, "file_too_large")
        assert r.headers["access-control-allow-origin"] == GOOD_ORIGIN

    @pytest.mark.parametrize("bad", ["spectra.example.org", "ftp://x.org", "https://x.org/app"])
    def test_malformed_origins_rejected_at_startup(self, monkeypatch, bad):
        monkeypatch.setenv(config.CORS_ORIGINS_ENV_VAR, bad)
        with pytest.raises(ValueError, match=config.CORS_ORIGINS_ENV_VAR):
            create_app()

    def test_origin_parsing(self, monkeypatch):
        monkeypatch.setenv(config.CORS_ORIGINS_ENV_VAR, "https://a.org/, ,*")
        assert config.cors_origins() == ["https://a.org", "*"]
        monkeypatch.setenv(config.CORS_ORIGINS_ENV_VAR, "")
        assert config.cors_origins() == []


# -- request size guard -------------------------------------------------------------

class TestBodyLimit:
    def test_oversized_request_rejected_before_parsing(self, monkeypatch):
        monkeypatch.setenv(config.MAX_UPLOAD_ENV_VAR, "100")
        app = create_app()
        called = []
        app.dependency_overrides[reference_library] = lambda: called.append(1) or None
        big = b"wavelength_nm,reflectance\n" + b"400,0.1\n" * 20_000          # ~160 kB > 100 B + 64 KiB
        err = _error(TestClient(app).post("/api/v1/spectra/inspect", files={"file": ("a.csv", big, "text/csv")}),
                     413, "file_too_large")
        assert f"limit_bytes: {100 + config.REQUEST_OVERHEAD_BYTES}" in err["details"]
        assert called == []                                               # the route never ran

    def test_request_within_limit_passes(self):
        app = create_app()
        app.dependency_overrides[reference_library] = lambda: ReferenceLoad(None, Path("x.zip"), "missing")
        r = TestClient(app).post("/api/v1/spectra/inspect", files={"file": ("a.csv", CSV, "text/csv")})
        assert r.status_code == 200

    def test_chunked_upload_without_length_refused(self):
        def chunks():
            yield b"--x\r\n"
            yield b"rest"

        r = TestClient(create_app()).post(
            "/api/v1/spectra/inspect", content=chunks(),
            headers={"Content-Type": "multipart/form-data; boundary=x"})
        _error(r, 411, "length_required")

    def test_invalid_content_length(self):
        from src.api.middleware import BodySizeLimitMiddleware

        sent = []

        async def app(scope, receive, send):                              # must not be reached
            raise AssertionError("inner app called")

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            sent.append(message)

        import asyncio
        mw = BodySizeLimitMiddleware(app, max_bytes=lambda: 10)
        asyncio.run(mw({"type": "http", "method": "POST", "headers": [(b"content-length", b"abc")]}, receive, send))
        assert sent[0]["status"] == 400
        assert json.loads(sent[1]["body"])["error"]["code"] == "invalid_content_length"

    def test_get_requests_unaffected(self, monkeypatch):
        monkeypatch.setenv(config.MAX_UPLOAD_ENV_VAR, "1")
        assert TestClient(create_app()).get("/api/health").status_code == 200


# -- public error messages ------------------------------------------------------------

class TestPublicMessages:
    def test_archive_outside_project_shows_file_name_only(self, monkeypatch, tmp_path):
        secret_dir = tmp_path / "home" / "alice" / "private"
        monkeypatch.setenv("SPECTRA_SPLIB07_ZIP", str(secret_dir / "splib.zip"))
        clear_reference_cache()
        client = TestClient(create_app())
        body = client.get("/api/v1/references").json()
        assert body["available"] is False
        assert "`splib.zip`" in body["message"]
        for leaked in ("alice", "private", str(tmp_path)):
            assert leaked not in json.dumps(body)
        err = _error(client.post("/api/v1/spectra/match", files={"file": ("a.csv", CSV, "text/csv")}),
                     503, "reference_library_unavailable")
        assert "alice" not in json.dumps(err) and str(tmp_path) not in json.dumps(err)

    def test_location_inside_project_is_relative(self):
        assert public_archive_location(PROJECT_ROOT / "Data" / "x" / "a.zip") == "Data/x/a.zip"
        assert public_archive_location(Path("C:/somewhere/else/b.zip")) == "b.zip"

    def test_default_location_message(self, monkeypatch):
        monkeypatch.setenv("SPECTRA_SPLIB07_ZIP", str(PROJECT_ROOT / "Data" / "missing" / "nope.zip"))
        body = TestClient(create_app()).get("/api/v1/references").json()
        assert "`Data/missing/nope.zip`" in body["message"]
        assert str(PROJECT_ROOT) not in body["message"]


# -- serving the frontend ---------------------------------------------------------------

@pytest.fixture
def web_dist(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><div id=root></div>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (dist / "spectra-icon-dark.svg").write_text("<svg/>", encoding="utf-8")
    monkeypatch.setenv(config.WEB_DIST_ENV_VAR, str(dist))
    return dist


class TestFrontendServing:
    @pytest.mark.parametrize("path", ["/", "/explore", "/learn", "/analyse/spectrum", "/analyse/photograph",
                                      "/no/such/page"])
    def test_client_routes_return_index(self, web_dist, path):
        r = TestClient(create_app()).get(path)
        assert r.status_code == 200 and 'id=root' in r.text
        assert r.headers["content-type"].startswith("text/html")

    def test_assets_served(self, web_dist):
        client = TestClient(create_app())
        r = client.get("/assets/app.js")
        assert r.status_code == 200 and r.text == "console.log(1)"
        assert client.get("/spectra-icon-dark.svg").status_code == 200

    def test_missing_asset_is_404_not_index(self, web_dist):
        _error(TestClient(create_app()).get("/assets/missing.js"), 404, "not_found")

    def test_api_paths_never_return_the_frontend(self, web_dist):
        client = TestClient(create_app())
        assert client.get("/api/health").json()["status"] == "ok"
        _error(client.get("/api/v1/nope"), 404, "not_found")
        _error(client.get("/api"), 404, "not_found")

    def test_disabled_by_default(self):
        _error(TestClient(create_app()).get("/"), 404, "not_found")

    def test_missing_build_fails_clearly(self, monkeypatch, tmp_path):
        monkeypatch.setenv(config.WEB_DIST_ENV_VAR, str(tmp_path / "nothing"))
        with pytest.raises(RuntimeError, match="npm run build"):
            create_app()


# -- deployment reference subset -----------------------------------------------------

@pytest.mark.skipif(not SUBSET.is_file(), reason="deployment subset not built")
class TestReferenceSubset:
    def test_manifest_matches_archive(self):
        import hashlib

        manifest = json.loads((SUBSET.parent / "MANIFEST.json").read_text(encoding="utf-8"))
        with zipfile.ZipFile(SUBSET) as z:
            assert sorted(z.namelist()) == sorted(m["member"] for m in manifest["members"])
            for m in manifest["members"]:
                data = z.read(m["member"])
                assert len(data) == m["bytes"] and hashlib.sha256(data).hexdigest() == m["sha256"]
        assert len(manifest["members"]) == 10

    def test_subset_loads_all_references(self):
        refs = load_catalogue_references(archive_path=SUBSET)
        assert len(refs) == 8 and all(r.n_channels == 480 for r in refs)

    @pytest.mark.skipif(not default_archive_path().is_file(), reason="full USGS archive not present")
    def test_subset_is_identical_to_full_archive(self):
        full = load_catalogue_references()
        subset = load_catalogue_references(archive_path=SUBSET)
        for a, b in zip(full, subset):
            assert a.name == b.name
            np.testing.assert_array_equal(a.wavelength_nm, b.wavelength_nm)
            np.testing.assert_array_equal(a.original_reflectance, b.original_reflectance)
            np.testing.assert_array_equal(a.valid, b.valid)
            np.testing.assert_array_equal(a.fwhm_nm, b.fwhm_nm)
            assert {k: v for k, v in a.metadata.items() if k != "archive_source"} == \
                   {k: v for k, v in b.metadata.items() if k != "archive_source"}
