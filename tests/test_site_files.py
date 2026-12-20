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
