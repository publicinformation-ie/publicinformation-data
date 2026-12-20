import subprocess
from pathlib import Path

import pytest

from src.lib import site_files

ROOT = Path(__file__).resolve().parent.parent

TYPES = [
    (".md", "text/markdown; charset=utf-8"),
    (".json", "application/json; charset=utf-8"),
    (".csv", "text/csv; charset=utf-8"),
    (".ndjson", "application/x-ndjson"),
    (".txt", "text/plain; charset=utf-8"),
    (".html", "text/html; charset=utf-8"),
    (".jsonld", "application/ld+json"),
    (".gz", "application/gzip"),
    (".ttl", "text/turtle; charset=utf-8"),
    (".opml", "text/x-opml"),
    (".sql", "application/sql"),
    (".xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
]


@pytest.mark.parametrize("ext, expected", TYPES)
def test_content_type_table(ext, expected):
    assert site_files.content_type(f"public/data/file{ext}") == expected


def test_content_type_uses_lowercase_extension():
    assert site_files.content_type("public/README.MD") == "text/markdown; charset=utf-8"


def test_license_has_explicit_type_and_unknown_extensionless_raises():
    assert site_files.content_type("public/LICENSE") == "application/octet-stream"
    with pytest.raises(site_files.SiteFilesError, match="public/README"):
        site_files.content_type("public/README")


def test_json_metadata_and_schema_files_are_json():
    assert site_files.content_type("public/a.csv-metadata.json") == "application/json; charset=utf-8"
    assert site_files.content_type("public/a.schema.json") == "application/json; charset=utf-8"


def test_every_published_file_has_a_content_type():
    out = subprocess.run(
        ["git", "ls-files", "public"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    tracked = [line for line in out.stdout.splitlines() if line]
    assert tracked
    for rel in [*tracked, *site_files.BUILT_FILES]:
        assert site_files.content_type(rel)


def test_unknown_extension_raises_with_path():
    with pytest.raises(site_files.SiteFilesError, match="public/file.bin"):
        site_files.content_type("public/file.bin")


@pytest.mark.parametrize("path", ["public/.md", "public/json", "public/license"])
def test_file_names_do_not_match_extension_or_license_table(path):
    with pytest.raises(site_files.SiteFilesError) as exc:
        site_files.content_type(path)
    assert path in str(exc.value)


def _git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)


def _repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "commit.gpgsign", "false")
    _git(repo, "config", "tag.gpgsign", "false")
    return repo


def _write(repo, rel, content="x"):
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return p


def test_part_of_splits_documents_from_data():
    assert site_files.part_of("documents/index.json") == "documents"
    assert site_files.part_of("documents/a/b.json") == "documents"
    assert site_files.part_of("index.html") == "data"
    assert site_files.part_of("documents") == "data"
    assert site_files.part_of("catalog/terms.ttl") == "data"


def test_list_site_files_returns_sorted_tracked_untracked_built_and_excluded(tmp_path):
    repo = _repo(tmp_path)
    _write(repo, ".gitignore", ".DS_Store\nThumbs.db\n*.tmp\npublic/built.json\n")
    _write(repo, "public/index.html", "home")
    _write(repo, "public/documents/a.json", "{}")
    _write(repo, "public/odd\nname.txt", "odd")
    _write(repo, "public/space name é.txt", "unicode")
    _write(repo, "public/.DS_Store", "x")
    _write(repo, "public/Thumbs.db", "x")
    _write(repo, "public/documents/Thumbs.db", "x")
    _write(repo, "public/skip.tmp", "tmp")
    _write(repo, "public/built.json", "{}")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init")
    _write(repo, "public/untracked.json", "{}")

    listing = site_files.list_site_files(repo, built_files=("public/built.json",))

    assert listing.files == sorted([
        "index.html", "documents/a.json", "odd\nname.txt", "space name é.txt",
        "untracked.json", "built.json",
    ])
    assert listing.excluded == sorted([
        ".DS_Store", "Thumbs.db", "documents/Thumbs.db", "skip.tmp",
    ])
    assert listing.missing == []


def test_dot_segment_and_thumbs_are_excluded_even_when_tracked(tmp_path):
    repo = _repo(tmp_path)
    _write(repo, "public/index.html", "home")
    _write(repo, "public/.hidden", "secret")
    _write(repo, "public/documents/Thumbs.db", "x")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init")

    listing = site_files.list_site_files(repo, built_files=())

    assert listing.files == ["index.html"]
    assert listing.excluded == [".hidden", "documents/Thumbs.db"]
    assert listing.missing == []


def test_tracked_file_missing_from_disk_is_listed_as_missing(tmp_path):
    repo = _repo(tmp_path)
    _write(repo, "public/a.txt", "a")
    _write(repo, "public/b.txt", "b")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init")
    (repo / "public/b.txt").unlink()

    listing = site_files.list_site_files(repo, built_files=())
    assert listing.files == ["a.txt"]
    assert listing.missing == ["b.txt"]


def test_skip_worktree_missing_file_is_still_listed_as_missing(tmp_path):
    repo = _repo(tmp_path)
    _write(repo, "public/a.txt", "a")
    _write(repo, "public/b.txt", "b")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init")
    _git(repo, "update-index", "--skip-worktree", "public/b.txt")
    (repo / "public/b.txt").unlink()

    listing = site_files.list_site_files(repo, built_files=())
    assert listing.files == ["a.txt"]
    assert listing.missing == ["b.txt"]


@pytest.mark.parametrize("bad", [
    "public/../x",
    "public/./x",
    "public//x",
    "public/x/",
    "public\\x",
    "../x",
    "x/y",
])
def test_invalid_built_file_paths_raise(tmp_path, bad):
    repo = _repo(tmp_path)
    _write(repo, "public/index.html", "home")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init")

    with pytest.raises(site_files.SiteFilesError, match="invalid built file path"):
        site_files.list_site_files(repo, built_files=(bad,))


def test_missing_built_file_raises_with_build_command(tmp_path):
    repo = _repo(tmp_path)
    _write(repo, "public/index.html", "home")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init")

    with pytest.raises(site_files.SiteFilesError) as exc:
        site_files.list_site_files(repo)
    assert "build_foi_combined.py" in str(exc.value)
    assert "public/foi-disclosures.json" in str(exc.value)
    assert site_files.list_site_files(repo, built_files=()).files == ["index.html"]
