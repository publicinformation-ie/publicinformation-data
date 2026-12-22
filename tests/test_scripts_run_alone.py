"""Scripts run directly must put the repository root on sys.path themselves."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_councillor_league_table_runs_isolated_from_another_directory(tmp_path):
    script = ROOT / "scripts/councillor_league_table.py"
    proc = subprocess.run(
        [sys.executable, "-I", str(script)],
        cwd=tmp_path, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    assert "# Meath County Council: councillor motion league table" in proc.stdout


@pytest.mark.parametrize("rel", [
    "scripts/build_homepage.py",
    "scripts/build_motions_combined.py",
    "scripts/build_status.py",
    "scripts/check_site_files.py",
    "scripts/deploy_site.py",
    "scripts/transform_motions.py",
    "pipelines/minutes_pipeline/reference/build_councillor_reference.py",
])
def test_direct_script_imports_in_isolated_mode_from_another_directory(tmp_path, rel):
    script = ROOT / rel
    code = (
        "import runpy; "
        f"runpy.run_path({str(script)!r}, run_name='script_import_check')"
    )
    proc = subprocess.run(
        [sys.executable, "-I", "-c", code],
        cwd=tmp_path, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
