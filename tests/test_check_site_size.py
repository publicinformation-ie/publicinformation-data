"""Tests for the GitHub Pages 1 GB site-size guard."""
import json
from pathlib import Path

import pytest

from scripts import check_site_size as css
from src.lib import site_files

REPO_ROOT = Path(__file__).resolve().parent.parent
GITIGNORE = REPO_ROOT / ".gitignore"
INDEX = json.dumps({
    "documents": [{"doc_slug": "doc-a", "bundle": "doc-a/bundle.tar.gz"}],
}) + "\n"


def make_site(root, extra=None, built=None, *, archive=b"x"):
    """Create the public/ tree with all built forms plus optional extra files."""
    public = root / "public"
    public.mkdir(parents=True, exist_ok=True)
    for rel in site_files.BUILT_FILES:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
    index_path = public / "documents/index.json"
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(INDEX, encoding="utf-8")
    bundle = public / "documents/doc-a/bundle.tar.gz"
    bundle.parent.mkdir(parents=True, exist_ok=True)
    bundle.write_bytes(archive)
    for rel, data in (built or {}).items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    for rel, data in (extra or {}).items():
        path = public / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return sum(
        path.stat().st_size for path in public.rglob("*") if path.is_file())


def test_size_under_limit_passes(tmp_path):
    total = make_site(tmp_path)
    assert css.check(tmp_path, limit=1000) == total


def test_size_exactly_at_limit_passes(tmp_path):
    total = make_site(tmp_path)
    assert css.check(tmp_path, limit=total) == total


def test_size_over_limit_fails_with_both_sizes(tmp_path):
    total = make_site(tmp_path, extra={"data.bin": b"12345"})
    limit = total - 1
    with pytest.raises(css.SiteSizeError) as exc:
        css.check(tmp_path, limit=limit)
    message = str(exc.value)
    assert str(total) in message and str(limit) in message


def test_missing_built_file_names_the_build_command(tmp_path):
    make_site(tmp_path)
    (tmp_path / site_files.BUILT_FILES[0]).unlink()
    with pytest.raises(css.SiteSizeError) as exc:
        css.check(tmp_path, limit=1000)
    message = str(exc.value)
    assert site_files.BUILT_FILES[0] in message
    assert "scripts/build_foi_combined.py" in message


def test_missing_archive_names_the_build_command(tmp_path):
    make_site(tmp_path)
    archive = "public/documents/doc-a/bundle.tar.gz"
    (tmp_path / archive).unlink()
    with pytest.raises(css.SiteSizeError) as exc:
        css.check(tmp_path, limit=1000)
    message = str(exc.value)
    assert archive in message
    assert "scripts/build_document_bundles.py" in message


@pytest.mark.parametrize("rel", [
    "public/v3.1.0/motions/motions.csv",
    "public/v3.1.0/motions/motions.jsonld",
    "public/latest/motions/motions.csv",
    "public/latest/motions/motions.jsonld",
])
def test_missing_motions_file_names_the_build_command(tmp_path, rel):
    make_site(tmp_path)
    (tmp_path / rel).unlink()
    with pytest.raises(css.SiteSizeError) as exc:
        css.check(tmp_path, limit=1000)
    message = str(exc.value)
    assert rel in message
    assert "scripts/build_motions_combined.py" in message


def test_missing_data_and_archive_built_files_are_all_reported(tmp_path):
    make_site(tmp_path)
    (tmp_path / site_files.BUILT_FILES[0]).unlink()
    archive = "public/documents/doc-a/bundle.tar.gz"
    (tmp_path / archive).unlink()
    with pytest.raises(css.SiteSizeError) as exc:
        css.check(tmp_path, limit=1000)
    message = str(exc.value)
    assert site_files.BUILT_FILES[0] in message
    assert archive in message
    assert "scripts/build_foi_combined.py" in message
    assert "scripts/build_document_bundles.py" in message


def test_bad_document_index_fails_with_site_size_error(tmp_path):
    make_site(tmp_path)
    (tmp_path / "public/documents/index.json").write_bytes(b"\xff\xfe{}")
    with pytest.raises(css.SiteSizeError) as exc:
        css.check(tmp_path, limit=1000)
    assert "index.json" in str(exc.value)


def test_lfs_pointer_fails_with_pull_hint(tmp_path):
    pointer = b"version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 10\n"
    make_site(tmp_path, extra={"big.bin": pointer})
    with pytest.raises(css.SiteSizeError) as exc:
        css.check(tmp_path, limit=1000)
    message = str(exc.value)
    assert "big.bin" in message
    assert "git lfs pull" in message


def test_is_lfs_pointer_reads_only_the_header(tmp_path):
    pointer = tmp_path / "pointer"
    pointer.write_bytes(b"version https://git-lfs.github.com/spec/v1\noid sha256:abc\n")
    real = tmp_path / "real"
    real.write_bytes(b"\x00" * 100)
    assert site_files.is_lfs_pointer(pointer) is True
    assert site_files.is_lfs_pointer(real) is False


def test_main_exit_codes_and_output(tmp_path, capsys):
    total = make_site(tmp_path, extra={"data.bin": b"12345"})
    assert css.main(["--root", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert str(total) in out and "1000000000" in out and "%" in out

    failed = tmp_path / "broken"
    make_site(failed)
    (failed / site_files.BUILT_FILES[0]).unlink()
    assert css.main(["--root", str(failed)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error:")


def test_built_files_match_gitignore():
    entries = [line.strip()[1:] for line in GITIGNORE.read_text(encoding="utf-8").splitlines()
               if line.strip().startswith("/public/")]
    expected = [*site_files.BUILT_FILES, "public/documents/*/bundle.tar.gz"]
    assert sorted(entries) == sorted(expected)
