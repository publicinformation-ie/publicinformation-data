"""html-validate structural check over wrapped full.html (task 4.5, design D7).

Test-only: never a runtime transformer. The binary is the pinned
`html-validate` from `pipelines/document_pipeline/package.json`
(`npm ci --prefix pipelines/document_pipeline`); locally absent installs skip
rather than fail, CI installs it (see .github/workflows/ci.yml).
"""
import subprocess
from pathlib import Path

import pytest

from steps.publish_bundles.process import build_full_html, wrap_full_html

DP = Path(__file__).resolve().parents[1]
BIN = DP / "node_modules/.bin/html-validate"

pytestmark = pytest.mark.skipif(
    not BIN.exists(),
    reason="html-validate not installed; run: npm ci --prefix pipelines/document_pipeline")

META = {"title": "Test Doc", "source_url": "https://example.org/x.pdf",
        "chapters": [{"title": "Ch", "sections": [
            {"title": "S", "source_pages": [1, 2], "file": "sections/ch/s.html"}]}]}
BODY = ('<p data-page="1">Hello <sup>1</sup></p>\n'
        '<table data-page="1"><caption>Table 1 - T</caption>'
        '<tbody><tr><td colspan="2">c</td></tr></tbody></table>\n'
        '<figure data-page="1"><img src="assets/p001-f01.webp" alt="A fig"></figure>\n'
        '<details data-page="1"><summary>Text</summary><p>x</p></details>')


def _validate(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text)
    return subprocess.run([str(BIN), str(path)], capture_output=True, text=True)


def test_wrapped_full_html_passes(tmp_path):
    wrapped = wrap_full_html(
        build_full_html(META, {"sections/ch/s.html": BODY}), META)
    result = _validate(tmp_path, "full.html", wrapped)
    assert result.returncode == 0, result.stdout + result.stderr


def test_broken_markup_fails(tmp_path):
    broken = ('<!DOCTYPE html>\n<html><head><title>t</title></head><body>\n'
              '<p><table><tr><td>x</td></tr></table></p>\n'
              '<img src="x.webp">\n</body></html>\n')
    result = _validate(tmp_path, "bad.html", broken)
    out = result.stdout + result.stderr
    assert result.returncode != 0
    assert "element-required-attributes" in out   # missing lang
    assert "no-implicit-close" in out             # <p> closed by <table>
    assert "close-order" in out                   # stray </p>


def test_pinned_version_matches_package_json():
    import json
    pinned = json.loads((DP / "package.json").read_text())["devDependencies"]["html-validate"]
    version = subprocess.run([str(BIN), "--version"], capture_output=True, text=True).stdout
    assert pinned in version
    assert (DP / "package-lock.json").exists()
