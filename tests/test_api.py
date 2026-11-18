"""
FastAPI backend tests (fastapi.testclient; no server needed).

Most tests replace the reference library with a small synthetic one through
``app.dependency_overrides``, so they run without the USGS archive.  Tests
marked ``needs_archive`` use the real archive, including an exact parity check
of the API's report against the Stage 1 golden file (the original Streamlit
workflow's output).
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.api.dependencies import reference_library
from src.api.main import create_app
from src.services.reference_library import ReferenceLoad
from src.spectral.references import default_archive_path
from src.spectral.spectrum import Spectrum

ROOT = Path(__file__).resolve().parents[1]
HAS_ARCHIVE = default_archive_path().is_file()
needs_archive = pytest.mark.skipif(not HAS_ARCHIVE, reason="USGS archive not present")
GOLDEN = Path(__file__).parent / "fixtures" / "stage1_parity_golden.json"

INSPECT = "/api/v1/spectra/inspect"
MATCH = "/api/v1/spectra/match"
GRID = np.linspace(400.0, 2500.0, 200)


def _csv(wl, refl) -> bytes:
    return pd.DataFrame({"wavelength_nm": wl, "reflectance": refl}).to_csv(index=False).encode()


def _ref(name, key, depth, centre):
    refl = 0.6 - depth * np.exp(-((GRID - centre) / 80.0) ** 2)
    return Spectrum.from_arrays(GRID, refl, name=name, metadata={
        "mineral_name": name, "catalogue_key": key, "sample_id": f"S-{key}",
        "limitations": ("Synthetic test reference.",)})


SYNTHETIC = ReferenceLoad(
    (_ref("Alpha", "alpha", 0.25, 1400), _ref("Beta", "beta", 0.10, 2200),
     _ref("Gamma", "gamma", 0.30, 900)), Path("synthetic.zip"))
MISSING = ReferenceLoad(None, Path("missing.zip"), "The USGS archive is missing (test).")

ON_GRID = _csv(GRID, 0.6 - 0.25 * np.exp(-((GRID - 1400) / 80.0) ** 2))
OFF_WL = np.arange(410.0, 2490.0 + 1e-9, 5.0)
OFF_GRID = _csv(OFF_WL, 0.5 - 0.2 * np.exp(-((OFF_WL - 1400) / 80.0) ** 2))
FOUR_POINTS = b"wavelength_nm,reflectance\n400,0.10\n500,0.20\n600,0.15\n700,0.30\n"


def _client(library=None, **kwargs) -> TestClient:
    app = create_app()
    if library is not None:
        app.dependency_overrides[reference_library] = lambda: library
    return TestClient(app, **kwargs)


@pytest.fixture
def client():
    return _client(SYNTHETIC)


def _upload(content, name="spectrum.csv", content_type="text/csv"):
    return {"file": (name, content, content_type)}


def _error(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}
    err = body["error"]
    assert set(err) == {"status", "code", "message", "details"}
    assert err["status"] == status and err["code"] == code
    assert isinstance(err["message"], str) and err["message"]
    assert isinstance(err["details"], list)
    return err


# -- health and docs ------------------------------------------------------------------

class TestHealthAndDocs:
    def test_health(self):
        r = _client().get("/api/health")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ok" and body["api_version"] == "v1"
        assert body["reference_library"]["installed"] == HAS_ARCHIVE

    def test_health_without_archive(self, monkeypatch, tmp_path):
        monkeypatch.setenv("SPECTRA_SPLIB07_ZIP", str(tmp_path / "none.zip"))
        r = _client().get("/api/health")
        assert r.status_code == 200 and r.json()["reference_library"]["installed"] is False

    def test_openapi_schema(self):
        r = _client().get("/api/openapi.json")
        assert r.status_code == 200
        schema = r.json()
        assert schema["info"]["title"] == "Spectra API"
        assert {"/api/health", "/api/v1/references", "/api/v1/methods",
                INSPECT, MATCH} <= set(schema["paths"])
        assert "not probabilities" in schema["info"]["description"]

    @pytest.mark.parametrize("path", ["/api/docs", "/api/redoc"])
    def test_docs_pages_load(self, path):
        r = _client().get(path)
        assert r.status_code == 200 and "text/html" in r.headers["content-type"]

    def test_unknown_route_uses_error_format(self):
        _error(_client().get("/api/v1/nope"), 404, "not_found")

    def test_wrong_method_uses_error_format(self):
        _error(_client().get(MATCH), 405, "method_not_allowed")


# -- reference library and methods ------------------------------------------------------

class TestReferences:
    def test_without_archive(self, monkeypatch, tmp_path):
        monkeypatch.setenv("SPECTRA_SPLIB07_ZIP", str(tmp_path / "none.zip"))
        r = _client().get("/api/v1/references")
        assert r.status_code == 200
        body = r.json()
        assert body["available"] is False and "was not found" in body["message"]
        assert body["grid"] is None
        assert len(body["references"]) == 8                  # catalogue metadata still listed
        assert not any(e["loaded"] for e in body["references"])
        kao = next(e for e in body["references"] if e["key"] == "kaolinite_kga1")
        assert kao["sample_id"] == "KGa-1" and kao["n_channels"] is None
        assert body["archive"]["override_env_var"] == "SPECTRA_SPLIB07_ZIP"
        assert any("Laboratory reflectance" in n for n in body["notes"])

    @needs_archive
    def test_with_archive(self):
        body = _client().get("/api/v1/references").json()
        assert body["available"] is True and body["message"] is None
        assert body["grid"]["n_channels"] == 480 and body["grid"]["fwhm_known"] is True
        assert all(e["loaded"] for e in body["references"])
        hem = next(e for e in body["references"] if e["key"] == "hematite_gds27")
        assert hem["n_channels"] == 480 and hem["n_valid_channels"] == 474
        assert hem["limitations"][0].startswith("Laboratory reflectance")

    def test_methods(self):
        body = _client().get("/api/v1/methods").json()
        assert [m["key"] for m in body["methods"]] == ["sam", "rmse"]
        sam = body["methods"][0]
        assert sam["score_units"] == "radians" and sam["lower_is_better"] is True
        assert body["settings"]["min_channels"]["default"] == 30
        assert body["settings"]["resampling_consent"]["default"] is False
        assert body["upload"]["max_bytes"] == 2 * 1024 * 1024
        assert set(body["units"]["wavelength_unit"]) == {"nm", "um"}


# -- upload checks ----------------------------------------------------------------------

class TestUploadChecks:
    def test_wrong_extension(self, client):
        err = _error(client.post(INSPECT, files=_upload(ON_GRID, name="spectrum.txt")),
                     415, "unsupported_file_type")
        assert "spectrum.txt" in err["details"][0]

    def test_wrong_content_type(self, client):
        _error(client.post(MATCH, files=_upload(ON_GRID, content_type="image/png")),
               415, "unsupported_file_type")

    def test_uppercase_extension_and_charset_accepted(self, client):
        r = client.post(INSPECT, files=_upload(ON_GRID, name="S.CSV",
                                               content_type="text/csv; charset=utf-8"))
        assert r.status_code == 200

    def test_too_large(self, client, monkeypatch):
        monkeypatch.setenv("SPECTRA_API_MAX_UPLOAD_BYTES", "100")
        err = _error(client.post(INSPECT, files=_upload(ON_GRID)), 413, "file_too_large")
        assert "limit_bytes: 100" in err["details"]

    def test_missing_file(self, client):
        err = _error(client.post(MATCH, data={"wavelength_unit": "nm"}),
                     422, "request_validation_error")
        assert any(d.startswith("file") for d in err["details"])

    def test_ill_typed_field(self, client):
        _error(client.post(MATCH, files=_upload(ON_GRID), data={"min_channels": "many"}),
               422, "request_validation_error")


# -- inspect -------------------------------------------------------------------------------

class TestInspect:
    def test_valid_upload(self, client):
        r = client.post(INSPECT, files=_upload(ON_GRID))
        assert r.status_code == 200
        body = r.json()
        assert body["validation"]["ok"] is True and body["validation"]["n_rows"] == 200
        assert body["units"]["wavelength_unit"] == "nm"
        assert body["units"]["reflectance_scale"] == "fraction"
        assert body["units"]["units_required"] is False
        prep = body["preparation"]
        assert prep["ok"] and prep["conversions"] == []
        assert len(prep["spectrum"]["wavelength_nm"]) == 200
        assert prep["measurements"]["wavelength_range_nm"] == [400.0, 2500.0]
        assert body["reference_library"]["available"] is True
        assert body["alignment"]["needs_resampling"] is False
        assert body["alignment"]["resampling_consent_required"] is False
        assert len(body["preview"]) == 5

    @pytest.mark.parametrize("content, fragment", [
        (b"a,b\n1,2\n", "Missing required column"),
        (b"", "Could not parse CSV"),
        (b"wavelength_nm,reflectance\n400,abc\n", "non-numeric"),
    ])
    def test_invalid_csv_reported_in_body(self, client, content, fragment):
        r = client.post(INSPECT, files=_upload(content))
        assert r.status_code == 200
        body = r.json()
        assert body["validation"]["ok"] is False
        assert any(fragment in e for e in body["validation"]["errors"])
        assert body["units"] is None and body["preparation"] is None and body["alignment"] is None

    def test_micrometres_need_choice_then_convert(self, client):
        content = _csv(GRID / 1000, np.full(GRID.size, 40.0))
        body = client.post(INSPECT, files=_upload(content)).json()
        assert body["units"]["units_required"] is True
        assert body["units"]["wavelength_unit"] is None
        assert "micrometres" in body["units"]["detected"]["wavelength_reason"]
        assert body["preparation"] is None
        body = client.post(INSPECT, files=_upload(content), data={"wavelength_unit": "um"}).json()
        prep = body["preparation"]
        assert prep["ok"] and len(prep["conversions"]) == 2      # µm→nm and percent→fraction
        assert prep["measurements"]["wavelength_range_nm"] == pytest.approx([400.0, 2500.0])
        assert prep["measurements"]["reflectance_range"] == pytest.approx([0.4, 0.4])

    def test_invalid_unit_value(self, client):
        err = _error(client.post(INSPECT, files=_upload(ON_GRID), data={"wavelength_unit": "angstrom"}),
                     422, "invalid_input")
        assert "angstrom" in err["message"]

    def test_preparation_errors_reported_in_body(self, client):
        dup = b"wavelength_nm,reflectance\n400,0.1\n500,0.2\n500,0.3\n600,0.2\n"
        body = client.post(INSPECT, files=_upload(dup)).json()
        assert body["validation"]["ok"] is True
        assert any("more than once" in w for w in body["validation"]["warnings"])
        assert body["preparation"]["ok"] is False
        assert "will not choose, average or drop" in body["preparation"]["errors"][0]

    def test_infinite_preview_values_become_null(self, client):
        body = client.post(INSPECT, files=_upload(b"wavelength_nm,reflectance\n400,0.1\n500,inf\n")).json()
        assert body["preview"][1]["reflectance"] is None
        assert body["preparation"]["ok"] is False

    def test_incompatible_grid_needs_consent(self, client):
        al = client.post(INSPECT, files=_upload(OFF_GRID)).json()["alignment"]
        assert al["needs_resampling"] is True and al["blocked"] is False
        assert al["resampling_consent_required"] is True
        assert al["target_grid"]["n_channels"] == 200
        assert any("No extrapolation" in s for s in al["resampling_limitations"])

    def test_blocked_resampling_reported(self, client):
        al = client.post(INSPECT, files=_upload(FOUR_POINTS)).json()["alignment"]
        assert al["blocked"] is True and al["resampling_consent_required"] is False
        assert "interpolated rather than measured" in al["blocking_reason"]

    def test_missing_library_reported_in_body(self):
        body = _client(MISSING).post(INSPECT, files=_upload(ON_GRID)).json()
        assert body["preparation"]["ok"] is True
        assert body["reference_library"] == {"available": False,
                                             "message": "The USGS archive is missing (test).",
                                             "n_references": None}
        assert body["alignment"] is None


# -- match --------------------------------------------------------------------------------

class TestMatch:
    def test_compatible_grid_success(self, client):
        r = client.post(MATCH, files=_upload(ON_GRID, name="on.csv"))
        assert r.status_code == 200, r.text
        body = r.json()
        report = body["report"]
        assert report["status"] == "candidates_ranked"
        cands = report["candidates"]
        assert [c["rank"] for c in cands] == [1, 2, 3]
        assert cands[0]["catalogue_key"] == "alpha"
        assert all(c["score_units"] == "radians" and c["lower_is_better"] for c in cands)
        assert [c["score"] for c in cands] == sorted(c["score"] for c in cands)
        assert body["input"]["resampled_onto_reference_grid"] is False
        assert body["resampling_limitations"] == []
        assert body["file"]["name"] == "on.csv"
        assert len(body["comparisons"]) == 3
        first = body["comparisons"][0]
        assert first["score"] == cands[0]["score"]
        assert len(first["wavelength_nm"]) == len(first["residual"]) == cands[0]["n_channels"]

    def test_interpretation_and_no_probability_claims(self, client):
        body = client.post(MATCH, files=_upload(ON_GRID)).json()
        notes = " ".join(body["interpretation_notes"])
        assert "Lower scores mean a closer numerical match" in notes
        assert "not probabilities" in notes and "not a confirmed mineral identification" in notes
        for c in body["report"]["candidates"]:
            assert not {k for k in c if "prob" in k or "confidence" in k}
            assert "not a mineral identification" in c["interpretation"]
        assert any("not probabilities" in s for s in body["report"]["caveats"])

    def test_consent_required(self, client):
        err = _error(client.post(MATCH, files=_upload(OFF_GRID)), 409, "resampling_consent_required")
        assert "has not been approved" in err["message"]
        _error(client.post(MATCH, files=_upload(OFF_GRID), data={"resampling_consent": "false"}),
               409, "resampling_consent_required")

    def test_resampling_with_consent(self, client):
        r = client.post(MATCH, files=_upload(OFF_GRID), data={"resampling_consent": "true"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["input"]["resampled_onto_reference_grid"] is True
        assert body["alignment"]["needs_resampling"] is True
        assert all(c["resolution_status"] == "resampled_without_convolution"
                   for c in body["report"]["candidates"])
        assert any("interpolated" in w for w in body["warnings"])
        assert len(body["resampling_limitations"]) == 5
        assert any("explicit linear resampling" in op
                   for op in body["report"]["candidates"][0]["unknown_operations"])

    @pytest.mark.parametrize("consent", ["true", "false"])
    def test_blocked_resampling(self, client, consent):
        err = _error(client.post(MATCH, files=_upload(FOUR_POINTS), data={"resampling_consent": consent}),
                     422, "resampling_blocked")
        assert "interpolated rather than measured" in err["message"]

    def test_settings_are_applied(self, client):
        data = {"method": "rmse", "wavelength_min_nm": "500", "wavelength_max_nm": "2400",
                "continuum_removal": "true", "normalisation": "max", "include_comparisons": "false"}
        body = client.post(MATCH, files=_upload(ON_GRID), data=data).json()
        assert body["report"]["config"] == {
            "method": "rmse", "wavelength_range_nm": [500.0, 2400.0], "continuum_removal": True,
            "normalisation": "max", "min_channels": 30, "min_span_nm": 100.0}
        assert body["method"]["key"] == "rmse"
        assert body["comparisons"] == []
        assert body["report"]["candidates"][0]["score_units"] == "reflectance (after preprocessing)"

    def test_normalisation_none_string(self, client):
        body = client.post(MATCH, files=_upload(ON_GRID), data={"normalisation": "none"}).json()
        assert body["report"]["config"]["normalisation"] is None

    def test_result_key_changes_with_settings(self, client):
        a = client.post(MATCH, files=_upload(ON_GRID)).json()["result_key"]
        b = client.post(MATCH, files=_upload(ON_GRID)).json()["result_key"]
        c = client.post(MATCH, files=_upload(ON_GRID), data={"method": "rmse"}).json()["result_key"]
        assert a == b != c

    @pytest.mark.parametrize("data, fragment", [
        ({"method": "cosine"}, "unknown method"),
        ({"normalisation": "median"}, "normalisation"),
        ({"wavelength_min_nm": "1000", "wavelength_max_nm": "1050"}, "min_span_nm"),
        ({"wavelength_min_nm": "500"}, "both"),
        ({"min_channels": "1"}, "at least 2"),
    ])
    def test_invalid_settings(self, client, data, fragment):
        err = _error(client.post(MATCH, files=_upload(ON_GRID), data=data),
                     422, "invalid_match_configuration")
        assert fragment in err["message"]

    def test_invalid_units(self, client):
        _error(client.post(MATCH, files=_upload(ON_GRID), data={"reflectance_scale": "ratio"}),
               422, "invalid_input")

    def test_units_required(self, client):
        err = _error(client.post(MATCH, files=_upload(_csv(GRID / 1000, np.full(GRID.size, 0.4)))),
                     422, "units_required")
        assert "does not guess units" in err["message"]

    def test_wrong_unit_choice_rejected(self, client):
        err = _error(client.post(MATCH, files=_upload(ON_GRID), data={"wavelength_unit": "um"}),
                     422, "invalid_input")
        assert "Check the selected wavelength unit" in err["message"]

    def test_invalid_csv(self, client):
        err = _error(client.post(MATCH, files=_upload(b"a,b\n1,2\n")), 422, "invalid_input")
        assert "Missing required column" in err["details"][0]

    def test_missing_library_injected(self):
        err = _error(_client(MISSING).post(MATCH, files=_upload(ON_GRID)),
                     503, "reference_library_unavailable")
        assert err["message"] == "The USGS archive is missing (test)."

    def test_missing_archive_real_dependency(self, monkeypatch, tmp_path):
        monkeypatch.setenv("SPECTRA_SPLIB07_ZIP", str(tmp_path / "none.zip"))
        err = _error(_client().post(MATCH, files=_upload(ON_GRID)),
                     503, "reference_library_unavailable")
        assert "none.zip" in err["message"]

    def test_unexpected_error_is_500_without_internals(self):
        def broken():
            raise RuntimeError("secret internal detail")

        app = create_app()
        app.dependency_overrides[reference_library] = broken
        client = TestClient(app, raise_server_exceptions=False)
        err = _error(client.post(MATCH, files=_upload(ON_GRID)), 500, "internal_error")
        assert "secret" not in json.dumps(err)


# -- real archive -----------------------------------------------------------------------------

@needs_archive
class TestRealArchive:
    def test_kaolinite_match_equals_original_workflow(self):
        """API output is the Stage 1 golden report (original Streamlit workflow) exactly."""
        case = json.loads(GOLDEN.read_text(encoding="utf-8"))["cases"]["kaolinite_sam_default"]
        r = _client().post(MATCH, files=_upload(case["csv"].encode(), name="kaolinite.csv"),
                           data={"wavelength_unit": "nm", "reflectance_scale": "fraction",
                                 "resampling_consent": "true"})
        assert r.status_code == 200, r.text
        body = r.json()
        report, expected = body["report"], case["report"]
        # The file name becomes the spectrum name; the golden case had no name.
        assert report["unknown_name"] == "kaolinite.csv"
        assert json.dumps(report).replace("kaolinite.csv", "uploaded spectrum") == json.dumps(expected)
        assert report["candidates"][0]["mineral_name"] == "Kaolinite"
        assert len(body["comparisons"]) == 8

    def test_on_grid_case_equals_original_workflow(self):
        case = json.loads(GOLDEN.read_text(encoding="utf-8"))["cases"]["on_reference_grid_sam_default"]
        r = _client().post(MATCH, files={"file": ("x.csv", case["csv"].encode(), "text/csv")},
                           data={"include_comparisons": "false"})
        body = r.json()
        assert body["input"]["resampled_onto_reference_grid"] is False
        assert json.dumps(body["report"]).replace("x.csv", "uploaded spectrum") == json.dumps(case["report"])


# -- architecture -------------------------------------------------------------------------------

class TestArchitecture:
    API_FILES = sorted((ROOT / "src" / "api").rglob("*.py"))

    @pytest.mark.parametrize("path", API_FILES, ids=lambda p: str(p.relative_to(ROOT)))
    def test_no_streamlit_or_ui_imports(self, path):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
            for name in names:
                assert not name.startswith(("streamlit", "src.ui")), f"{path.name} imports {name}"

    def test_importing_api_does_not_load_streamlit(self):
        code = "import sys, src.api.main; print('streamlit' in sys.modules)"
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        assert r.stdout.strip() == "False"
