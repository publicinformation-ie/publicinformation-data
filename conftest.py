"""Repo-wide pytest setup.

Keep pytest's temporary directories (tmp_path, tmp_path_factory) on the same
volume as the repo instead of the system temp dir. Some fixtures copy large
trees, and pytest keeps the last three runs, so the boot disk filled up when
they lived under $TMPDIR. PYTEST_DEBUG_TEMPROOT keeps pytest's numbered
per-run directories and their retention (unlike --basetemp, which is wiped at
the start of each run and so clashes between concurrent sessions). An
already-set value wins, so CI or a developer can point it elsewhere.
"""

import hashlib
import hmac
import importlib
import os
from pathlib import Path

import pytest

from src.lib import redaction_testing  # noqa: F401  (reads whether there is a key)

_temproot = Path(__file__).resolve().parent / ".cache" / "pytest-tmp"
if "PYTEST_DEBUG_TEMPROOT" not in os.environ:
    _temproot.mkdir(parents=True, exist_ok=True)
    os.environ["PYTEST_DEBUG_TEMPROOT"] = str(_temproot)


def pytest_configure(config):
    """A wrong key fails every run: it must never pass for having no key."""
    from src.lib import redaction_key

    if redaction_key.key_present():
        try:
            redaction_key.require_key()
        except redaction_key.RedactionKeyError as exc:
            raise pytest.UsageError(str(exc)) from None


@pytest.fixture(autouse=True)
def _redaction_key_for_tests(monkeypatch):
    """With no key at all, tests of invented values use a made-up one.

    Tests that need the real lists call redaction_testing.require_real_key()."""
    for name in ("lib.redaction_key", "src.lib.redaction_key"):
        try:
            module = importlib.import_module(name)
        except ModuleNotFoundError:
            continue
        if not module.key_present():
            check = hmac.new(b"test key", b"redaction-key-check", hashlib.sha256)
            monkeypatch.setenv(module.KEY_ENV, "test key")
            monkeypatch.setattr(module, "KEY_CHECK", check.hexdigest())
