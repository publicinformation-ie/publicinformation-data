"""Converter setup helpers: store root, config hash, --check. No network, no marker/docling."""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

CONVERTERS = Path(__file__).resolve().parents[1] / "converters"
sys.path.insert(0, str(CONVERTERS))
import common  # noqa: E402


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv(common.STORE_ENV_VAR, str(tmp_path))
    return tmp_path


def _fake_venv(store: Path, name: str, version: str | None) -> None:
    py = store / "envs" / name / "bin" / "python"
    py.parent.mkdir(parents=True)
    if version is None:
        body = "import sys; sys.exit(3)"
    else:
        body = f"print({version!r})"
    py.write_text(f"#!{sys.executable}\nimport sys\n{body}\n")
    py.chmod(0o755)


def test_store_root_default_is_gitignored_cache(monkeypatch):
    monkeypatch.delenv(common.STORE_ENV_VAR, raising=False)
    assert common.store_root() == common.REPO_ROOT / ".cache" / "document_pipeline"


@pytest.mark.parametrize("name", ["marker", "docling"])
def test_check_missing_on_empty_store(store, name):
    assert common.check(name) == ("missing", common.EXIT_MISSING)


def test_check_ready(store):
    _fake_venv(store, "docling", common.pinned_version("docling"))
    assert common.check("docling") == ("ready", 0)


def test_check_version_mismatch(store):
    _fake_venv(store, "marker", "2.2.0")
    assert common.check("marker") == ("version-mismatch (2.2.0)", common.EXIT_VERSION_MISMATCH)


def test_check_package_absent_is_missing(store):
    _fake_venv(store, "marker", None)
    assert common.check("marker")[0] == "missing"


def test_pins_match_spec():
    assert common.pinned_version("marker") == "1.10.2"
    assert common.pinned_version("docling") == "2.151.1"


def test_cli_check_prints_missing(tmp_path):
    env = {**os.environ, common.STORE_ENV_VAR: str(tmp_path)}
    proc = subprocess.run(
        [sys.executable, str(CONVERTERS / "marker" / "setup_env.py"), "--check"],
        capture_output=True, text=True, env=env,
    )  # fmt: skip
    assert proc.stdout.strip() == "missing"
    assert proc.returncode == common.EXIT_MISSING


def test_config_sha256_stable_under_key_order(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps({"x": 1, "y": {"p": 1, "q": 2}}))
    b.write_text('{ "y": {"q": 2, "p": 1},\n  "x": 1 }')
    assert common.config_sha256(a) == common.config_sha256(b)
    b.write_text('{"x": 2, "y": {"q": 2, "p": 1}}')
    assert common.config_sha256(a) != common.config_sha256(b)


@pytest.mark.parametrize("name", ["marker", "docling"])
def test_committed_configs_load(name):
    assert len(common.config_sha256(CONVERTERS / name / "config.json")) == 64


def test_no_converter_imported():
    assert importlib.util.find_spec("marker") is None or "marker" not in sys.modules
