"""Repo-wide pytest setup.

Keep pytest's temporary directories (tmp_path, tmp_path_factory) on the same
volume as the repo instead of the system temp dir. Some fixtures copy large
trees, and pytest keeps the last three runs, so the boot disk filled up when
they lived under $TMPDIR. PYTEST_DEBUG_TEMPROOT keeps pytest's numbered
per-run directories and their retention (unlike --basetemp, which is wiped at
the start of each run and so clashes between concurrent sessions). An
already-set value wins, so CI or a developer can point it elsewhere.
"""

import os
from pathlib import Path

_temproot = Path(__file__).resolve().parent / ".cache" / "pytest-tmp"
if "PYTEST_DEBUG_TEMPROOT" not in os.environ:
    _temproot.mkdir(parents=True, exist_ok=True)
    os.environ["PYTEST_DEBUG_TEMPROOT"] = str(_temproot)
