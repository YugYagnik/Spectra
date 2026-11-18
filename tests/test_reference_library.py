"""Tests for src.services.reference_library (framework-independent reference loading)."""

from __future__ import annotations

import ast
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from src.services import reference_library as rl
from src.spectral.references import default_archive_path

ROOT = Path(__file__).resolve().parents[1]
HAS_ARCHIVE = default_archive_path().is_file()
needs_archive = pytest.mark.skipif(not HAS_ARCHIVE, reason="USGS archive not present")


@pytest.fixture(autouse=True)
def fresh_cache():
    rl.clear_reference_cache()
    yield
    rl.clear_reference_cache()


@pytest.fixture
def fake_archive(tmp_path):
    path = tmp_path / "archive.zip"
    path.write_bytes(b"placeholder; the loader is replaced in these tests")
    return path


@pytest.fixture
def counting_loader(monkeypatch):
    calls = []

    def fake(keys=None, *, archive_path=None):
        calls.append(archive_path)
        return [object(), object()]

    monkeypatch.setattr(rl, "load_catalogue_references", fake)
    return calls


class TestMissingArchive:
    def test_missing_path_is_reported_not_raised(self, tmp_path):
        missing = tmp_path / "nope.zip"
        load = rl.get_reference_library(missing)
        assert not load.available and load.references is None
        assert load.archive_path == missing
        assert str(missing) in load.message and "unavailable" in load.message

    def test_default_path_follows_environment(self, monkeypatch, tmp_path):
        missing = tmp_path / "env.zip"
        monkeypatch.setenv("SPECTRA_SPLIB07_ZIP", str(missing))
        load = rl.get_reference_library()
        assert load.archive_path == missing and not load.available

    def test_message_wording_preserved(self):
        path = Path("X:/a.zip")
        assert rl.missing_archive_message(path) == (
            f"The USGS Spectral Library archive was not found at `{path}`. "
            "Comparison with reference spectra is unavailable until it is installed "
            "(see Data/README.md). Checking, plotting and summarising your spectrum "
            "still work."
        )

    def test_message_defaults_to_configured_path(self, monkeypatch, tmp_path):
        monkeypatch.setenv("SPECTRA_SPLIB07_ZIP", str(tmp_path / "cfg.zip"))
        assert str(tmp_path / "cfg.zip") in rl.missing_archive_message()

    def test_archive_removed_during_load(self, fake_archive, monkeypatch):
        def vanished(keys=None, *, archive_path=None):
            raise FileNotFoundError(archive_path)

        monkeypatch.setattr(rl, "load_catalogue_references", vanished)
        load = rl.get_reference_library(fake_archive)
        assert not load.available and "was not found" in load.message


class TestErrorsPropagate:
    def test_corrupt_archive_is_not_disguised(self, tmp_path):
        bad = tmp_path / "corrupt.zip"
        bad.write_bytes(b"this is not a zip file")
        with pytest.raises(zipfile.BadZipFile):
            rl.get_reference_library(bad)

    def test_loader_bug_propagates(self, fake_archive, monkeypatch):
        def broken(keys=None, *, archive_path=None):
            raise KeyError("bug")

        monkeypatch.setattr(rl, "load_catalogue_references", broken)
        with pytest.raises(KeyError):
            rl.get_reference_library(fake_archive)


class TestCaching:
    def test_loaded_once_per_path(self, fake_archive, counting_loader):
        a = rl.get_reference_library(fake_archive)
        b = rl.get_reference_library(fake_archive)
        assert a.available and b.available
        assert a.references is b.references
        assert counting_loader == [str(fake_archive)]
        assert isinstance(a.references, tuple)

    def test_separate_entry_per_path(self, tmp_path, counting_loader):
        for name in ("one.zip", "two.zip"):
            (tmp_path / name).write_bytes(b"x")
            rl.get_reference_library(tmp_path / name)
        assert len(counting_loader) == 2

    def test_failures_are_not_cached(self, fake_archive, monkeypatch):
        attempts = []

        def flaky(keys=None, *, archive_path=None):
            attempts.append(1)
            if len(attempts) == 1:
                raise OSError("temporary read failure")
            return ["ref"]

        monkeypatch.setattr(rl, "load_catalogue_references", flaky)
        with pytest.raises(OSError):
            rl.get_reference_library(fake_archive)
        assert rl.get_reference_library(fake_archive).references == ("ref",)

    def test_clear_cache_forces_reload(self, fake_archive, counting_loader):
        rl.get_reference_library(fake_archive)
        rl.clear_reference_cache()
        rl.get_reference_library(fake_archive)
        assert len(counting_loader) == 2

    def test_custom_loader_is_used(self, fake_archive):
        seen = []
        load = rl.get_reference_library(fake_archive, loader=lambda p: seen.append(p) or ("r",))
        assert seen == [str(fake_archive)] and load.references == ("r",)


@needs_archive
class TestRealArchive:
    def test_loads_catalogue_once(self):
        a = rl.get_reference_library()
        b = rl.get_reference_library()
        assert a.available and a.message is None
        assert len(a.references) == 8
        assert a.references is b.references
        keys = [r.metadata["catalogue_key"] for r in a.references]
        assert keys[0] == "hematite_gds27" and "kaolinite_kga1" in keys

    def test_references_are_immutable(self):
        ref = rl.get_reference_library().references[0]
        assert not ref.reflectance.flags.writeable
        assert not ref.wavelength_nm.flags.writeable


class TestNoFrameworkImports:
    SERVICE_FILES = sorted((ROOT / "src" / "services").glob("*.py"))

    def test_service_files_exist(self):
        assert {p.name for p in self.SERVICE_FILES} >= {
            "__init__.py", "reference_library.py", "spectrum_workflow.py", "messages.py"}

    @pytest.mark.parametrize("path", SERVICE_FILES, ids=lambda p: p.name)
    def test_no_streamlit_or_web_framework_imports(self, path):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
                if node.module.startswith("src."):
                    assert not node.module.startswith(("src.ui", "src.visualisation")), node.module
        assert not imported & {"streamlit", "fastapi", "starlette", "plotly"}

    def test_importing_services_does_not_load_streamlit(self):
        code = (
            "import sys\n"
            "import src.services.spectrum_workflow, src.services.reference_library, "
            "src.services.messages\n"
            "bad = [m for m in ('streamlit', 'plotly', 'fastapi') if m in sys.modules]\n"
            "print(','.join(bad))\n"
        )
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        assert r.stdout.strip() == ""
