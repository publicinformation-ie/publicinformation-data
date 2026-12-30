"""A missing or wrong redaction key fails a run; only a fork's run may skip."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NEEDS_KEY = "tests/test_redact_emails.py::test_no_tracked_file_holds_a_listed_address"


def run(tmp_path, *args, **env):
    """Run Python with no key file (an empty home) and only the given key settings."""
    base = {k: v for k, v in os.environ.items() if not k.startswith("REDACTION_KEY")}
    return subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True,
                          env={**base, "HOME": str(tmp_path), **env})


def pytest_run(tmp_path, **env):
    return run(tmp_path, "-m", "pytest", NEEDS_KEY, "-q", "-rs", "-p", "no:cacheprovider", **env)


@pytest.mark.parametrize("env", [{}, {"REDACTION_KEY": "", "REDACTION_KEY_OPTIONAL": ""}])
def test_a_missing_key_fails(tmp_path, env):
    result = pytest_run(tmp_path, **env)
    assert result.returncode == 1 and "needs the real redaction key" in result.stdout
    assert run(tmp_path, "-m", "src.lib.redaction_key", "--check", **env).returncode == 1


def test_a_fork_run_skips_without_a_key(tmp_path):
    result = pytest_run(tmp_path, REDACTION_KEY_OPTIONAL="1")
    assert result.returncode == 0 and "1 skipped" in result.stdout


@pytest.mark.parametrize("optional", ["", "1"])
def test_a_wrong_key_fails_even_on_a_fork(tmp_path, optional):
    env = {"REDACTION_KEY": "not the key", "REDACTION_KEY_OPTIONAL": optional}
    result = pytest_run(tmp_path, **env)
    assert result.returncode != 0 and "wrong redaction key" in result.stdout + result.stderr
    assert "skipped" not in result.stdout
    assert run(tmp_path, "-m", "src.lib.redaction_key", "--check", **env).returncode == 1
