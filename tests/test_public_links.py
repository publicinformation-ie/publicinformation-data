"""Data-file links in the published docs must be absolute URLs.

Every ``public/**/*.csv``, ``*.json``, ``*.jsonld``, ``*.ndjson`` and ``*.xlsx``
file is stored in Git LFS, so a *relative* link to one serves a ~130-byte
pointer file when the repository is browsed on GitHub — which is where people
and agents usually land. The mutable documentation therefore links data files
through ``https://data.publicinformation.ie/...``, while ``.md`` pages,
``.ttl`` metadata and directories stay relative because they render on GitHub.

Versioned snapshots (``public/v*/``) are immutable and deliberately excluded.
"""
import re
from pathlib import Path

import pytest

from src.lib.public_links import (
    DATA_FILE_SUFFIXES,
    PUBLIC_BASE_URL,
    absolute_target,
    absolutize_data_links,
    absolutize_readme,
    write_absolutized_readme,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PUBLIC = REPO_ROOT / "public"

# The same shape the task's completion check greps for.
RELATIVE_MARKDOWN_LINK = re.compile(
    r"\]\([^)h#][^)]*\.(?:csv|json|jsonld|ndjson|xlsx)\)", re.IGNORECASE
)
RELATIVE_HTML_LINK = re.compile(
    r'(?:href|src)="(?![a-z][a-z0-9+.-]*:|//|/|#)[^"]*'
    r"\.(?:csv|json|jsonld|ndjson|xlsx)\"",
    re.IGNORECASE,
)

GENERATOR_SCRIPTS = (
    "transform_active_travel_allocations.py",
    "transform_consultation_feeds.py",
    "transform_datacatalogue_links.py",
    "transform_datagovie_links.py",
    "transform_department_units.py",
    "transform_foi_request_files.py",
    "transform_lobbying_links.py",
    "transform_motions.py",
    "transform_public_body_actions.py",
    "transform_spc_meetings.py",
    "transform_staff_numbers.py",
    "transform_transport_policies.py",
    "transform_who_does_what.py",
)


def mutable_docs() -> list[Path]:
    """The docs this project regenerates or maintains by hand — never v*/."""
    docs = sorted(PUBLIC.glob("*.md")) + sorted(PUBLIC.glob("*.html"))
    docs += sorted((PUBLIC / "latest").glob("*/README.md"))
    return [doc for doc in docs if doc.is_file()]


@pytest.mark.parametrize(
    "doc", mutable_docs(), ids=lambda path: path.relative_to(REPO_ROOT).as_posix()
)
def test_mutable_docs_link_data_files_absolutely(doc):
    text = doc.read_text(encoding="utf-8")
    assert not RELATIVE_MARKDOWN_LINK.findall(text), "relative data link remains"
    assert not RELATIVE_HTML_LINK.findall(text), "relative data href/src remains"


def test_in_scope_docs_are_actually_covered():
    names = {doc.relative_to(PUBLIC).as_posix() for doc in mutable_docs()}
    assert {"README.md", "GET_THE_DATA.md", "DATA_QUALITY.md", "get-the-data.html"} <= names
    assert len([name for name in names if name.startswith("latest/")]) >= 10


def test_every_latest_readme_is_the_absolutized_versioned_one():
    """The README copied from a versioned snapshot differs only in its links."""
    for readme in sorted((PUBLIC / "latest").glob("*/README.md")):
        text = readme.read_text(encoding="utf-8")
        assert PUBLIC_BASE_URL in text, f"{readme} has no absolute data links"


def test_every_dataset_writer_absolutizes_the_mirrored_readme():
    for name in GENERATOR_SCRIPTS:
        source = (REPO_ROOT / "scripts" / name).read_text(encoding="utf-8")
        assert "absolutize_readme(" in source or "write_absolutized_readme(" in source, (
            f"{name} mirrors a README into latest/ without absolutising its links"
        )
    public_bodies = (REPO_ROOT / "src" / "lib" / "publish_public_bodies.py").read_text(
        encoding="utf-8"
    )
    assert "absolutize_readme(" in public_bodies
    transport_raci = (REPO_ROOT / "scripts" / "build_transport_raci.py").read_text(
        encoding="utf-8"
    )
    assert "absolutize_data_links(" in transport_raci


def test_copy_to_latest_absolutizes_the_copied_readme(tmp_path, monkeypatch):
    """A real writer's mirror step rewrites the README it copies."""
    import transform_motions as transform

    versioned = tmp_path / "v9.0.0" / "motions"
    latest = tmp_path / "latest" / "motions"
    versioned.mkdir(parents=True)
    (versioned / "README.md").write_text(
        "# Motions\n\n- [csv](../public-bodies/public-bodies.csv)\n- [readme](../README.md)\n",
        encoding="utf-8",
    )
    (versioned / "motions.csv-metadata.json").write_text(
        '{"url": "motions.csv"}\n', encoding="utf-8")
    (versioned / "motions.csv").write_text("id\n1\n", encoding="utf-8")

    monkeypatch.setattr(transform, "OUTPUT_DIR", str(versioned))
    monkeypatch.setattr(transform, "LATEST_DIR", str(latest))
    monkeypatch.setattr(transform, "PUBLIC_DIR", tmp_path)

    transform.copy_to_latest()

    copied = (latest / "README.md").read_text(encoding="utf-8")
    assert (
        "[csv](https://data.publicinformation.ie/latest/public-bodies/public-bodies.csv)"
        in copied
    )
    assert "[readme](../README.md)" in copied  # non-data links stay relative
    assert (latest / "motions.csv-metadata.json").read_text(encoding="utf-8") == (
        '{"url": "motions.csv"}\n')
    # The combined data files are written by scripts/build_motions_combined.py.
    assert not (latest / "motions.csv").exists()


class TestAbsoluteTarget:
    def test_resolves_against_the_document_directory(self):
        assert absolute_target("../public-bodies/public-bodies.jsonld", "latest/motions") == (
            f"{PUBLIC_BASE_URL}/latest/public-bodies/public-bodies.jsonld"
        )
        assert absolute_target("motions.csv", "latest/motions") == (
            f"{PUBLIC_BASE_URL}/latest/motions/motions.csv"
        )
        assert absolute_target("topics.json", "") == f"{PUBLIC_BASE_URL}/topics.json"

    def test_a_new_snapshot_pins_its_own_version(self):
        assert absolute_target("../public-bodies/public-bodies.csv", "v3.3.0/motions") == (
            f"{PUBLIC_BASE_URL}/v3.3.0/public-bodies/public-bodies.csv"
        )

    def test_keeps_a_fragment(self):
        assert absolute_target("foi-scope.csv#FullScope", "vocabularies") == (
            f"{PUBLIC_BASE_URL}/vocabularies/foi-scope.csv#FullScope"
        )

    @pytest.mark.parametrize(
        "target",
        [
            "https://data.publicinformation.ie/topics.json",
            "//data.publicinformation.ie/topics.json",
            "/topics.json",
            "#anchor",
            "../README.md",
            "../catalog/dataset-motions.ttl",
            "../../vocabularies/",
            "mailto:data@publicinformation.ie",
        ],
    )
    def test_leaves_non_data_links_alone(self, target):
        assert absolute_target(target, "latest/motions") is None

    def test_refuses_a_link_that_escapes_public(self):
        with pytest.raises(ValueError, match="outside public/"):
            absolute_target("../../../etc/passwd.csv", "")


class TestAbsolutizeDataLinks:
    def test_covers_every_lfs_suffix(self):
        text = " ".join(f"[x](x{ext})" for ext in DATA_FILE_SUFFIXES)
        rewritten = absolutize_data_links(text, "d")
        for ext in DATA_FILE_SUFFIXES:
            assert f"]({PUBLIC_BASE_URL}/d/x{ext})" in rewritten

    def test_rewrites_html_attributes(self):
        text = '<a href="latest/motions/motions.csv">csv</a>'
        assert absolutize_data_links(text, "") == (
            f'<a href="{PUBLIC_BASE_URL}/latest/motions/motions.csv">csv</a>'
        )

    def test_leaves_fenced_code_blocks_alone(self):
        text = "```\n[not a link](x.csv)\n```\n[a link](y.csv)\n"
        rewritten = absolutize_data_links(text, "d")
        assert "[not a link](x.csv)" in rewritten
        assert f"[a link]({PUBLIC_BASE_URL}/d/y.csv)" in rewritten

    def test_is_idempotent(self):
        once = absolutize_data_links("[a](../b/c.csv)", "latest/d")
        assert absolutize_data_links(once, "latest/d") == once

    def test_preserves_line_endings_and_text(self):
        text = "# Title\r\n\r\n[a](b.csv)\r\n"
        assert absolutize_data_links(text, "").endswith("\r\n")
        assert absolutize_data_links(text, "").startswith("# Title\r\n\r\n")


class TestReadmeWriters:
    def test_absolutize_readme_reports_whether_it_changed(self, tmp_path):
        public = tmp_path / "public"
        readme = public / "latest" / "demo" / "README.md"
        readme.parent.mkdir(parents=True)
        readme.write_text("[a](../b/c.csv)\n", encoding="utf-8")

        assert absolutize_readme(readme, public) is True
        assert readme.read_text(encoding="utf-8") == (
            f"[a]({PUBLIC_BASE_URL}/latest/b/c.csv)\n"
        )
        assert absolutize_readme(readme, public) is False

    def test_write_absolutized_readme_writes_only_when_different(self, tmp_path):
        public = tmp_path / "public"
        source = public / "v9.9.9" / "demo" / "README.md"
        dest = public / "latest" / "demo" / "README.md"
        source.parent.mkdir(parents=True)
        dest.parent.mkdir(parents=True)
        source.write_text("[a](a.csv)\n", encoding="utf-8")

        assert write_absolutized_readme(source, dest, public) is True
        assert dest.read_text(encoding="utf-8") == (
            f"[a]({PUBLIC_BASE_URL}/latest/demo/a.csv)\n"
        )
        assert write_absolutized_readme(source, dest, public) is False

    def test_refuses_a_readme_outside_public(self, tmp_path):
        readme = tmp_path / "elsewhere" / "README.md"
        readme.parent.mkdir(parents=True)
        readme.write_text("[a](a.csv)\n", encoding="utf-8")
        with pytest.raises(ValueError):
            absolutize_readme(readme, tmp_path / "public")
