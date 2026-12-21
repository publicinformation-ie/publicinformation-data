"""Guard the built combined motions files and their version replacement."""
import subprocess
import sys
from pathlib import Path

from scripts import transform_motions as tm
from src.lib import site_files

ROOT = Path(__file__).resolve().parent.parent
GITIGNORE = ROOT / ".gitignore"
VERSION = tm.OUTPUT_DIR
LATEST = tm.LATEST_DIR


def _git(*args):
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)


def _expected_built():
    return {
        f"{VERSION}/motions.csv",
        f"{VERSION}/motions.jsonld",
        f"{LATEST}/motions.csv",
        f"{LATEST}/motions.jsonld",
    }


def _ignored_public_paths():
    return {
        line.strip()[1:]
        for line in GITIGNORE.read_text(encoding="utf-8").splitlines()
        if line.strip().startswith("/public/")
    }


def test_built_files_gitignore_and_transform_output_dir_agree():
    expected = _expected_built()
    motions_built = {rel for rel in site_files.BUILT_FILES if "/motions/" in rel}
    assert motions_built == expected
    assert expected <= _ignored_public_paths()
    assert {rel for rel in _ignored_public_paths() if "/motions/" in rel} == expected
    assert (ROOT / VERSION).is_dir()


def test_every_older_motions_version_commits_combined_files_in_lfs():
    current = ROOT / VERSION
    versions = sorted(p for p in (ROOT / "public").glob("v*/motions") if p.is_dir())
    assert current in versions
    for folder in versions:
        for name in ("motions.csv", "motions.jsonld"):
            rel = (folder / name).relative_to(ROOT).as_posix()
            tracked = _git("ls-files", "--error-unmatch", rel)
            if folder == current:
                assert tracked.returncode != 0, rel
                assert _git("check-ignore", "--quiet", rel).returncode == 0, rel
            else:
                assert tracked.returncode == 0, rel
                assert _git("check-ignore", "--quiet", rel).returncode != 0, rel
                attr = _git("check-attr", "filter", "--", rel)
                assert attr.stdout.strip() == f"{rel}: filter: lfs"
                blob = _git("cat-file", "-p", f"HEAD:{rel}")
                assert blob.returncode == 0, blob.stderr
                assert blob.stdout.startswith(
                    "version https://git-lfs.github.com/spec/v1\n"), rel
    for name in ("motions.csv", "motions.jsonld"):
        rel = f"{LATEST}/{name}"
        assert _git("ls-files", "--error-unmatch", rel).returncode != 0, rel
        assert _git("check-ignore", "--quiet", rel).returncode == 0, rel


def test_current_and_latest_have_matching_readme_and_metadata():
    from src.lib.public_links import absolutize_data_links

    versioned = ROOT / VERSION
    latest = ROOT / LATEST
    for name in ("README.md", "motions.csv-metadata.json"):
        assert (versioned / name).is_file(), name
        assert (latest / name).is_file(), name
    assert (versioned / "motions.csv-metadata.json").read_bytes() == (
        latest / "motions.csv-metadata.json").read_bytes()
    assert (latest / "README.md").read_text(encoding="utf-8") == absolutize_data_links(
        (versioned / "README.md").read_text(encoding="utf-8"), "latest/motions")


def test_motions_build_imports_only_stdlib_and_repo_code():
    code = (
        f"import sys; sys.path.insert(0, {str(ROOT)!r}); "
        "import scripts.transform_motions, scripts.build_motions_combined"
    )
    proc = subprocess.run(
        [sys.executable, "-S", "-c", code], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
