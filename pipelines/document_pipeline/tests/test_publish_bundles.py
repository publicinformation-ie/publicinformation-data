"""Tests for the publish_bundles step (bundle contract 3.1.0).

Reproducibility is the load-bearing guarantee (contract §7): the web repo's
skip-if-unchanged cache keys on `bundle_sha256`, so two builds over identical
inputs must produce byte-identical `.tar.gz` files. `built_at` comes from
`fetch_pdfs`'s `fetched_at`, never the wall clock.
"""

import gzip
import hashlib
import io
import json
import os
import re
from pathlib import Path
import sys
import tarfile

import pytest

from lib.document_bundles import OPTIONAL_LOOSE_FILES, REQUIRED_LOOSE_FILES
from lib.file_utils import IncrementalWriter
from steps.publish_bundles import process as publish_module
from steps.publish_bundles.process import (
    CONTRACT_VERSION,
    classify_index,
    reindex,
    FULL_PAGE_CSS,
    INDEX_CSS,
    STYLESHEET,
    PublishGuardError,
    build_bundle_bytes,
    build_full_html,
    build_full_md,
    build_index_html,
    build_llms_txt,
    bundle_entries,
    contract_meta,
    html_to_markdown,
    index_entry,
    index_errors,
    preflight_errors,
    process,
    wrap_full_html,
)

DOC = "fixture-doc"
DOC_TITLE = "Fixture Transport Strategy"
SOURCE_URL = "https://example.org/fixture.pdf"

S11 = ('<p data-page="2">Walking is available.</p>\n'
       '<h2>Detail</h2>\n<h3>Deeper</h3>\n'
       '<figure data-page="3"><img src="assets/p003-f01.webp" alt="Figure 1.1 A diagram">'
       '<figcaption>Figure 1.1 A diagram</figcaption></figure>\n')
S21 = ('<table data-page="4"><thead><tr><th scope="col">A</th><th scope="col">B</th>'
       '<th scope="col">C</th></tr></thead><tbody><tr><td colspan="2">wide | cell</td>'
       '<td>z</td></tr></tbody></table>\n'
       '<figure data-page="4"><img src="assets/p004-g01.webp" alt="Graphic from page 4">'
       '<figcaption>Graphic from page 4</figcaption></figure>\n')


def _section(chapter, ctitle, slug, title, order, pages, assets, html_text, **extra):
    return {"key": f"{chapter}/{slug}", "chapter": chapter, "chapter_title": ctitle,
            "slug": slug, "title": title, "order": order,
            "file": f"sections/{chapter}/{slug}.html", "source_pages": pages,
            "word_count": len(html_text.split()), "assets": assets, **extra}


@pytest.fixture
def record():
    """One assemble_html record: two chapters, an OCR section, a figure and a
    rasterised graphic page; fully covered (publishable)."""
    return {
        "doc_slug": DOC, "converter": "marker", "converter_version": "1.10.2",
        "converter_config_sha256": "c" * 64, "source_sha256": "a" * 64,
        "page_count": 4, "bundle_dir": f"bundles/{DOC}",
        "sections": [
            _section("1-first-chapter", "1 First Chapter", "1-1-introduction",
                     "1.1 Introduction", 101, [2, 3], ["p003-f01.webp"], S11, ocr_pages=[2]),
            _section("2-second-chapter", "2 Second Chapter", "2-1-tables",
                     "2.1 Tables", 201, [4, 4], ["p004-g01.webp"], S21),
        ],
        "furniture_pages": [1],
        "coverage": {"covered": [2, 3, 4], "gaps": [], "overlaps": [],
                     "accepted_text_loss": [{"page": 4, "reason": "map", "recall": 0.5}],
                     "accepted_image_loss": [{"page": 3, "reason": "photo missed",
                                              "xrefs": [{"xref": 5}], "vector": False}]},
        "graphic_pages": [4], "ocr_pages": [2], "recall": {}, "recall_threshold": 0.9,
        "upstream_failed": False, "publishable": True, "blocking_errors": [],
    }


@pytest.fixture
def not_publishable_record(record):
    bad = json.loads(json.dumps(record))
    bad["doc_slug"] = "broken-doc"
    bad["coverage"]["gaps"] = [3]
    bad["publishable"] = False
    bad["blocking_errors"] = [{"error_type": "CoverageGap", "page": 3}]
    return bad


@pytest.fixture
def structure_record():
    return {"doc_slug": DOC, "detection_method": "numbering", "nodes": [
        {"slug": "1-first-chapter", "title": "1 First Chapter", "order": 100},
        {"slug": "2-second-chapter", "title": "2 Second Chapter", "order": 200}]}


@pytest.fixture
def fetch_record():
    return {"doc_slug": DOC, "title": DOC_TITLE, "url": SOURCE_URL,
            "publisher": "Test Authority", "public_body_id": 1570,
            "published_date": "2023-01-19", "source_sha256": "a" * 64,
            "bytes": 4349, "page_count": 4, "encrypted": False,
            "fetched_at": "2026-08-10T09:00:00Z", "pdf_path": f"pdfs/{DOC}.pdf",
            "policy_id": "p", "policy_role": "primary"}


def _write_bundle_dir(root, slug, record):
    b = root / "bundles" / slug
    for s in record["sections"]:
        f = b / s["file"]
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text({"1-1-introduction": S11, "2-1-tables": S21}[s["slug"]], encoding="utf-8")
        for a in s["assets"]:
            (b / "assets").mkdir(parents=True, exist_ok=True)
            (b / "assets" / a).write_bytes(b"RIFF-fake-" + a.encode())
    # An asset nothing references must not be bundled.
    (b / "assets").mkdir(parents=True, exist_ok=True)
    (b / "assets" / "p009-f99.webp").write_bytes(b"unused")


@pytest.fixture
def assemble_dir(tmp_path, record):
    d = tmp_path / "assemble_html"
    _write_bundle_dir(d, DOC, record)
    return d


def run_process(tmp_path, records, fetched_by_doc, structures_by_doc, assemble_dir,
                force=True, doc_slug=None, public_root=None, allow_slug_changes=False,
                bundle_assets_root=None):
    step_dir = tmp_path / "publish_bundles"
    step_dir.mkdir(parents=True, exist_ok=True)
    public_root = public_root or (tmp_path / "public" / "documents")
    bundle_assets_root = bundle_assets_root or _bundle_assets_root(tmp_path)
    writer = IncrementalWriter(step_dir / "output.json", "publish_bundles",
                               key_field="doc_slug", force=force)
    process(records, fetched_by_doc, structures_by_doc, assemble_dir,
            step_dir, public_root, writer, doc_slug=doc_slug,
            allow_slug_changes=allow_slug_changes,
            bundle_assets_root=bundle_assets_root)
    writer.finalize()
    return step_dir, public_root


def _publish(tmp_path, record, fetch_record, structure_record, assemble_dir, **kw):
    return run_process(tmp_path, [record], {DOC: fetch_record}, {DOC: structure_record},
                       assemble_dir, **kw)


def _read_bundle(public_root, doc_slug=DOC):
    data = (public_root / doc_slug / "bundle.tar.gz").read_bytes()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        return {m.name: tar.extractfile(m).read() for m in tar.getmembers()}  # type: ignore[union-attr]


def _bundle_assets_root(tmp_path):
    return tmp_path / "pipelines" / "document_pipeline" / "bundle_assets"


# --- index.json ---------------------------------------------------------

def test_index_json_matches_contract_shape_and_lists_one_document(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)

    index = json.loads((public_root / "index.json").read_text())
    assert index["version"] == CONTRACT_VERSION == "3.9.0"
    assert "generated_at" in index
    assert [d["doc_slug"] for d in index["documents"]] == [DOC]
    assert index["failed"] == []

    entry = index["documents"][0]
    assert entry["title"] == DOC_TITLE
    assert entry["publisher"] == "Test Authority"
    assert entry["public_body_id"] == 1570
    assert entry["source_url"] == SOURCE_URL
    assert entry["published_date"] == "2023-01-19"
    assert entry["page_count"] == 4
    assert entry["chapter_count"] == 2
    assert entry["section_count"] == 2
    # Only `f` assets count; the rasterised graphic page (g) does not.
    assert entry["figure_count"] == 1
    assert entry["detection_method"] == "numbering"
    assert entry["bundle"] == f"{DOC}/bundle.tar.gz"
    assert entry["source_sha256"] == "a" * 64
    assert entry["built_at"] == "2026-08-10T09:00:00Z"
    assert entry["policy_id"] == "p" and entry["policy_role"] == "primary"
    assert len(entry["bundle_sha256"]) == 64
    assert entry["bundle_bytes"] > 0


def test_not_publishable_document_is_omitted_and_listed_as_failed(
        record, not_publishable_record, fetch_record, structure_record, assemble_dir, tmp_path):
    broken_fetch = dict(fetch_record, doc_slug="broken-doc")
    _write_bundle_dir(assemble_dir, "broken-doc", not_publishable_record)
    not_publishable_record["bundle_dir"] = "bundles/broken-doc"
    _s, public_root = run_process(
        tmp_path, [record, not_publishable_record],
        {DOC: fetch_record, "broken-doc": broken_fetch}, {DOC: structure_record}, assemble_dir)

    index = json.loads((public_root / "index.json").read_text())
    assert [d["doc_slug"] for d in index["documents"]] == [DOC]
    (failed,) = index["failed"]
    assert failed["doc_slug"] == "broken-doc"
    assert failed["reason"] == "not_publishable"
    assert "CoverageGap p3" in failed["message"]
    assert not (public_root / "broken-doc").exists()


def test_held_publishable_document_is_failed_as_held_with_no_bundle(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    held_fetch = dict(fetch_record, hold="Withheld on purpose.")
    _s, public_root = _publish(tmp_path, record, held_fetch, structure_record, assemble_dir)

    index = json.loads((public_root / "index.json").read_text())
    assert index["documents"] == []
    assert index["failed"] == [{"doc_slug": DOC, "reason": "held",
                                "message": "Withheld on purpose.", "companions": [],
                                "coverage_flags": []}]
    assert not (public_root / DOC).exists()


def test_hold_wins_over_not_publishable(
        not_publishable_record, fetch_record, structure_record, assemble_dir, tmp_path):
    held_fetch = dict(fetch_record, doc_slug="broken-doc", hold="Held, not a gap.")
    _s, public_root = run_process(
        tmp_path, [not_publishable_record], {"broken-doc": held_fetch}, {}, assemble_dir)

    index = json.loads((public_root / "index.json").read_text())
    assert index["failed"] == [{"doc_slug": "broken-doc", "reason": "held",
                                "message": "Held, not a gap.", "companions": [],
                                "coverage_flags": []}]
    assert not (public_root / "broken-doc").exists()


def test_regression_to_not_publishable_removes_the_stale_published_dir(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    """Published on run 1, unpublishable on a --force rerun: the old bundle
    must not stay live (contract §3)."""
    broken = json.loads(json.dumps(record))
    broken["coverage"]["gaps"] = [3]
    broken["publishable"] = False
    broken["blocking_errors"] = [{"error_type": "TextLoss", "page": 3}]

    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    assert (public_root / DOC / "bundle.tar.gz").exists()

    _publish(tmp_path, broken, fetch_record, structure_record, assemble_dir)
    assert not (public_root / DOC).exists()
    index2 = json.loads((public_root / "index.json").read_text())
    assert index2["documents"] == []
    assert [d["doc_slug"] for d in index2["failed"]] == [DOC]


def test_doc_slug_removed_from_current_run_prunes_its_stale_dir(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    stray = public_root / "totally-unknown-doc"
    stray.mkdir(parents=True)
    (stray / "bundle.tar.gz").write_bytes(b"stale")

    run_process(tmp_path, [], {}, {}, assemble_dir)

    assert not (public_root / DOC).exists()
    assert not stray.exists()
    index2 = json.loads((public_root / "index.json").read_text())
    assert index2["documents"] == [] and index2["failed"] == []


def test_missing_asset_fails_that_document_only(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    (assemble_dir / "bundles" / DOC / "assets" / "p003-f01.webp").unlink()
    step_dir, public_root = _publish(tmp_path, record, fetch_record, structure_record,
                                     assemble_dir)
    index = json.loads((public_root / "index.json").read_text())
    assert index["documents"] == []
    errors = json.loads((step_dir / "errors.json").read_text())
    assert errors[0]["error_type"] == "PublishBundlesFailed"
    assert "p003-f01.webp" in errors[0]["error_message"]
    assert errors[0]["step"] == "publish_bundles"
    assert errors[0]["context"] == {"doc_slug": DOC}
    assert not (public_root / DOC).exists()


# --- index.html ------------------------------------------------------------
# --- index.html ------------------------------------------------------------

def _index_entry(**overrides):
    """A single published index entry (the shape build_index_html consumes),
    with the fields the HTML page surfaces."""
    entry = {
        "doc_slug": DOC,
        "title": DOC_TITLE,
        "publisher": "Test Authority",
        "source_url": SOURCE_URL,
        "bundle": f"{DOC}/bundle.tar.gz",
    }
    entry.update(overrides)
    return entry


def test_build_index_html_lists_public_body_name_title_and_pdf_link():
    html = build_index_html([_index_entry()])
    assert "Test Authority" in html
    assert DOC_TITLE in html
    assert f'href="{SOURCE_URL}"' in html
    assert ">PDF</a>" in html


def test_build_index_html_links_llms_txt_and_bundle():
    html = build_index_html([_index_entry()])
    assert f'href="{DOC}/llms.txt"' in html
    assert ">LLMS.txt</a>" in html
    assert f'href="{DOC}/bundle.tar.gz"' in html
    assert ">gzip file</a>" in html


def test_build_index_html_uses_unknown_publisher_when_null():
    html = build_index_html([_index_entry(publisher=None)])
    assert "Unknown publisher" in html


def test_build_index_html_escapes_html():
    html = build_index_html([_index_entry(
        title="A & B < C",
        source_url="https://example.org/a?x=1&y=2",
    )])
    assert "A &amp; B &lt; C" in html
    assert "x=1&amp;y=2" in html
    assert "< C" not in html


def test_build_index_html_orders_by_doc_slug():
    entries = [
        _index_entry(doc_slug="zzz-doc", title="Z Doc"),
        _index_entry(doc_slug="aaa-doc", title="A Doc"),
    ]
    html = build_index_html(entries)

def test_index_html_is_written_next_to_index_json(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    html = (public_root / "index.html").read_text(encoding="utf-8")
    assert DOC_TITLE in html
    assert f'href="{SOURCE_URL}"' in html
    assert f'href="{DOC}/bundle.tar.gz"' in html
    assert f'href="{DOC}/llms.txt"' in html


# --- bundle interior ------------------------------------------------------

def test_bundle_has_exactly_the_3_0_0_layout_and_no_markdown_sections(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    members = _read_bundle(public_root)
    assert sorted(members) == [
        "assets/p003-f01.webp", "assets/p004-g01.webp", "full.html", "full.md",
        "llms.txt", "meta.json",
        "sections/1-first-chapter/1-1-introduction.html",
        "sections/2-second-chapter/2-1-tables.html", "style.css", "toc.json"]
    assert members["style.css"].decode() == STYLESHEET
    assert not [n for n in members if n.startswith("sections/") and not n.endswith(".html")]


def test_every_meta_file_and_asset_exists_and_src_values_are_listed(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    members = _read_bundle(public_root)
    meta = json.loads(members["meta.json"])
    seen = 0
    for chapter in meta["chapters"]:
        for section in chapter["sections"]:
            seen += 1
            assert section["file"].endswith(".html")
            html = members[section["file"]].decode()
            for asset in section["assets"]:
                assert asset.endswith(".webp")
                assert f"assets/{asset}" in members
            srcs = re.findall(r'<img src="(assets/[^"]+)"', html)
            assert sorted(srcs) == sorted(f"assets/{a}" for a in section["assets"])
    assert seen == 2
    assert "assets/p009-f99.webp" not in members


def test_meta_json_fields(record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    meta = json.loads(_read_bundle(public_root)["meta.json"])
    assert meta["converter"] == "marker"
    assert meta["converter_version"] == "1.10.2"
    assert meta["converter_config_sha256"] == "c" * 64
    assert meta["detection_method"] == "numbering"
    assert meta["coverage"] == {
        "page_count": 4, "gaps": [], "overlaps": [], "furniture_pages": [1],
        "accepted_text_loss": [{"page": 4, "reason": "map", "recall": 0.5}],
        "accepted_image_loss": [{"page": 3, "reason": "photo missed",
                                 "xrefs": [{"xref": 5}], "vector": False}]}
    c1, c2 = meta["chapters"]
    assert (c1["slug"], c1["order"], c1["source_pages"]) == ("1-first-chapter", 100, [2, 3])
    s = c1["sections"][0]
    assert s["ocr_pages"] == [2] and s["assets"] == ["p003-f01.webp"]
    assert "ocr_pages" not in c2["sections"][0]


def test_no_frontmatter_in_section_files(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    for name, data in _read_bundle(public_root).items():
        if name.startswith("sections/"):
            assert not data.startswith(b"---")


def test_slug_set_is_unchanged_against_a_1x_fixture(
        record, fetch_record, structure_record):
    """The same structure tree published by 1.x (assemble_sections, .md files)
    and 2.0.0 yields the same chapter and section slugs."""
    one_x = {"chapters": [
        {"slug": "1-first-chapter", "sections": [
            {"slug": "1-1-introduction",
             "file": f"sections/{DOC}/1-first-chapter/1-1-introduction.md"}]},
        {"slug": "2-second-chapter", "sections": [
            {"slug": "2-1-tables",
             "file": f"sections/{DOC}/2-second-chapter/2-1-tables.md"}]}]}
    meta = contract_meta(record, fetch_record, structure_record)
    new = [(c["slug"], [s["slug"] for s in c["sections"]]) for c in meta["chapters"]]
    old = [(c["slug"], [s["slug"] for s in c["sections"]]) for c in one_x["chapters"]]
    assert new == old
    # And the file stem matches the slug, so URLs stay identical modulo .md/.html.
    for c in meta["chapters"]:
        for s in c["sections"]:
            assert s["file"] == f"sections/{c['slug']}/{s['slug']}.html"


def test_building_twice_gives_the_same_bundle_sha256(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    runs = []
    for n in (1, 2):
        _s, public_root = _publish(tmp_path / f"run{n}", record, fetch_record,
                                   structure_record, assemble_dir)
        entry = json.loads((public_root / "index.json").read_text())["documents"][0]
        data = (public_root / DOC / "bundle.tar.gz").read_bytes()
        assert entry["bundle_sha256"] == hashlib.sha256(data).hexdigest()
        runs.append((entry["bundle_sha256"], data))
    assert runs[0] == runs[1]


def test_bundle_sha256_changes_when_content_changes(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, r1 = _publish(tmp_path / "a", record, fetch_record, structure_record, assemble_dir)
    f = assemble_dir / "bundles" / DOC / "sections/1-first-chapter/1-1-introduction.html"
    f.write_text(f.read_text() + "<p data-page=\"3\">More.</p>\n")
    _s, r2 = _publish(tmp_path / "b", record, fetch_record, structure_record, assemble_dir)
    h = lambda r: json.loads((r / "index.json").read_text())["documents"][0]["bundle_sha256"]
    assert h(r1) != h(r2)


def test_loose_files_match_the_bundle_copies(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    members = _read_bundle(public_root)
    for name in ("meta.json", "llms.txt", "full.html", "full.md"):
        assert (public_root / DOC / name).read_bytes() == members[name]


def test_no_tar_entry_escapes_the_bundle(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    for name in _read_bundle(public_root):
        assert not name.startswith("/") and ".." not in name.split("/")


def test_bundle_dir_escaping_the_assemble_step_fails_the_document(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    record["bundle_dir"] = "../elsewhere"
    step_dir, public_root = _publish(tmp_path, record, fetch_record, structure_record,
                                     assemble_dir)
    assert json.loads((public_root / "index.json").read_text())["documents"] == []
    assert json.loads((step_dir / "errors.json").read_text())[0]["error_type"] == \
        "PublishBundlesFailed"


# --- full.html / full.md / llms.txt ---------------------------------------

def _bodies(record):
    return {"sections/1-first-chapter/1-1-introduction.html": S11,
            "sections/2-second-chapter/2-1-tables.html": S21}


def test_full_html_heading_levels(record, fetch_record, structure_record):
    meta = contract_meta(record, fetch_record, structure_record)
    html = build_full_html(meta, _bodies(record))
    tags = re.findall(r"<h([1-6])>([^<]*)</h", html)
    assert tags == [("1", DOC_TITLE), ("2", "1 First Chapter"), ("3", "1.1 Introduction"),
                    ("4", "Detail"), ("5", "Deeper"),
                    ("2", "2 Second Chapter"), ("3", "2.1 Tables")]


def test_wrap_full_html_is_complete_document_with_embedded_stylesheet(
        record, fetch_record, structure_record):
    meta = contract_meta(record, fetch_record, structure_record)
    fragment = build_full_html(meta, _bodies(record))
    wrapped = wrap_full_html(fragment, meta)
    assert wrapped.startswith('<!DOCTYPE html>\n<html lang="en">\n<head>\n'
                               '<meta charset="utf-8">\n')
    assert f"<title>{DOC_TITLE}</title>" in wrapped
    assert f"<style>\n{STYLESHEET}{FULL_PAGE_CSS}</style>" in wrapped
    assert wrapped.endswith("</body>\n</html>\n")
    # Fragment content (incl. heading shifting and data-page) is preserved.
    assert fragment.strip() in wrapped
    tags = re.findall(r"<h([1-6])>([^<]*)</h", wrapped)
    assert tags == [("1", DOC_TITLE), ("2", "1 First Chapter"), ("3", "1.1 Introduction"),
                    ("4", "Detail"), ("5", "Deeper"),
                    ("2", "2 Second Chapter"), ("3", "2.1 Tables")]


def test_written_full_html_is_wrapped_but_full_md_comes_from_fragment(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    members = _read_bundle(public_root)
    full_html = members["full.html"].decode()
    assert full_html.startswith("<!DOCTYPE html>")
    assert f"<style>\n{STYLESHEET}{FULL_PAGE_CSS}</style>" in full_html
    meta = contract_meta(record, fetch_record, structure_record)
    expected_md = build_full_md(build_full_html(meta, _bodies(record)))
    assert members["full.md"].decode() == expected_md
    # The library index page has its own stylesheet (INDEX_CSS).
    assert INDEX_CSS in build_index_html([])


# --- 3.1.0 stylesheet split (document-html-cleanup-fixes D5) ---

_SECTION_ELEMENTS = {
    "h1", "h2", "h3", "h4", "h5", "h6", "p", "ul", "ol", "li", "table",
    "caption", "thead", "tbody", "tr", "th", "td", "figure", "img",
    "figcaption", "details", "summary", "em", "strong", "sub", "sup", "br"}


def _selectors(css):
    for selector_text in re.findall(r"([^{}]+)\{", css):
        for selector in selector_text.split(","):
            yield selector.strip()


def test_bundle_stylesheet_is_sections_only():
    selectors = list(_selectors(STYLESHEET))
    assert selectors, "stylesheet must not be empty"
    for selector in selectors:
        # Bare element names only: no body/a/code, no combinators
        # (whitespace, >, +, ~), classes, ids or pseudo-classes.
        assert selector in _SECTION_ELEMENTS, selector
    assert FULL_PAGE_CSS.strip().startswith("body {")


def test_frame_rule_only_in_full_html_not_in_bundle_stylesheet():
    assert "body {" not in STYLESHEET
    assert FULL_PAGE_CSS in wrap_full_html("<p>x</p>\n", {"title": "T"})


def test_index_css_carries_page_chrome():
    index_css = build_index_html([])
    assert INDEX_CSS in index_css
    assert "body {" in INDEX_CSS and "a {" in INDEX_CSS


def test_full_md_is_derived_from_full_html_with_atx_headings_and_pipe_tables(
        record, fetch_record, structure_record):
    meta = contract_meta(record, fetch_record, structure_record)
    full_html = build_full_html(meta, _bodies(record))
    md = build_full_md(full_html)
    assert md == html_to_markdown(full_html)
    assert md.startswith(f"# {DOC_TITLE}\n")
    assert "\n## 1 First Chapter\n" in md
    assert "\n### 1.1 Introduction\n" in md
    assert "\n#### Detail\n" in md
    assert "![Figure 1.1 A diagram](assets/p003-f01.webp)" in md
    assert "data-page" not in md
    # colspan: text stays in the first column, padded with an empty cell; a
    # literal pipe in a cell is escaped so the row stays rectangular.
    assert "| A | B | C |" in md
    assert "| wide \\| cell | | z |" in md


def test_llms_txt_credits_the_converter_and_links_html_sections(record, fetch_record,
                                                               structure_record):
    meta = contract_meta(record, fetch_record, structure_record)
    txt = build_llms_txt(meta)
    assert DOC_TITLE in txt
    assert "Converted with Marker 1.10.2" in txt
    assert "(sections/1-first-chapter/1-1-introduction.html)" in txt
    assert ".md)" not in txt.replace("full.md", "")
    assert "full.md" in txt


def test_llms_txt_credits_docling(record, fetch_record, structure_record):
    record["converter"], record["converter_version"] = "docling", "2.151.1"
    meta = contract_meta(record, fetch_record, structure_record)
    assert "Converted with Docling 2.151.1" in build_llms_txt(meta)


def test_bundle_entries_are_sorted_by_path(record, fetch_record, structure_record):
    meta = contract_meta(record, fetch_record, structure_record)
    entries = bundle_entries(meta, _bodies(record), {"p003-f01.webp": b"x"}, "l", "h", "m")
    names = [n for n, _ in entries]
    assert names == sorted(names)
    assert {"full.html", "full.md", "llms.txt", "meta.json"} <= set(names)


def test_bundle_entries_optional_argument_names_match_loose_constants():
    entries = bundle_entries(
        {}, {}, {}, "l", "h", "m", toc={},
        actions_bytes=b"{}", coverage_bytes=b"{}", targets_bytes=b"{}",
        glossary_bytes=b"{}", term_aliases_bytes=b"{}", crosswalk_bytes=b"{}",
        changelog_bytes=b"{}", action_register_bytes=b"{}")
    names = [name for name, _ in entries]
    assert names == sorted({*REQUIRED_LOOSE_FILES, *OPTIONAL_LOOSE_FILES, "style.css"})


def test_build_bundle_bytes_rejects_unsafe_arcnames():
    for bad in ("../evil", "/abs", "a/../b"):
        with pytest.raises(ValueError):
            build_bundle_bytes([(bad, b"x")])


def test_build_bundle_bytes_is_a_valid_reproducible_gzip():
    entries = [("a.txt", b"hello"), ("b/c.txt", b"world")]
    first, second = build_bundle_bytes(entries), build_bundle_bytes(entries)
    assert first == second
    with gzip.GzipFile(fileobj=io.BytesIO(first)) as gz:
        with tarfile.open(fileobj=io.BytesIO(gz.read())) as tar:
            assert tar.getnames() == ["a.txt", "b/c.txt"]


def test_index_entry_carries_policy_fields():
    meta = {"doc_slug": "a", "title": "A", "publisher": "P", "public_body_id": 1,
            "source_url": "https://e.org/a.pdf", "published_date": None, "page_count": 3,
            "chapters": [], "detection_method": "outline", "source_sha256": "x",
            "built_at": "2026-01-01T00:00:00+00:00"}
    fetch = {"policy_id": "national-sustainable-mobility-policy-nsmp",
             "policy_role": "action-plan"}
    entry = index_entry(fetch, meta, "a/bundle.tar.gz", "sha", 10)
    assert entry["policy_id"] == "national-sustainable-mobility-policy-nsmp"
    assert entry["policy_role"] == "action-plan"
    assert entry["figure_count"] == 0


def test_section_source_pages_collapse_to_first_last(record, fetch_record, structure_record,
                                                     assemble_dir, tmp_path):
    # assemble_html lists every page a section draws on: one page, or with gaps.
    record["sections"][0]["source_pages"] = [2, 3, 5]
    record["sections"][1]["source_pages"] = [4]
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    meta = json.loads(_read_bundle(public_root)["meta.json"])
    assert [s["source_pages"] for c in meta["chapters"] for s in c["sections"]] == [[2, 5], [4, 4]]


# --- input preflight ----------------------------------------------------

def test_preflight_passes_on_consistent_inputs(record, fetch_record, structure_record, assemble_dir):
    assert preflight_errors([record], {DOC: fetch_record}, {DOC: structure_record}, assemble_dir) == []


def test_preflight_refuses_empty_assemble_output(fetch_record, structure_record, assemble_dir):
    errs = preflight_errors([], {DOC: fetch_record}, {DOC: structure_record}, assemble_dir)
    assert [e["error_type"] for e in errs] == ["PublishBundlesInputMissing"]


def test_preflight_missing_fetch_output_is_one_error(record, structure_record, assemble_dir):
    errs = preflight_errors([record, {**record, "doc_slug": "other"}], {},
                            {DOC: structure_record, "other": structure_record}, assemble_dir)
    assert [e["error_type"] for e in errs] == ["PublishBundlesInputMissing"]
    assert "fetch_pdfs" in errs[0]["error_message"]


def test_preflight_missing_structure_output(record, fetch_record, assemble_dir):
    errs = preflight_errors([record], {DOC: fetch_record}, {}, assemble_dir)
    assert [e["error_type"] for e in errs] == ["PublishBundlesInputMissing"]


def test_preflight_record_without_fetch_record(record, fetch_record, structure_record, assemble_dir):
    other = {**record, "doc_slug": "other"}
    errs = preflight_errors([record, other], {DOC: fetch_record},
                            {DOC: structure_record, "other": structure_record}, assemble_dir)
    assert [(e["error_type"], e["context"]["doc_slug"]) for e in errs] == [
        ("PublishBundlesInputMismatch", "other")]


def test_preflight_record_without_structure_record(record, fetch_record, structure_record, assemble_dir):
    other = {**record, "doc_slug": "other"}
    errs = preflight_errors([record, other], {DOC: fetch_record, "other": fetch_record},
                            {DOC: structure_record}, assemble_dir)
    assert [(e["error_type"], e["context"]["doc_slug"]) for e in errs] == [
        ("PublishBundlesInputMismatch", "other")]


def test_preflight_missing_bundle_dir(record, fetch_record, structure_record, assemble_dir):
    errs = preflight_errors([{**record, "bundle_dir": "bundles/nope"}], {DOC: fetch_record},
                            {DOC: structure_record}, assemble_dir)
    assert errs[0]["error_type"] == "PublishBundlesInputMismatch" and "bundles/nope" in errs[0]["error_message"]


def test_preflight_held_document_needs_no_structure_or_bundle(
        record, fetch_record, structure_record, assemble_dir):
    held = {**record, "doc_slug": "held", "bundle_dir": "bundles/nope"}
    errs = preflight_errors([record, held],
                            {DOC: fetch_record, "held": {**fetch_record, "hold": "reason"}},
                            {DOC: structure_record}, assemble_dir)
    assert errs == []


def test_preflight_not_publishable_needs_no_structure_or_bundle(
        record, not_publishable_record, fetch_record, structure_record, assemble_dir):
    bad = {**not_publishable_record, "bundle_dir": "bundles/nope"}
    errs = preflight_errors([record, bad], {DOC: fetch_record, "broken-doc": fetch_record},
                            {DOC: structure_record}, assemble_dir)
    assert errs == []


def test_preflight_scoped_to_doc_ignores_other_documents(
        record, fetch_record, structure_record, assemble_dir):
    other = {**record, "doc_slug": "other"}
    assert preflight_errors([record, other], {DOC: fetch_record}, {DOC: structure_record},
                            assemble_dir, doc_slug=DOC) == []


def test_preflight_refuses_doc_not_in_records(
        record, fetch_record, structure_record, assemble_dir):
    errs = preflight_errors([record], {DOC: fetch_record}, {DOC: structure_record},
                            assemble_dir, doc_slug="gone")
    assert [e["error_type"] for e in errs] == ["PublishBundlesInputMismatch"]
    assert errs[0]["context"]["doc_slug"] == "gone"


def _main_fixture(tmp_path, monkeypatch, record, structure_record, fetch_record=None):
    """A temp steps/ tree plus an already-published public root, with `main()`
    pointed at them. `fetch_record=None` leaves fetch_pdfs/output.json absent."""
    steps = tmp_path / "steps"
    assemble = steps / "assemble_html"
    _write_bundle_dir(assemble, DOC, record)
    outputs = {"assemble_html": record, "detect_structure": structure_record,
               "fetch_pdfs": fetch_record}
    for name, rec in outputs.items():
        if rec is not None:
            (steps / name).mkdir(parents=True, exist_ok=True)
            (steps / name / "output.json").write_text(json.dumps({"results": [rec]}))

    public_root = tmp_path / "public_root"
    (public_root / "existing-doc").mkdir(parents=True)
    (public_root / "existing-doc" / "bundle.tar.gz").write_bytes(b"sentinel")
    (public_root / "index.json").write_bytes(b'{"old": true}')

    step_dir = tmp_path / "step"
    step_dir.mkdir()
    monkeypatch.setattr(publish_module, "STEP_DIR", step_dir)
    monkeypatch.setattr(publish_module, "load_documents", lambda: [{
        "doc_slug": DOC, "companions": [], "section_titles": {},
        **_curated("walking-and-cycling")}])
    out = tmp_path / "out.json"
    monkeypatch.setattr(sys, "argv", [
        "process.py", "--input", str(assemble / "output.json"),
        "--public-root", str(public_root),
        "--bundle-assets-root", str(_bundle_assets_root(tmp_path)),
        "--output", str(out), "--force"])
    return step_dir, public_root, out


def _assert_untouched(public_root, out):
    assert (public_root / "existing-doc" / "bundle.tar.gz").read_bytes() == b"sentinel"
    assert (public_root / "index.json").read_bytes() == b'{"old": true}'
    assert not out.exists()


def test_main_refuses_missing_fetch_output_and_leaves_published_files(
        record, structure_record, tmp_path, monkeypatch, capsys):
    step_dir, public_root, out = _main_fixture(tmp_path, monkeypatch, record, structure_record)

    with pytest.raises(SystemExit) as exc:
        publish_module.main()

    assert exc.value.code == 1
    _assert_untouched(public_root, out)
    errors = json.loads((step_dir / "errors.json").read_text())
    assert [(e["step"], e["error_type"]) for e in errors] == [
        ("publish_bundles", "PublishBundlesInputMissing")]
    assert "fetch_pdfs" in errors[0]["error_message"]
    assert "fetch_pdfs" in capsys.readouterr().err


def test_main_exits_on_guard_error_from_process_without_finalizing(
        record, structure_record, fetch_record, tmp_path, monkeypatch, capsys):
    step_dir, public_root, out = _main_fixture(
        tmp_path, monkeypatch, record, structure_record, fetch_record)
    error = {"error_type": "SomeGuard", "error_message": "refused by guard", "context": {}}

    def refusing_process(*args, **kwargs):
        (step_dir / "errors.json").write_text(json.dumps([error]))
        raise PublishGuardError([error])

    monkeypatch.setattr(publish_module, "process", refusing_process)

    with pytest.raises(SystemExit) as exc:
        publish_module.main()

    assert exc.value.code == 1
    _assert_untouched(public_root, out)
    assert json.loads((step_dir / "errors.json").read_text()) == [error]
    assert "refused by guard" in capsys.readouterr().err


@pytest.mark.parametrize("force", [False, True])
def test_main_refuses_doc_not_in_assemble_output(
        force, record, structure_record, fetch_record, tmp_path, monkeypatch, capsys):
    step_dir, public_root, out = _main_fixture(
        tmp_path, monkeypatch, record, structure_record, fetch_record)
    publish_module.main()
    published = [public_root / DOC / "bundle.tar.gz", public_root / "index.json", out]
    before = [p.read_bytes() for p in published]
    argv = [a for a in sys.argv if a != "--force"] + ["--doc", "gone"]
    monkeypatch.setattr(sys, "argv", argv + (["--force"] if force else []))

    with pytest.raises(SystemExit) as exc:
        publish_module.main()

    assert exc.value.code == 1
    assert [p.read_bytes() for p in published] == before
    errors = json.loads((step_dir / "errors.json").read_text())
    assert [(e["error_type"], e["error_message"], e["context"]) for e in errors] == [
        ("PublishBundlesInputMismatch", "--doc names a document not in assemble_html output",
         {"doc_slug": "gone"})]
    assert "gone" in capsys.readouterr().err


# --- index verification --------------------------------------------------

def test_index_errors_none_after_a_clean_publish(record, fetch_record, structure_record, assemble_dir, tmp_path):
    step_dir, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    results = json.loads((step_dir / "output.json").read_text())["results"]
    assert index_errors(results, {DOC}, public_root) == []


def test_resumed_run_keeps_skipped_document_errors(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    step_dir, _public_root = _publish(tmp_path, record, fetch_record, structure_record,
                                       assemble_dir)
    old = {"step": "publish_bundles", "timestamp": "2026-01-01T00:00:00+00:00",
           "error_type": "OldError", "error_message": "old",
           "context": {"doc_slug": DOC}}
    (step_dir / "errors.json").write_text(json.dumps([old]))
    _publish(tmp_path, record, fetch_record, structure_record, assemble_dir, force=False)
    assert json.loads((step_dir / "errors.json").read_text()) == [old]
    _publish(tmp_path, record, fetch_record, structure_record, assemble_dir, force=True)
    assert all(e.get("error_type") != "OldError"
               for e in json.loads((step_dir / "errors.json").read_text()))


def test_verification_exception_leaves_previous_errors_untouched(
        record, fetch_record, structure_record, assemble_dir, tmp_path, monkeypatch):
    step_dir, _public_root = _publish(tmp_path, record, fetch_record, structure_record,
                                       assemble_dir)
    old = {"step": "publish_bundles", "timestamp": "2026-01-01T00:00:00+00:00",
           "error_type": "OldError", "error_message": "old",
           "context": {"doc_slug": DOC}}
    (step_dir / "errors.json").write_text(json.dumps([old]))

    def boom(*args, **kwargs):
        raise RuntimeError("verification crashed")

    monkeypatch.setattr(publish_module, "index_errors", boom)
    with pytest.raises(RuntimeError, match="verification crashed"):
        _publish(tmp_path, record, fetch_record, structure_record, assemble_dir,
                 force=False)
    assert json.loads((step_dir / "errors.json").read_text()) == [old]


def test_resume_into_a_different_public_root_stops_before_writing_the_index(record, fetch_record, structure_record, assemble_dir, tmp_path):
    _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    other_root = tmp_path / "other" / "documents"
    with pytest.raises(PublishGuardError):
        run_process(tmp_path, [record], {DOC: fetch_record}, {DOC: structure_record}, assemble_dir, force=False, public_root=other_root)
    assert not other_root.exists()
    logged = json.loads((tmp_path / "publish_bundles" / "errors.json").read_text())
    assert [(e["error_type"], e["error_message"], e["context"]) for e in logged] == [
        ("PublishBundlesIndexMismatch",
         "bundle not found under public_root; build archives with "
         "`python scripts/build_document_bundles.py`, then rerun with --force and without --doc",
         {"doc_slug": DOC})]


def test_stale_result_for_removed_document_stops(record, fetch_record, structure_record, assemble_dir, tmp_path):
    step_dir, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    before = (public_root / "index.json").read_bytes()
    other = {**record, "doc_slug": "other"}   # DOC itself is no longer in the run
    with pytest.raises(PublishGuardError) as e:
        run_process(tmp_path, [other], {"other": fetch_record}, {"other": structure_record}, assemble_dir, force=False, public_root=public_root, doc_slug="other")
    assert "PublishBundlesStaleResult" in {x["error_type"] for x in e.value.errors}
    assert (public_root / "index.json").read_bytes() == before
    assert (public_root / DOC / "bundle.tar.gz").exists()


def test_changed_bundle_bytes_stop(record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    (public_root / DOC / "bundle.tar.gz").write_bytes(b"tampered")
    with pytest.raises(PublishGuardError):
        run_process(tmp_path, [record], {DOC: fetch_record}, {DOC: structure_record}, assemble_dir, force=False, public_root=public_root)


def test_same_size_bundle_with_a_different_sha256_is_a_mismatch(record, fetch_record, structure_record, assemble_dir, tmp_path):
    step_dir, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    results = json.loads((step_dir / "output.json").read_text())["results"]
    bundle = public_root / DOC / "bundle.tar.gz"
    bundle.write_bytes(b"x" * bundle.stat().st_size)
    assert [(e["error_type"], e["error_message"]) for e in index_errors(results, {DOC}, public_root)] == [
        ("PublishBundlesIndexMismatch", "bundle on disk does not match its result; rerun with --force and without --doc")]


def test_failed_result_for_removed_document_is_stale(tmp_path):
    results = [{"doc_slug": "gone", "status": "failed", "reason": "held", "message": "x"}]
    assert index_errors(results, {DOC}, tmp_path) == [{
        "step": "publish_bundles",
        "error_type": "PublishBundlesStaleResult",
        "error_message": "result from an earlier run for a document not in assemble_html output; rerun with --force and without --doc",
        "context": {"doc_slug": "gone"}}]


def _publish_two(tmp_path, record, fetch_record, structure_record, assemble_dir):
    """Publish DOC and a second document "b". Returns process()'s inputs."""
    records = [record, {**record, "doc_slug": "b"}]
    fetched = {DOC: fetch_record, "b": fetch_record}
    structures = {DOC: structure_record, "b": structure_record}
    step_dir, public_root = run_process(tmp_path, records, fetched, structures, assemble_dir)
    return records, fetched, structures, step_dir, public_root


@pytest.mark.parametrize("damage, error_type", [
    ("removed_from_records", "PublishBundlesStaleResult"),
    ("bundle_deleted", "PublishBundlesIndexMismatch"),
])
def test_refusal_happens_before_anything_is_written(
        damage, error_type, record, fetch_record, structure_record, assemble_dir, tmp_path):
    records, fetched, structures, step_dir, public_root = _publish_two(
        tmp_path, record, fetch_record, structure_record, assemble_dir)
    if damage == "removed_from_records":
        records = records[:1]
    else:
        (public_root / "b" / "bundle.tar.gz").unlink()
    fetched[DOC] = {**fetch_record, "hold": "withheld"}   # would remove DOC's directory
    output = step_dir / "output.json"
    before = (output.read_bytes(), output.stat().st_mtime_ns,
              (public_root / "index.json").read_bytes())
    writer = IncrementalWriter(output, "publish_bundles", key_field="doc_slug",
                               force=True, target_key=DOC)

    with pytest.raises(PublishGuardError) as e:
        process(records, fetched, structures, assemble_dir, step_dir, public_root,
                writer, doc_slug=DOC,
                bundle_assets_root=_bundle_assets_root(tmp_path))

    assert [(x["error_type"], x["context"]["doc_slug"]) for x in e.value.errors] == [
        (error_type, "b")]
    assert (public_root / DOC / "bundle.tar.gz").exists()
    assert (output.read_bytes(), output.stat().st_mtime_ns,
            (public_root / "index.json").read_bytes()) == before
    assert len(json.loads((step_dir / "errors.json").read_text())) == 1


def test_bundle_failing_verification_after_the_loop_stops_before_the_index(
        record, fetch_record, structure_record, assemble_dir, tmp_path, monkeypatch):
    write_document = publish_module._write_document

    def write_then_lose_bundle(*args, **kwargs):
        entry = write_document(*args, **kwargs)
        (args[-1] / entry["bundle"]).unlink()
        return entry

    monkeypatch.setattr(publish_module, "_write_document", write_then_lose_bundle)
    with pytest.raises(PublishGuardError):
        _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    assert not (tmp_path / "public" / "documents" / "index.json").exists()


@pytest.mark.parametrize("field", ["bundle", "bundle_bytes", "bundle_sha256"])
def test_published_result_lacking_a_bundle_field_is_a_mismatch(field, tmp_path):
    result = {"doc_slug": DOC, "status": "published", "bundle": f"{DOC}/bundle.tar.gz",
              "bundle_bytes": 1, "bundle_sha256": "x"}
    del result[field]
    assert [(e["error_type"], e["error_message"])
            for e in index_errors([result], {DOC}, tmp_path)] == [
        ("PublishBundlesIndexMismatch",
         "result lacks bundle fields; rerun with --force and without --doc")]


@pytest.mark.parametrize("have_records, count", [(False, 3), (True, 2)])
def test_preflight_reports_each_missing_input_once(have_records, count, record, assemble_dir):
    errs = preflight_errors([record] if have_records else [], {}, {}, assemble_dir)
    assert [e["error_type"] for e in errs] == ["PublishBundlesInputMissing"] * count
    assert len({e["error_message"] for e in errs}) == count


def test_doc_run_with_nothing_stale_is_not_refused(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    records, fetched, structures, step_dir, public_root = _publish_two(
        tmp_path, record, fetch_record, structure_record, assemble_dir)
    writer = IncrementalWriter(step_dir / "output.json", "publish_bundles",
                               key_field="doc_slug", force=True, target_key=DOC)
    process(records, fetched, structures, assemble_dir, step_dir, public_root,
            writer, doc_slug=DOC,
            bundle_assets_root=_bundle_assets_root(tmp_path))
    index = json.loads((public_root / "index.json").read_text())
    assert [d["doc_slug"] for d in index["documents"]] == ["b", DOC]
    assert json.loads((step_dir / "errors.json").read_text()) == []


# --- slug-set guard (document-html-cleanup-fixes D8) ------------------------

def _renamed_record(record, assemble_dir, tmp_path):
    """A copy of `record` with section 1-1 renamed, and a matching bundle dir."""
    import shutil
    renamed = json.loads(json.dumps(record))
    renamed["sections"][0]["slug"] = "1-1-renamed"
    renamed["sections"][0]["key"] = "1-first-chapter/1-1-renamed"
    renamed["sections"][0]["file"] = "sections/1-first-chapter/1-1-renamed.html"
    new_dir = tmp_path / "assemble_renamed"
    shutil.copytree(assemble_dir, new_dir)
    old = new_dir / "bundles" / DOC / "sections/1-first-chapter/1-1-introduction.html"
    shutil.copy(old, new_dir / "bundles" / DOC / "sections/1-first-chapter/1-1-renamed.html")
    return renamed, new_dir


def test_slug_change_blocked_and_published_dir_preserved(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _step, public_root = _publish(tmp_path, record, fetch_record, structure_record,
                                  assemble_dir)
    before = {name: (public_root / DOC / name).read_bytes()
              for name in ("meta.json", "bundle.tar.gz", "full.html")}
    assets_root = _bundle_assets_root(tmp_path) / DOC
    before_assets = {p.relative_to(assets_root).as_posix(): p.read_bytes()
                     for p in assets_root.rglob("*") if p.is_file()}
    renamed, new_dir = _renamed_record(record, assemble_dir, tmp_path)
    other = {**record, "doc_slug": "other"}
    step_dir, public_root = run_process(
        tmp_path, [renamed, other], {DOC: fetch_record, "other": fetch_record},
        {DOC: structure_record, "other": structure_record}, new_dir,
        public_root=public_root)
    # The renamed document failed; the other document still published.
    index = json.loads((public_root / "index.json").read_text())
    assert [d["doc_slug"] for d in index["documents"]] == ["other"]
    assert [(f["doc_slug"], f["reason"]) for f in index["failed"]] == [
        (DOC, "slug_changed")]
    errors = json.loads((step_dir / "errors.json").read_text())
    slug_errors = [e for e in errors if e["error_type"] == "PublishBundlesSlugChanged"]
    assert len(slug_errors) == 1
    assert slug_errors[0]["context"]["added"] == ["1-first-chapter/1-1-renamed"]
    assert slug_errors[0]["context"]["removed"] == ["1-first-chapter/1-1-introduction"]
    # The existing published directory and its archive-only files are byte-identical.
    for name, data in before.items():
        assert (public_root / DOC / name).read_bytes() == data
    after_assets = {p.relative_to(assets_root).as_posix(): p.read_bytes()
                    for p in assets_root.rglob("*") if p.is_file()}
    assert after_assets == before_assets


def test_slug_change_published_with_opt_in(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _step, public_root = _publish(tmp_path, record, fetch_record, structure_record,
                                  assemble_dir)
    renamed, new_dir = _renamed_record(record, assemble_dir, tmp_path)
    step_dir, public_root = run_process(
        tmp_path, [renamed], {DOC: fetch_record}, {DOC: structure_record}, new_dir,
        public_root=public_root, allow_slug_changes=True)
    index = json.loads((public_root / "index.json").read_text())
    assert [d["doc_slug"] for d in index["documents"]] == [DOC]
    meta = json.loads((public_root / DOC / "meta.json").read_text())
    slugs = [s["slug"] for c in meta["chapters"] for s in c["sections"]]
    assert slugs == ["1-1-renamed", "2-1-tables"]
    assert json.loads((step_dir / "errors.json").read_text()) == []



# --- companions (track-pending-companion-documents) --------------------------

ANNEX = {"kind": "annex-of-actions", "title": "Fixture Annex of Actions",
         "landing_url": "https://example.org/publications/fixture/", "status": "pending",
         "doc_slug": None, "evidence": "(Actions in bold appear in the Annex)",
         "checked_on": "2026-12-17", "expected_fields": ["lead", "deadline", "output", "kpi"]}
WATCHER_FIELDS = {"last_checked_at", "check_outcome"}


def _check(at, outcome="unchanged", companion=ANNEX):
    return {DOC: {"doc_slug": DOC, "companions": [{
        "kind": companion["kind"], "title": companion["title"],
        "landing_url": companion["landing_url"], "fingerprint": "f" * 64, "links": [],
        "last_checked_at": at, "last_success_at": at, "check_outcome": outcome,
        "new_links": []}]}}


def _actions(flags):
    return {"doc_slug": DOC, "contract_version": "3.2.0",
            "actions": [{"id": f"A/{i}", "in_annex": f} for i, f in enumerate(flags)]}


def _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir, *,
           companions=None, checks=None, actions=None, force=True):
    step_dir = tmp_path / "publish_bundles"
    step_dir.mkdir(parents=True, exist_ok=True)
    public_root = tmp_path / "public" / "documents"
    writer = IncrementalWriter(step_dir / "output.json", "publish_bundles",
                               key_field="doc_slug", force=force)
    process([record], {DOC: fetch_record}, {DOC: structure_record}, assemble_dir,
            step_dir, public_root, writer,
            companions_by_doc={DOC: companions} if companions is not None else {},
            checks_by_doc=checks or {},
            actions_by_doc={DOC: actions} if actions is not None else {},
            bundle_assets_root=_bundle_assets_root(tmp_path))
    writer.finalize()
    index = json.loads((public_root / "index.json").read_text())
    meta = json.loads((public_root / DOC / "meta.json").read_text()) \
        if (public_root / DOC / "meta.json").exists() else None
    return index, meta, public_root


def _count_builds(monkeypatch):
    calls = []
    real = publish_module._write_document

    def counting(record, *a, **kw):
        calls.append(record["doc_slug"])
        return real(record, *a, **kw)

    monkeypatch.setattr(publish_module, "_write_document", counting)
    return calls


# 3.1a expected_action_count

def test_expected_action_count_counts_in_annex_actions():
    from steps.publish_bundles.process import expected_action_count
    assert expected_action_count(ANNEX, _actions([True, True, False, True, False])) == 3


def test_expected_action_count_is_null_without_actions_json():
    from steps.publish_bundles.process import expected_action_count
    assert expected_action_count(ANNEX, None) is None


def test_expected_action_count_is_null_for_a_kind_with_no_recorded_membership():
    # Only annex membership is recorded on an action (`in_annex`); nothing
    # records whether an action appears in an `appendix` or `other` companion.
    from steps.publish_bundles.process import expected_action_count
    assert expected_action_count(dict(ANNEX, kind="appendix"), _actions([True])) is None


def test_expected_action_count_reaches_meta_json(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _i, meta, _p = _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir,
                          companions=[ANNEX], actions=_actions([True, True, False, True, False]))
    assert meta["companions"][0]["expected_action_count"] == 3


# 3.2 meta.json

def test_meta_json_carries_curated_companions_without_watcher_fields(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _i, meta, public_root = _run_c(tmp_path, record, fetch_record, structure_record,
                                   assemble_dir, companions=[ANNEX], checks=_check("2026-12-17T09:00:00+00:00"))
    assert meta["companions"] == [{**ANNEX, "expected_action_count": None}]
    assert not WATCHER_FIELDS & set(meta["companions"][0])
    # The copy inside the bundle is the same.
    assert json.loads(_read_bundle(public_root)["meta.json"])["companions"] == meta["companions"]


def test_meta_json_companions_is_empty_when_none_declared(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _i, meta, _p = _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir)
    assert meta["companions"] == []


def test_meta_json_expected_fields_is_empty_when_not_declared(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    bare = {k: v for k, v in ANNEX.items() if k != "expected_fields"}
    _i, meta, _p = _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir,
                          companions=[bare])
    assert meta["companions"][0]["expected_fields"] == []


def test_check_time_does_not_change_the_bundle(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    shas = []
    for n, at in enumerate(("2026-12-17T09:00:00+00:00", "2026-12-18T10:00:00+00:00")):
        index, _m, public_root = _run_c(
            tmp_path / f"run{n}", record, fetch_record, structure_record, assemble_dir,
            companions=[ANNEX], checks=_check(at, "unreachable" if n else "unchanged"))
        shas.append((index["documents"][0]["bundle_sha256"],
                     (public_root / DOC / "meta.json").read_bytes()))
    assert shas[0] == shas[1]


# 3.1 dirty tracking

def test_editing_only_companions_rebuilds_meta_json_on_an_unforced_run(
        record, fetch_record, structure_record, assemble_dir, tmp_path, monkeypatch):
    _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir, companions=[ANNEX])
    builds = _count_builds(monkeypatch)
    edited = dict(ANNEX, checked_on="2026-12-20")
    _i, meta, _p = _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir,
                          companions=[edited], force=False)
    assert builds == [DOC]
    assert meta["companions"][0]["checked_on"] == "2026-12-20"


def test_unchanged_companions_do_not_rebuild_on_an_unforced_run(
        record, fetch_record, structure_record, assemble_dir, tmp_path, monkeypatch):
    _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir, companions=[ANNEX])
    builds = _count_builds(monkeypatch)
    _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir,
           companions=[ANNEX], checks=_check("2026-12-18T09:00:00+00:00"), force=False)
    assert builds == []


def test_a_changed_action_count_rebuilds_on_an_unforced_run(
        record, fetch_record, structure_record, assemble_dir, tmp_path, monkeypatch):
    _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir, companions=[ANNEX])
    builds = _count_builds(monkeypatch)
    _i, meta, _p = _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir,
                          companions=[ANNEX], actions=_actions([True]), force=False)
    assert builds == [DOC]
    assert meta["companions"][0]["expected_action_count"] == 1


# 3.3 index.json overlay

def test_index_overlays_the_latest_check_on_a_published_entry(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    index, _m, _p = _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir,
                           companions=[ANNEX],
                           checks=_check("2026-12-17T09:00:00+00:00", "unreachable"))
    (c,) = index["documents"][0]["companions"]
    assert c == {**ANNEX, "expected_action_count": None,
                 "last_checked_at": "2026-12-17T09:00:00+00:00",
                 "check_outcome": "unreachable"}
    assert c["checked_on"] == "2026-12-17"


def test_index_watcher_fields_are_null_when_never_checked(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    index, _m, _p = _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir,
                           companions=[ANNEX])
    (c,) = index["documents"][0]["companions"]
    assert c["last_checked_at"] is None and c["check_outcome"] is None


def test_index_watcher_fields_are_null_for_a_published_companion(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    published = dict(ANNEX, status="published", doc_slug="fixture-annex")
    index, _m, _p = _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir,
                           companions=[published], checks=_check("2026-12-17T09:00:00+00:00"))
    (c,) = index["documents"][0]["companions"]
    assert c["doc_slug"] == "fixture-annex"
    assert c["last_checked_at"] is None and c["check_outcome"] is None


def test_index_companions_is_empty_when_none_declared(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    index, _m, _p = _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir)
    assert index["documents"][0]["companions"] == []


def test_index_refreshes_the_check_without_a_rebuild(
        record, fetch_record, structure_record, assemble_dir, tmp_path, monkeypatch):
    _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir,
           companions=[ANNEX], checks=_check("2026-12-17T09:00:00+00:00"))
    builds = _count_builds(monkeypatch)
    index, _m, _p = _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir,
                           companions=[ANNEX], force=False,
                           checks=_check("2026-12-18T09:00:00+00:00", "changed"))
    assert builds == []
    (c,) = index["documents"][0]["companions"]
    assert (c["last_checked_at"], c["check_outcome"]) == ("2026-12-18T09:00:00+00:00", "changed")


def test_held_document_still_lists_its_companions_in_failed(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    held = dict(fetch_record, hold="Under review.")
    index, meta, _p = _run_c(tmp_path, record, held, structure_record, assemble_dir,
                             companions=[ANNEX],
                             checks=_check("2026-12-17T09:00:00+00:00", "unreachable"))
    assert meta is None and index["documents"] == []
    (failed,) = index["failed"]
    assert failed["reason"] == "held"
    (c,) = failed["companions"]
    assert c["status"] == "pending" and c["check_outcome"] == "unreachable"


def test_not_publishable_document_lists_empty_companions_in_failed(
        not_publishable_record, fetch_record, structure_record, assemble_dir, tmp_path):
    index, _m, _p = _run_c(tmp_path, not_publishable_record, fetch_record,
                           structure_record, assemble_dir)
    (failed,) = index["failed"]
    assert failed["companions"] == []


def test_load_actions_reads_the_built_actions_json_file(tmp_path):
    from steps.publish_bundles.process import ACTIONS_STEP, _load_actions, expected_action_count
    path = tmp_path / ACTIONS_STEP / DOC / "actions.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(_actions([True, False, True, True, False])))
    found = _load_actions(tmp_path, [DOC, "no-actions-doc"])
    assert set(found) == {DOC}
    assert expected_action_count(ANNEX, found.get(DOC)) == 3
    assert expected_action_count(ANNEX, found.get("no-actions-doc")) is None


# 3.4 the contract documents exactly what is published

def _contract_json_blocks():
    contract = (Path(__file__).parent.parent / "document-bundle-contract.md").read_text(
        encoding="utf-8")
    return [json.loads(b) for b in re.findall(r"```json\n(.*?)```", contract, re.S)]


def test_contract_json_examples_parse_and_declare_the_current_version():
    blocks = _contract_json_blocks()
    assert blocks
    (index_example,) = [b for b in blocks if "generated_at" in b]
    assert index_example["version"] == CONTRACT_VERSION


def test_contract_companion_examples_match_the_published_fields(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    blocks = _contract_json_blocks()
    (index_example,) = [b for b in blocks if "generated_at" in b]
    (meta_example,) = [b for b in blocks if "chapters" in b and "companions" in b]
    index, meta, _p = _run_c(tmp_path, record, fetch_record, structure_record, assemble_dir,
                             companions=[ANNEX], checks=_check("2026-12-17T09:00:00+00:00"))
    assert set(meta_example["companions"][0]) == set(meta["companions"][0])
    assert (set(index_example["documents"][0]["companions"][0])
            == set(index["documents"][0]["companions"][0]))
    assert "companions" in index_example["failed"][0]


# --- reading order, word counts, titles, toc.json and section Markdown --------

def _copy_record(record):
    return json.loads(json.dumps(record))


def test_chapter_sections_publish_in_source_page_order_and_number_is_printed(
        record, fetch_record):
    from steps.publish_bundles.process import contract_meta

    rec = _copy_record(record)
    rec["sections"] = [
        _section("1-first-chapter", "Transport", "15-5-actions", "15.5 Actions",
                 1505, [5, 6], [], "<p>action table</p>"),
        _section("1-first-chapter", "Transport", "overview", "Key Messages",
                 1600, [2, 2], [], "<h2>Key Messages</h2><p>opening</p>"),
    ]
    structure = {"doc_slug": DOC, "detection_method": "outline", "nodes": [
        {"slug": "1-first-chapter", "title": "Transport", "order": 1600, "number": "15",
         "title_source": "source", "artefact_title": False},
        {"slug": "15-5-actions", "title": "15.5 Actions", "order": 1505, "number": "15.5",
         "title_source": "source", "artefact_title": False},
    ]}
    bodies = {s["file"]: "<p>content</p>" for s in rec["sections"]}
    meta = contract_meta(rec, fetch_record, structure, section_bodies=bodies)
    chapter = meta["chapters"][0]
    assert [s["slug"] for s in chapter["sections"]] == ["overview", "15-5-actions"]
    assert chapter["number"] == "15"
    assert chapter["order"] == 1600                      # positional order unchanged
    assert [s["order"] for s in chapter["sections"]] == [1600, 1505]
    assert [s["slug"] for s in chapter["sections"]] == ["overview", "15-5-actions"]


def test_html_word_counts_separate_tag_boundaries_and_table_words():
    from steps.assemble_html.cut import html_word_counts

    words, table_words = html_word_counts(
        "<table><tr><th>Action<br>Number</th><th>Actions</th></tr></table>")
    assert (words, table_words) == (3, 3)
    words, table_words = html_word_counts(
        "<p>one two</p><table><tr><td>three four</td></tr></table>")
    assert (words, table_words) == (4, 2)


def test_contract_meta_word_counts_come_from_section_html_and_sum_per_chapter(
        record, fetch_record):
    from steps.publish_bundles.process import contract_meta

    rec = _copy_record(record)
    html = '<p>one two</p><table><tr><td>three four</td></tr></table>'
    rec["sections"] = [_section("1-first-chapter", "1 First Chapter", "1-1-introduction",
                                "1.1 Introduction", 101, [2, 2], [], html)]
    structure = {"doc_slug": DOC, "detection_method": "numbering", "nodes": [
        {"slug": "1-first-chapter", "title": "1 First Chapter", "order": 100,
         "title_source": "source", "artefact_title": False}]}
    meta = contract_meta(rec, fetch_record, structure,
                         section_bodies={rec["sections"][0]["file"]: html})
    section = meta["chapters"][0]["sections"][0]
    assert (section["word_count"], section["table_word_count"]) == (4, 2)
    assert meta["chapters"][0]["word_count"] == 4
    assert meta["chapters"][0]["table_word_count"] == 2


def _title_structure(chapter_title="Source Chapter", chapter_source="source",
                     chapter_artefact=False, section_title="Source Section",
                     section_source="source", section_artefact=False):
    return {"doc_slug": DOC, "detection_method": "outline", "nodes": [
        {"slug": "1-first-chapter", "title": chapter_title, "order": 100, "number": None,
         "title_source": chapter_source, "artefact_title": chapter_artefact},
        {"slug": "1-1-introduction", "title": section_title, "order": 101,
         "number": "1.1", "title_source": section_source,
         "artefact_title": section_artefact},
        {"slug": "2-second-chapter", "title": "Second Chapter", "order": 200,
         "number": "2", "title_source": "source", "artefact_title": False},
        {"slug": "2-1-tables", "title": "Tables", "order": 201, "number": "2.1",
         "title_source": "source", "artefact_title": False},
    ]}


def _title_bodies(record, first="<p>body</p>"):
    bodies = {s["file"]: "<p>body</p>" for s in record["sections"]}
    bodies["sections/1-first-chapter/1-1-introduction.html"] = first
    return bodies


def test_curated_section_titles_win_and_conflict_is_logged(record, fetch_record):
    from steps.publish_bundles.process import contract_meta

    structure = _title_structure(section_source="override")
    problems = []
    meta = contract_meta(
        record, fetch_record, structure, section_bodies=_title_bodies(record),
        section_titles={"1-first-chapter": "Curated Chapter",
                        "1-1-introduction": "Curated Section"},
        problems=problems)
    chapter = meta["chapters"][0]
    assert (chapter["title"], chapter["title_source"], chapter["title_confidence"]) == (
        "Curated Chapter", "override", "high")
    section = chapter["sections"][0]
    assert (section["title"], section["title_source"], section["title_confidence"]) == (
        "Curated Section", "override", "high")
    assert [p["error_type"] for p in problems] == ["ConflictingTitleOverride"]
    assert problems[0]["context"] == {"slug": "1-first-chapter"} or \
        problems[0]["context"]["slug"] == "1-1-introduction"
    assert any(p["context"]["slug"] == "1-1-introduction" for p in problems)


def test_unknown_curated_slug_logs_informational_and_document_publishes(
        record, fetch_record):
    from steps.publish_bundles.process import contract_meta

    problems = []
    meta = contract_meta(record, fetch_record, _title_structure(),
                         section_bodies=_title_bodies(record),
                         section_titles={"no-such-slug": "Ignored"},
                         problems=problems)
    assert [p["error_type"] for p in problems] == ["UnknownSectionTitleSlug"]
    assert problems[0]["context"] == {"slug": "no-such-slug"}
    assert len(meta["chapters"]) == 2


def test_artefact_title_derives_from_first_non_artefact_heading(record, fetch_record):
    from steps.publish_bundles.process import contract_meta

    structure = _title_structure(section_title="DRAFT 1", section_artefact=True)
    html = ('<h2>DRAFT 2</h2><p>lead</p>'
            '<h3>Making Family Farms More Sustainable</h3><p>body</p>')
    meta = contract_meta(record, fetch_record, structure,
                         section_bodies=_title_bodies(record, html))
    section = meta["chapters"][0]["sections"][0]
    assert (section["title"], section["title_source"], section["title_confidence"]) == (
        "Making Family Farms More Sustainable", "derived", "low")


def test_chapter_derives_from_its_first_section_by_page_and_no_heading_gives_pages(
        record, fetch_record):
    from steps.publish_bundles.process import contract_meta

    rec = _copy_record(record)
    rec["sections"] = [
        _section("1-first-chapter", "DRAFT 1", "late", "DRAFT 1", 101, [5, 6], [],
                 "<h2>Later Heading</h2><p>late</p>"),
        _section("1-first-chapter", "DRAFT 1", "overview", "DRAFT 1", 1600, [2, 2], [],
                 "<h2>Early Heading</h2><p>early</p>"),
    ]
    structure = {"doc_slug": DOC, "detection_method": "outline", "nodes": [
        {"slug": "1-first-chapter", "title": "DRAFT 1", "order": 1600,
         "title_source": "source", "artefact_title": True},
        {"slug": "late", "title": "DRAFT 1", "order": 101,
         "title_source": "source", "artefact_title": True},
    ]}
    bodies = {s["file"]: "<p>x</p>" for s in rec["sections"]}
    bodies["sections/1-first-chapter/overview.html"] = "<h2>Early Heading</h2><p>early</p>"
    bodies["sections/1-first-chapter/late.html"] = "<h2>Later Heading</h2><p>late</p>"
    meta = contract_meta(rec, fetch_record, structure, section_bodies=bodies)
    chapter = meta["chapters"][0]
    assert (chapter["title"], chapter["title_source"], chapter["title_confidence"]) == (
        "Early Heading", "derived", "low")
    overview = chapter["sections"][0]
    assert overview["slug"] == "overview"
    assert (overview["title"], overview["title_source"]) == ("Early Heading", "derived")

    # No heading: a page label.
    rec2 = _copy_record(record)
    rec2["sections"] = [_section("1-first-chapter", "DRAFT 1", "1-1-introduction",
                                 "DRAFT 1", 101, [8, 9], [], "<p>no heading</p>")]
    structure2 = {"doc_slug": DOC, "detection_method": "outline", "nodes": [
        {"slug": "1-first-chapter", "title": "DRAFT 1", "order": 100,
         "title_source": "source", "artefact_title": True},
        {"slug": "1-1-introduction", "title": "DRAFT 1", "order": 101,
         "title_source": "source", "artefact_title": True},
    ]}
    bodies2 = {rec2["sections"][0]["file"]: "<p>no heading</p>"}
    meta2 = contract_meta(rec2, fetch_record, structure2, section_bodies=bodies2)
    assert meta2["chapters"][0]["sections"][0]["title"] == "Pages 8–9"
    assert meta2["chapters"][0]["sections"][0]["title_source"] == "derived"


def test_overview_inherits_chapter_and_front_matter_is_derived_high(record, fetch_record):
    from steps.publish_bundles.process import contract_meta

    rec = _copy_record(record)
    rec["sections"] = [
        _section("1-first-chapter", "Old", "overview", "Old", 101, [2, 2], [],
                 "<p>opening</p>"),
        _section("front-matter", "Front Matter", "front-matter", "Front Matter", 0,
                 [1, 1], [], "<p>cover</p>"),
    ]
    for s in rec["sections"]:
        if s["chapter"] == "front-matter":
            s["key"] = "front-matter/front-matter"
    structure = {"doc_slug": DOC, "detection_method": "outline", "nodes": [
        {"slug": "1-first-chapter", "title": "Old", "order": 100,
         "title_source": "source", "artefact_title": False},
    ]}
    bodies = {s["file"]: "<p>x</p>" for s in rec["sections"]}
    meta = contract_meta(rec, fetch_record, structure,
                         section_bodies=_title_bodies(rec),
                         section_titles={"1-first-chapter": "Cover"})
    chapters = {c["slug"]: c for c in meta["chapters"]}
    assert (chapters["1-first-chapter"]["title"], chapters["1-first-chapter"]["title_source"]) == (
        "Cover", "override")
    overview = chapters["1-first-chapter"]["sections"][0]
    assert (overview["title"], overview["title_source"]) == ("Cover", "override")
    front = chapters["front-matter"]
    assert (front["title"], front["title_source"], front["title_confidence"]) == (
        "Front Matter", "derived", "high")
    assert (front["sections"][0]["title"], front["sections"][0]["title_source"],
            front["sections"][0]["title_confidence"]) == ("Front Matter", "derived", "high")


def test_dominance_lowers_confidence_and_logs_candidates(record, fetch_record):
    from steps.publish_bundles.process import contract_meta

    rec = _copy_record(record)
    html = "<h2>1 Executive Summary</h2><p>one two three four five</p><h2>2 Agriculture</h2>"
    rec["sections"] = [_section("1-first-chapter", "Chapter", "1-1-introduction",
                                "Section", 101, [2, 2], [], html)]
    structure = {"doc_slug": DOC, "detection_method": "outline", "nodes": [
        {"slug": "1-first-chapter", "title": "Chapter", "order": 100,
         "title_source": "source", "artefact_title": False},
        {"slug": "1-1-introduction", "title": "Section", "order": 101,
         "title_source": "source", "artefact_title": False},
    ]}
    problems = []
    meta = contract_meta(rec, fetch_record, structure,
                         section_bodies={rec["sections"][0]["file"]: html},
                         problems=problems)
    chapter = meta["chapters"][0]
    assert chapter["title_confidence"] == "low"
    assert chapter["sections"][0]["title_confidence"] == "low"
    (entry,) = [p for p in problems if p["error_type"] == "DominantUnstructuredNode"]
    assert entry["context"]["slug"] == "1-first-chapter"
    assert entry["context"]["word_share"] >= 0.9
    assert entry["context"]["candidates"] == ["1 Executive Summary", "2 Agriculture"]
    assert [s["slug"] for s in chapter["sections"]] == ["1-1-introduction"]


def test_large_chapter_with_five_source_sections_stays_high(record, fetch_record):
    from steps.publish_bundles.process import contract_meta

    rec = _copy_record(record)
    sections = []
    structure_nodes = [{"slug": "1-first-chapter", "title": "Big Chapter", "order": 100,
                        "title_source": "source", "artefact_title": False},
                       {"slug": "2-second-chapter", "title": "Small Chapter", "order": 200,
                        "title_source": "source", "artefact_title": False}]
    bodies = {}
    for i in range(5):
        slug = f"s{i}"
        sec = _section("1-first-chapter", "Big Chapter", slug, f"Section {i}",
                       101 + i, [2, 2], [], "<p>x</p>")
        sections.append(sec)
        bodies[sec["file"]] = "<p>" + " ".join(["word"] * 184) + "</p>"
        structure_nodes.append({"slug": slug, "title": f"Section {i}", "order": 101 + i,
                                "title_source": "source", "artefact_title": False})
    small = _section("2-second-chapter", "Small Chapter", "small", "Small", 201,
                     [3, 3], [], "<p>x</p>")
    sections.append(small)
    bodies[small["file"]] = "<p>" + " ".join(["word"] * 80) + "</p>"
    structure_nodes.append({"slug": "small", "title": "Small", "order": 201,
                            "title_source": "source", "artefact_title": False})
    rec["sections"] = sections
    problems = []
    meta = contract_meta(rec, fetch_record,
                         {"doc_slug": DOC, "detection_method": "outline", "nodes": structure_nodes},
                         section_bodies=bodies, problems=problems)
    big = meta["chapters"][0]
    assert big["title_confidence"] == "high"
    assert all(s["title_confidence"] == "high" for s in big["sections"])
    assert not [p for p in problems if p["error_type"] == "DominantUnstructuredNode"]


def test_toc_json_shape_matches_meta_and_is_in_bundle_and_loose(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    structure = {**structure_record, "printed_contents": [
        {"title": "1 First Chapter", "number": "1", "level": 1, "source_page": 2}]}
    _s, public_root = _publish(tmp_path, record, fetch_record, structure, assemble_dir)
    toc_bytes = (public_root / DOC / "toc.json").read_bytes()
    members = _read_bundle(public_root)
    assert members["toc.json"] == toc_bytes
    toc = json.loads(toc_bytes)
    meta = json.loads(members["meta.json"])
    assert set(toc) == {"doc_slug", "title", "page_count", "contract_version",
                        "printed_contents", "chapters"}
    assert toc["contract_version"] == CONTRACT_VERSION
    assert toc["printed_contents"] == structure["printed_contents"]
    assert toc["doc_slug"] == meta["doc_slug"] and toc["title"] == meta["title"]
    for tc, mc in zip(toc["chapters"], meta["chapters"]):
        assert tc["slug"] == mc["slug"] and tc["title"] == mc["title"]
        assert tc["number"] == mc["number"]
        assert tc["source_pages"] == mc["source_pages"]
        assert tc["word_count"] == mc["word_count"] == sum(
            s["word_count"] for s in mc["sections"])
        assert tc["table_word_count"] == mc["table_word_count"]
        assert tc["action_count"] is None and tc["action_count_by_theme"] is None
        assert "assets" not in tc
        assert "order" not in tc
        for ts, ms in zip(tc["sections"], mc["sections"]):
            for field in ("slug", "title", "title_source", "title_confidence",
                          "source_pages", "word_count", "table_word_count", "md_file"):
                assert ts[field] == ms[field]
            assert ts["action_count"] is None and ts["action_count_by_theme"] is None
            assert "assets" not in ts
    # Two builds give identical bytes.
    _publish(tmp_path, record, fetch_record, structure, assemble_dir)
    assert (public_root / DOC / "toc.json").read_bytes() == toc_bytes


def test_toc_action_counts_come_from_actions_json(record, fetch_record,
                                                 structure_record, assemble_dir, tmp_path):
    actions = {"doc_slug": DOC, "contract_version": "3.3.0", "actions": [
        {"chapter_slug": "1-first-chapter", "section_slug": "1-1-introduction", "sector": "EL"},
        {"chapter_slug": "1-first-chapter", "section_slug": "1-1-introduction", "sector": "EL"},
        {"chapter_slug": "1-first-chapter", "section_slug": "1-1-introduction", "sector": "AG"},
        {"chapter_slug": None, "section_slug": None, "sector": "EL"},
    ]}
    _i, _meta, public_root = _run_c(tmp_path, record, fetch_record, structure_record,
                                    assemble_dir, actions=actions)
    toc = json.loads((public_root / DOC / "toc.json").read_text())
    chapter = toc["chapters"][0]
    section = chapter["sections"][0]
    assert section["action_count"] == 3
    assert section["action_count_by_theme"] == {"AG": 1, "EL": 2}
    assert chapter["action_count"] == 3
    assert chapter["action_count_by_theme"] == {"AG": 1, "EL": 2}
    other = toc["chapters"][1]["sections"][0]
    assert other["action_count"] == 0 and other["action_count_by_theme"] == {}


def test_loose_section_markdown_is_per_section_and_stale_files_are_removed(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    meta = json.loads((public_root / DOC / "meta.json").read_text())
    for chapter in meta["chapters"]:
        for section in chapter["sections"]:
            assert section["md_file"] == f"sections/{chapter['slug']}/{section['slug']}.md"
            path = public_root / DOC / section["md_file"]
            assert path.is_file()
            text = path.read_text()
            assert section["title"] in text
    first_md = (public_root / DOC / "sections/1-first-chapter/1-1-introduction.md").read_text()
    second_md = (public_root / DOC / "sections/2-second-chapter/2-1-tables.md").read_text()
    assert "Walking is available." in first_md and "wide" not in first_md
    assert "wide" in second_md and "Walking is available." not in second_md
    members = _read_bundle(public_root)
    assert not [n for n in members if n.startswith("sections/") and n.endswith(".md")]

    renamed, new_dir = _renamed_record(record, assemble_dir, tmp_path)
    run_process(tmp_path, [renamed], {DOC: fetch_record}, {DOC: structure_record},
                new_dir, public_root=public_root, allow_slug_changes=True)
    old_md = public_root / DOC / "sections/1-first-chapter/1-1-introduction.md"
    new_md = public_root / DOC / "sections/1-first-chapter/1-1-renamed.md"
    assert not old_md.exists() and new_md.is_file()


def test_full_md_keeps_sup_and_sub_as_inline_html():
    md = html_to_markdown("<p>Emissions of 12 MtCO2eq.<sup>25</sup> and H<sub>2</sub>O "
                          "are <strong>cut</strong> by <em>half</em>.</p>")
    assert "MtCO2eq.<sup>25</sup>" in md and "H<sub>2</sub>O" in md
    assert "**cut**" in md and "*half*" in md
    assert "<strong>" not in md and "<em>" not in md


def test_full_md_empty_sup_is_dropped_and_table_cell_keeps_sup():
    md = html_to_markdown("<p>a<sup></sup>b</p><table><tr><th>H</th></tr>"
                          "<tr><td>x<sup>1</sup></td></tr></table>")
    assert "<sup></sup>" not in md and "ab" in md
    assert "| x<sup>1</sup> |" in md


def test_full_md_keeps_bracketed_status_text():
    md = html_to_markdown("<table><tr><th>S</th></tr><tr><td>[Delivered]</td></tr></table>")
    assert "| [Delivered] |" in md


# --- actions.json (contract 3.5.0) -----------------------------------------------

ACTIONS_BYTES = (json.dumps({"doc_slug": DOC, "contract_version": CONTRACT_VERSION,
                             "actions": [{"action_id": f"{DOC}#1", "chapter_slug": "1-first-chapter",
                                          "section_slug": "1-1-introduction", "sector": "transport",
                                          "in_annex": True}]},
                            indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _publish_with_actions(tmp_path, record, fetch_record, structure_record, assemble_dir,
                          actions_bytes=ACTIONS_BYTES, **kw):
    step_dir = tmp_path / "publish_bundles"
    step_dir.mkdir(parents=True, exist_ok=True)
    public_root = tmp_path / "public" / "documents"
    writer = IncrementalWriter(step_dir / "output.json", "publish_bundles",
                               key_field="doc_slug", force=kw.pop("force", True))
    actions_by_doc = {DOC: json.loads(actions_bytes)} if actions_bytes else {}
    bytes_by_doc = {DOC: actions_bytes} if actions_bytes else {}
    process([record], {DOC: fetch_record}, {DOC: structure_record}, assemble_dir, step_dir,
            public_root, writer, actions_by_doc=actions_by_doc,
            actions_bytes_by_doc=bytes_by_doc,
            bundle_assets_root=_bundle_assets_root(tmp_path), **kw)
    writer.finalize()
    return step_dir, public_root


def test_actions_json_is_in_the_tar_and_loose_with_identical_bytes(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish_with_actions(
        tmp_path, record, fetch_record, structure_record, assemble_dir)
    members = _read_bundle(public_root)
    assert members["actions.json"] == ACTIONS_BYTES
    assert (public_root / DOC / "actions.json").read_bytes() == ACTIONS_BYTES


def test_a_document_without_actions_has_no_actions_json_anywhere(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish_with_actions(
        tmp_path, record, fetch_record, structure_record, assemble_dir, actions_bytes=None)
    assert "actions.json" not in _read_bundle(public_root)
    assert not (public_root / DOC / "actions.json").exists()
    toc = json.loads((public_root / DOC / "toc.json").read_text())
    assert toc["chapters"][0]["action_count"] is None
    assert toc["chapters"][0]["sections"][0]["action_count_by_theme"] is None


def test_a_stale_loose_actions_json_is_removed_when_the_document_loses_its_actions(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _publish_with_actions(tmp_path, record, fetch_record, structure_record, assemble_dir)
    _s, public_root = _publish_with_actions(
        tmp_path, record, fetch_record, structure_record, assemble_dir, actions_bytes=None)
    assert not (public_root / DOC / "actions.json").exists()


def test_toc_counts_follow_actions_json(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish_with_actions(
        tmp_path, record, fetch_record, structure_record, assemble_dir)
    toc = json.loads((public_root / DOC / "toc.json").read_text())
    first, second = toc["chapters"]
    assert first["action_count"] == 1
    assert first["sections"][0]["action_count"] == 1
    assert first["sections"][0]["action_count_by_theme"] == {"transport": 1}
    assert second["action_count"] == 0


def test_two_builds_of_the_same_inputs_give_identical_tar_bytes(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, first = _publish_with_actions(
        tmp_path / "one", record, fetch_record, structure_record, assemble_dir)
    _s, second = _publish_with_actions(
        tmp_path / "two", record, fetch_record, structure_record, assemble_dir)
    assert ((first / DOC / "bundle.tar.gz").read_bytes()
            == (second / DOC / "bundle.tar.gz").read_bytes())


def test_a_resumed_run_repacks_a_document_whose_actions_json_changed(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _publish_with_actions(tmp_path, record, fetch_record, structure_record, assemble_dir)
    changed = ACTIONS_BYTES.replace(b"transport", b"rail")
    _s, public_root = _publish_with_actions(
        tmp_path, record, fetch_record, structure_record, assemble_dir,
        actions_bytes=changed, force=False)
    assert (public_root / DOC / "actions.json").read_bytes() == changed
    assert _read_bundle(public_root)["actions.json"] == changed


def test_index_json_does_not_leak_the_resume_hash(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish_with_actions(
        tmp_path, record, fetch_record, structure_record, assemble_dir)
    entry = json.loads((public_root / "index.json").read_text())["documents"][0]
    assert "actions_sha256" not in entry


# --- targets.json, glossary.json and term-aliases.json (contract 3.6.0) -------

TARGETS_BYTES = (json.dumps({
    "doc_slug": DOC, "contract_version": CONTRACT_VERSION,
    "targets": [{"metric": "Heat pumps", "metric_key": "heat-pumps",
                 "sector": "electricity", "year": 2030, "value": 280000,
                 "unit": "dwellings", "baseline_year": 2025,
                 "baseline_value": 170000, "source_cell": "Heat pumps · Value",
                 "source_table": "Table 3.1", "source_page": 40,
                 "confidence": "high"}]},
    indent=2, ensure_ascii=False) + "\n").encode("utf-8")
GLOSSARY_BYTES = (json.dumps({
    "doc_slug": DOC, "contract_version": CONTRACT_VERSION,
    "terms": [{"term": "AA", "definition": "Appropriate Assessment",
               "source_page": 10}]},
    indent=2, ensure_ascii=False) + "\n").encode("utf-8")
TERM_ALIASES_BYTES = (json.dumps({
    "series": "climate-action-plan", "contract_version": CONTRACT_VERSION,
    "reviewed_on": "2026-12-17",
    "aliases": [{"key": "private-wires", "kind": "term", "metric_key": None,
                 "terms": [{"doc_slug": DOC, "term": "Private wires", "note": ""}]}]},
    indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _publish_with_optional(tmp_path, record, fetch_record, structure_record, assemble_dir,
                           *, targets_bytes=TARGETS_BYTES, glossary_bytes=GLOSSARY_BYTES,
                           term_aliases_bytes=TERM_ALIASES_BYTES, force=True):
    step_dir = tmp_path / "publish_bundles"
    step_dir.mkdir(parents=True, exist_ok=True)
    public_root = tmp_path / "public" / "documents"
    writer = IncrementalWriter(step_dir / "output.json", "publish_bundles",
                               key_field="doc_slug", force=force)
    process([record], {DOC: fetch_record}, {DOC: structure_record}, assemble_dir,
            step_dir, public_root, writer,
            targets_bytes_by_doc={DOC: targets_bytes} if targets_bytes else {},
            glossary_bytes_by_doc={DOC: glossary_bytes} if glossary_bytes else {},
            term_aliases_bytes_by_doc=({DOC: term_aliases_bytes}
                                       if term_aliases_bytes else {}),
            bundle_assets_root=_bundle_assets_root(tmp_path))
    writer.finalize()
    return step_dir, public_root


def test_optional_files_are_in_the_tar_and_loose_with_identical_bytes(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish_with_optional(
        tmp_path, record, fetch_record, structure_record, assemble_dir)
    members = _read_bundle(public_root)
    for name, wanted in (("targets.json", TARGETS_BYTES),
                         ("glossary.json", GLOSSARY_BYTES),
                         ("term-aliases.json", TERM_ALIASES_BYTES)):
        assert members[name] == wanted
        assert (public_root / DOC / name).read_bytes() == wanted


def test_a_document_without_optional_files_has_none_anywhere(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish_with_optional(
        tmp_path, record, fetch_record, structure_record, assemble_dir,
        targets_bytes=None, glossary_bytes=None, term_aliases_bytes=None)
    members = _read_bundle(public_root)
    for name in ("targets.json", "glossary.json", "term-aliases.json"):
        assert name not in members
        assert not (public_root / DOC / name).exists()


def test_stale_loose_optional_files_are_removed(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _publish_with_optional(tmp_path, record, fetch_record, structure_record, assemble_dir)
    _s, public_root = _publish_with_optional(
        tmp_path, record, fetch_record, structure_record, assemble_dir,
        targets_bytes=None, glossary_bytes=None, term_aliases_bytes=None)
    for name in ("targets.json", "glossary.json", "term-aliases.json"):
        assert not (public_root / DOC / name).exists()


def test_resumed_run_repacks_when_an_optional_file_changes(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _publish_with_optional(tmp_path, record, fetch_record, structure_record, assemble_dir)
    changed = TARGETS_BYTES.replace(b"280000", b"300000")
    _s, public_root = _publish_with_optional(
        tmp_path, record, fetch_record, structure_record, assemble_dir,
        targets_bytes=changed, force=False)
    assert (public_root / DOC / "targets.json").read_bytes() == changed
    assert _read_bundle(public_root)["targets.json"] == changed


def test_index_json_does_not_leak_optional_resume_hashes(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish_with_optional(
        tmp_path, record, fetch_record, structure_record, assemble_dir)
    entry = json.loads((public_root / "index.json").read_text())["documents"][0]
    for key in ("targets_sha256", "glossary_sha256", "term_aliases_sha256"):
        assert key not in entry


def test_optional_files_do_not_change_toc_counts_or_builds_are_reproducible(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, first = _publish_with_optional(
        tmp_path / "one", record, fetch_record, structure_record, assemble_dir)
    _s, second = _publish_with_optional(
        tmp_path / "two", record, fetch_record, structure_record, assemble_dir)
    assert ((first / DOC / "bundle.tar.gz").read_bytes()
            == (second / DOC / "bundle.tar.gz").read_bytes())
    toc = json.loads((first / DOC / "toc.json").read_text())
    assert toc["chapters"][0]["action_count"] is None


# --- coverage.json and index coverage_flags (contract 3.8.0) -----------------

COVERAGE_BYTES = (json.dumps({
    "doc_slug": DOC, "contract_version": CONTRACT_VERSION,
    "pages": {"expected": 4, "extracted": 3},
    "sections": {"printed_toc": 2, "extracted": 2},
    "actions": {"expected": None, "extracted": 0, "missing_ids": []},
    "parts": [], "image_placeholders": 0,
}, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _publish_with_coverage(tmp_path, record, fetch_record, structure_record, assemble_dir,
                           *, coverage_bytes=COVERAGE_BYTES,
                           coverage_by_doc=None, force=True):
    step_dir = tmp_path / "publish_bundles"
    step_dir.mkdir(parents=True, exist_ok=True)
    public_root = tmp_path / "public" / "documents"
    writer = IncrementalWriter(step_dir / "output.json", "publish_bundles",
                               key_field="doc_slug", force=force)
    if coverage_by_doc is None:
        coverage_by_doc = {DOC: ["pages_gap"]} if coverage_bytes is not None else {}
    process([record], {DOC: fetch_record}, {DOC: structure_record}, assemble_dir,
            step_dir, public_root, writer,
            coverage_bytes_by_doc=({DOC: coverage_bytes} if coverage_bytes else {}),
            coverage_by_doc=coverage_by_doc,
            bundle_assets_root=_bundle_assets_root(tmp_path))
    writer.finalize()
    return step_dir, public_root


def test_coverage_json_is_packed_and_loose_with_identical_bytes(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish_with_coverage(
        tmp_path, record, fetch_record, structure_record, assemble_dir)
    members = _read_bundle(public_root)
    assert members["coverage.json"] == COVERAGE_BYTES
    assert (public_root / DOC / "coverage.json").read_bytes() == COVERAGE_BYTES
    assert "coverage_sha256" not in json.loads(
        (public_root / "index.json").read_text())["documents"][0]


def test_coverage_packing_gives_identical_tar_bytes(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, first = _publish_with_coverage(
        tmp_path / "one", record, fetch_record, structure_record, assemble_dir)
    _s, second = _publish_with_coverage(
        tmp_path / "two", record, fetch_record, structure_record, assemble_dir)
    assert ((first / DOC / "bundle.tar.gz").read_bytes()
            == (second / DOC / "bundle.tar.gz").read_bytes())


def test_coverage_still_packs_when_actions_and_printed_contents_are_missing(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    structure_without_toc = {DOC: {**structure_record, "printed_contents": []}}
    _s, public_root = _publish_with_coverage(
        tmp_path, record, fetch_record, structure_without_toc, assemble_dir,
        coverage_bytes=COVERAGE_BYTES, coverage_by_doc={DOC: []})
    members = _read_bundle(public_root)
    assert members["coverage.json"] == COVERAGE_BYTES
    assert "actions.json" not in members
    parsed = json.loads(members["coverage.json"])
    assert parsed["actions"]["expected"] is None
    assert parsed["actions"]["missing_ids"] == []
    assert parsed["sections"]["printed_toc"] == 2  # fixture bytes stay valid


def test_index_entries_carry_coverage_flags_and_failed_entries_get_empty(
        record, not_publishable_record, fetch_record, structure_record,
        assemble_dir, tmp_path):
    broken_fetch = dict(fetch_record, doc_slug="broken-doc")
    _write_bundle_dir(assemble_dir, "broken-doc", not_publishable_record)
    not_publishable_record["bundle_dir"] = "bundles/broken-doc"
    step_dir = tmp_path / "publish_bundles"
    step_dir.mkdir(parents=True)
    public_root = tmp_path / "public" / "documents"
    writer = IncrementalWriter(step_dir / "output.json", "publish_bundles",
                               key_field="doc_slug", force=True)
    process([record, not_publishable_record],
            {DOC: fetch_record, "broken-doc": broken_fetch},
            {DOC: structure_record}, assemble_dir, step_dir, public_root, writer,
            coverage_bytes_by_doc={DOC: COVERAGE_BYTES},
            coverage_by_doc={DOC: ["pages_gap", "actions_missing"]},
            bundle_assets_root=_bundle_assets_root(tmp_path))
    writer.finalize()
    index = json.loads((public_root / "index.json").read_text())
    assert index["documents"][0]["coverage_flags"] == ["actions_missing", "pages_gap"]
    assert index["failed"][0]["coverage_flags"] == []


def test_index_coverage_flags_update_on_a_cached_entry_without_rebuilding(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish_with_coverage(
        tmp_path, record, fetch_record, structure_record, assemble_dir,
        coverage_by_doc={DOC: []})
    before = (public_root / DOC / "bundle.tar.gz").read_bytes()
    _s, public_root = _publish_with_coverage(
        tmp_path, record, fetch_record, structure_record, assemble_dir,
        coverage_by_doc={DOC: ["image_placeholders", "pages_gap"]}, force=False)
    entry = json.loads((public_root / "index.json").read_text())["documents"][0]
    assert entry["coverage_flags"] == ["image_placeholders", "pages_gap"]
    assert (public_root / DOC / "bundle.tar.gz").read_bytes() == before


# --- index.json series fields (change climate-action-plan-crosswalk-and-legacy-register) ---

def test_index_entry_copies_role_reports_on_and_status_annex_url():
    meta = {"doc_slug": "report-x", "title": "Report X", "publisher": "P",
            "public_body_id": 1, "source_url": "https://example.org/x.pdf",
            "published_date": "2026-07-29", "page_count": 1,
            "detection_method": "flat", "source_sha256": "a" * 64,
            "built_at": "2026-07-29T00:00:00Z", "chapters": []}
    fetch = {"policy_id": "climate-action-plan", "policy_role": "progress-report"}
    doc = {"role": "report", "reports_on": "climate-action-plan-2025-annex-of-actions",
           "status_annex": {"url": "https://example.org/annex.xlsx", "format": "xlsx",
                            "sha256": "b" * 64}}
    entry = index_entry(fetch, meta, "report-x/bundle.tar.gz", "c" * 64, 10,
                        document_entry=doc)
    assert entry["role"] == "report"
    assert entry["reports_on"] == ["climate-action-plan-2025-annex-of-actions"]
    assert entry["status_annex_url"] == "https://example.org/annex.xlsx"


def test_index_entry_publishes_nulls_when_document_has_no_series_fields():
    meta = {"doc_slug": "doc-x", "title": "Doc X", "publisher": "P",
            "public_body_id": 1, "source_url": "https://example.org/x.pdf",
            "published_date": "2026-07-29", "page_count": 1,
            "detection_method": "flat", "source_sha256": "a" * 64,
            "built_at": "2026-07-29T00:00:00Z", "chapters": []}
    entry = index_entry({"policy_id": "p", "policy_role": "primary"}, meta,
                        "doc-x/bundle.tar.gz", "c" * 64, 10)
    assert entry["role"] is None
    assert entry["reports_on"] is None
    assert entry["status_annex_url"] is None


def test_index_entry_publishes_reports_on_list_in_curated_order():
    meta = {"doc_slug": "report-x", "title": "Report X", "publisher": "P",
            "public_body_id": 1, "source_url": "https://example.org/x.pdf",
            "published_date": "2026-07-29", "page_count": 1,
            "detection_method": "flat", "source_sha256": "a" * 64,
            "built_at": "2026-07-29T00:00:00Z", "chapters": []}
    doc = {"role": "report", "reports_on": ["plan-c", "plan-b"], "status_annex": None}
    entry = index_entry({"policy_id": "p", "policy_role": "progress-report"}, meta,
                        "report-x/bundle.tar.gz", "c" * 64, 10, document_entry=doc)
    assert entry["reports_on"] == ["plan-c", "plan-b"]
    assert entry["status_annex_url"] is None


def test_process_uses_curated_document_entry_for_index_fields(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    step_dir = tmp_path / "publish_bundles"
    step_dir.mkdir(parents=True, exist_ok=True)
    public_root = tmp_path / "public" / "documents"
    writer = IncrementalWriter(step_dir / "output.json", "publish_bundles",
                               key_field="doc_slug", force=True)
    process([record], {DOC: fetch_record}, {DOC: structure_record}, assemble_dir,
            step_dir, public_root, writer,
            documents_by_doc={DOC: {"role": "report", "reports_on": ["plan-a"],
                                    "status_annex": {"url": "https://example.org/a.xlsx"}}},
            bundle_assets_root=_bundle_assets_root(tmp_path))
    writer.finalize()
    index = json.loads((public_root / "index.json").read_text())
    entry = index["documents"][0]
    assert entry["role"] == "report"
    assert entry["reports_on"] == ["plan-a"]
    assert entry["status_annex_url"] == "https://example.org/a.xlsx"


# --- crosswalk.json, changelog.json and action-register.json (contract 3.8.0) --

CROSSWALK_BYTES = (json.dumps({
    "from_doc": "plan-a", "to_doc": DOC, "contract_version": CONTRACT_VERSION,
    "reviewed_on": "2026-12-18", "mappings": []},
    indent=2, ensure_ascii=False) + "\n").encode("utf-8")
CHANGELOG_BYTES = (json.dumps({
    "from_doc": "plan-a", "to_doc": DOC, "contract_version": CONTRACT_VERSION,
    "entries": []}, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
ACTION_REGISTER_BYTES = (json.dumps({
    "series": "climate-action-plan", "newest_doc": DOC,
    "contract_version": CONTRACT_VERSION, "dataset_version": "3.4.0",
    "counts": {"complete": 0, "succeeded": 0, "reviewed-no-successor": 0,
               "open": 0, "unreported": 0},
    "unmatched_ids": [], "actions": []},
    indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _publish_with_series(tmp_path, record, fetch_record, structure_record, assemble_dir,
                         *, crosswalk_bytes=CROSSWALK_BYTES,
                         changelog_bytes=CHANGELOG_BYTES,
                         action_register_bytes=ACTION_REGISTER_BYTES, force=True):
    step_dir = tmp_path / "publish_bundles"
    step_dir.mkdir(parents=True, exist_ok=True)
    public_root = tmp_path / "public" / "documents"
    writer = IncrementalWriter(step_dir / "output.json", "publish_bundles",
                               key_field="doc_slug", force=force)
    process([record], {DOC: fetch_record}, {DOC: structure_record}, assemble_dir,
            step_dir, public_root, writer,
            crosswalk_bytes_by_doc=({DOC: crosswalk_bytes} if crosswalk_bytes else {}),
            changelog_bytes_by_doc=({DOC: changelog_bytes} if changelog_bytes else {}),
            action_register_bytes_by_doc=(
                {DOC: action_register_bytes} if action_register_bytes else {}),
            bundle_assets_root=_bundle_assets_root(tmp_path))
    writer.finalize()
    return step_dir, public_root


def test_series_files_are_in_the_tar_and_loose_with_identical_bytes(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish_with_series(
        tmp_path, record, fetch_record, structure_record, assemble_dir)
    members = _read_bundle(public_root)
    for name, wanted in (("crosswalk.json", CROSSWALK_BYTES),
                         ("changelog.json", CHANGELOG_BYTES),
                         ("action-register.json", ACTION_REGISTER_BYTES)):
        assert members[name] == wanted
        assert (public_root / DOC / name).read_bytes() == wanted


def test_a_document_without_series_files_has_none_anywhere(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish_with_series(
        tmp_path, record, fetch_record, structure_record, assemble_dir,
        crosswalk_bytes=None, changelog_bytes=None, action_register_bytes=None)
    members = _read_bundle(public_root)
    for name in ("crosswalk.json", "changelog.json", "action-register.json"):
        assert name not in members
        assert not (public_root / DOC / name).exists()


def test_stale_loose_series_files_are_removed(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _publish_with_series(tmp_path, record, fetch_record, structure_record, assemble_dir)
    _s, public_root = _publish_with_series(
        tmp_path, record, fetch_record, structure_record, assemble_dir,
        crosswalk_bytes=None, changelog_bytes=None, action_register_bytes=None)
    for name in ("crosswalk.json", "changelog.json", "action-register.json"):
        assert not (public_root / DOC / name).exists()


def test_resumed_run_repacks_when_a_series_file_changes(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _publish_with_series(tmp_path, record, fetch_record, structure_record, assemble_dir)
    changed = CHANGELOG_BYTES.replace(b"entries", b"entries")
    changed = (json.dumps({"from_doc": "plan-a", "to_doc": DOC,
                           "contract_version": CONTRACT_VERSION,
                           "entries": [{"item_type": "chapter"}]},
                          indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    _s, public_root = _publish_with_series(
        tmp_path, record, fetch_record, structure_record, assemble_dir,
        changelog_bytes=changed, force=False)
    assert (public_root / DOC / "changelog.json").read_bytes() == changed
    assert _read_bundle(public_root)["changelog.json"] == changed


def test_index_json_does_not_leak_series_resume_hashes(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish_with_series(
        tmp_path, record, fetch_record, structure_record, assemble_dir)
    entry = json.loads((public_root / "index.json").read_text())["documents"][0]
    for key in ("crosswalk_sha256", "changelog_sha256", "action_register_sha256"):
        assert key not in entry


def test_series_files_give_identical_tar_bytes(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, first = _publish_with_series(
        tmp_path / "one", record, fetch_record, structure_record, assemble_dir)
    _s, second = _publish_with_series(
        tmp_path / "two", record, fetch_record, structure_record, assemble_dir)
    assert ((first / DOC / "bundle.tar.gz").read_bytes()
            == (second / DOC / "bundle.tar.gz").read_bytes())


# --- bundle_assets maintenance ------------------------------------------------

def test_publish_writes_archive_only_files_matching_the_bundle(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record,
                               assemble_dir)
    assets_root = _bundle_assets_root(tmp_path) / DOC
    members = _read_bundle(public_root)
    files = sorted(p.relative_to(assets_root).as_posix()
                   for p in assets_root.rglob("*") if p.is_file())
    assert files == [
        "assets/p003-f01.webp",
        "assets/p004-g01.webp",
        "sections/1-first-chapter/1-1-introduction.html",
        "sections/2-second-chapter/2-1-tables.html",
        "style.css",
    ]
    for rel in files:
        assert (assets_root / rel).read_bytes() == members[rel]


def test_rebuild_from_published_bundle_assets_matches_the_archive(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    from lib.document_bundles import build

    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record,
                               assemble_dir)
    bundle = public_root / DOC / "bundle.tar.gz"
    original = bundle.read_bytes()
    bundle.unlink()
    assert build(tmp_path) == 1
    assert bundle.read_bytes() == original


def test_republish_with_the_same_images_does_not_rewrite_them(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    assets_root = _bundle_assets_root(tmp_path) / DOC
    image = assets_root / "assets/p003-f01.webp"
    os.utime(image, (1_700_000_000, 1_700_000_000))
    before = image.stat()
    section = (assemble_dir / "bundles" / DOC
               / "sections/1-first-chapter/1-1-introduction.html")
    section.write_text(S11.replace("Walking is available.", "Walking is now improved."),
                       encoding="utf-8")
    _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    after = image.stat()
    assert (after.st_ino, after.st_mtime_ns) == (before.st_ino, before.st_mtime_ns)
    html = assets_root / "sections/1-first-chapter/1-1-introduction.html"
    assert "improved" in html.read_text(encoding="utf-8")


def test_dropped_images_are_removed_and_an_empty_assets_folder_is_removed(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    from lib.document_bundles import build

    _step, public_root = _publish(
        tmp_path, record, fetch_record, structure_record, assemble_dir)
    assets_root = _bundle_assets_root(tmp_path) / DOC
    assert (assets_root / "assets/p004-g01.webp").is_file()

    updated = json.loads(json.dumps(record))
    updated["sections"][1]["assets"] = []
    _publish(tmp_path, updated, fetch_record, structure_record, assemble_dir)
    assert not (assets_root / "assets/p004-g01.webp").exists()
    assert (assets_root / "assets/p003-f01.webp").is_file()

    (public_root / DOC / "bundle.tar.gz").unlink()
    assert build(tmp_path) == 1
    members = _read_bundle(public_root)
    assert "assets/p004-g01.webp" not in members
    assert "assets/p003-f01.webp" in members

    updated = json.loads(json.dumps(updated))
    updated["sections"][0]["assets"] = []
    _publish(tmp_path, updated, fetch_record, structure_record, assemble_dir)
    assert not (assets_root / "assets").exists()


def test_removed_document_removes_its_bundle_and_assets_folders(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record,
                               assemble_dir)
    assets_root = _bundle_assets_root(tmp_path) / DOC
    assert assets_root.is_dir()
    run_process(tmp_path, [], {}, {}, assemble_dir)
    assert not (public_root / DOC).exists()
    assert not assets_root.exists()


def test_held_document_removes_its_bundle_and_assets_folders(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record,
                               assemble_dir)
    assets_root = _bundle_assets_root(tmp_path) / DOC
    assert assets_root.is_dir()
    _publish(tmp_path, record, {**fetch_record, "hold": "Withheld on purpose."},
             structure_record, assemble_dir)
    assert not (public_root / DOC).exists()
    assert not assets_root.exists()


def test_not_publishable_document_removes_its_bundle_and_assets_folders(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record,
                               assemble_dir)
    assets_root = _bundle_assets_root(tmp_path) / DOC
    assert assets_root.is_dir()
    broken = json.loads(json.dumps(record))
    broken["publishable"] = False
    broken["blocking_errors"] = [{"error_type": "CoverageGap", "page": 3}]
    _publish(tmp_path, broken, fetch_record, structure_record, assemble_dir)
    assert not (public_root / DOC).exists()
    assert not assets_root.exists()


def test_orphan_bundle_assets_folder_without_a_public_document_is_removed(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    assets_root = _bundle_assets_root(tmp_path)
    orphan = assets_root / "ghost-doc"
    orphan.mkdir(parents=True)
    (orphan / "style.css").write_text("old", encoding="utf-8")
    _publish(tmp_path, record, fetch_record, structure_record, assemble_dir)
    assert (_bundle_assets_root(tmp_path) / DOC).is_dir()
    assert not orphan.exists()


def test_asset_write_failure_fails_document_and_removes_its_folders(
        record, fetch_record, structure_record, assemble_dir, tmp_path, monkeypatch):
    _s, public_root = _publish(tmp_path, record, fetch_record, structure_record,
                               assemble_dir)
    assets_root = _bundle_assets_root(tmp_path) / DOC

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(publish_module, "_write_bundle_assets", boom)
    step_dir, public_root = _publish(tmp_path, record, fetch_record, structure_record,
                                     assemble_dir)
    index = json.loads((public_root / "index.json").read_text())
    assert index["documents"] == []
    errors = json.loads((step_dir / "errors.json").read_text())
    assert errors[0]["error_type"] == "PublishBundlesFailed"
    assert "disk full" in errors[0]["error_message"]
    assert not (public_root / DOC).exists()
    assert not assets_root.exists()


@pytest.mark.parametrize("flag, missing", [
    ("--public-root", "--bundle-assets-root"),
    ("--bundle-assets-root", "--public-root"),
])
def test_main_requires_public_root_and_bundle_assets_root_as_a_pair(
        tmp_path, monkeypatch, capsys, flag, missing):
    monkeypatch.setattr(sys, "argv", [
        "process.py", "--input", str(tmp_path / "input.json"),
        flag, str(tmp_path / "dir")])
    with pytest.raises(SystemExit) as exc:
        publish_module.main()
    assert exc.value.code == 2
    assert missing in capsys.readouterr().err


# --- classification and policy_areas in index.json (contract 3.9.0) -----------

def _area(notation, label, *codes):
    return {"notation": notation, "label": label, "uri": f"https://example.org/area#{notation}",
            "status": "active", "replaced_by": [],
            "cofog": [{"notation": c, "label": f"Title {c}", "uri": f"https://example.org/cofog#{c}"}
                      for c in codes]}


AREAS = {a["notation"]: a for a in (
    _area("walking-and-cycling", "Walking and cycling", "04.5.1"),
    _area("climate-action", "Climate action", "05.6"),
    _area("unused", "Unused", "04.5"))}


def _curated(area, doc_type="guide", period=None, parts=None):
    return {"policy_area": area, "doc_type": doc_type, "period": period, "reported_parts": parts}


def _index_of(*slugs):
    return {"version": "3.8.0", "generated_at": "x", "failed": [{"doc_slug": "held"}],
            "documents": [{"doc_slug": s, "title": s, "bundle_sha256": "abc"} for s in slugs]}


def test_classify_index_adds_the_four_fields_and_the_areas_in_use():
    parts = {"unit": "quarter", "covered": [2, 3], "total": 4}
    year = {"start_year": 2025, "end_year": 2025}
    index = classify_index(_index_of("a", "b", "c"), {
        "a": _curated("walking-and-cycling"),
        "b": _curated("climate-action", "progress-report", year, parts),
        "c": _curated("walking-and-cycling", "strategy", {"start_year": None, "end_year": 2050}),
    }, AREAS)
    a, b, c = index["documents"]
    assert (a["policy_area"], a["doc_type"], a["period"], a["reported_parts"]) == (
        "walking-and-cycling", "guide", None, None)
    assert (b["period"], b["reported_parts"]) == (year, parts)
    assert c["period"] == {"start_year": None, "end_year": 2050}
    assert a["bundle_sha256"] == "abc" and a["title"] == "a"
    assert index["failed"] == [{"doc_slug": "held"}]
    assert [x["notation"] for x in index["policy_areas"]] == ["climate-action", "walking-and-cycling"]
    assert index["policy_areas"][0] == {
        "notation": "climate-action", "label": "Climate action",
        "uri": "https://example.org/area#climate-action",
        "cofog": AREAS["climate-action"]["cofog"]}


def test_classify_index_names_a_published_document_it_cannot_classify():
    with pytest.raises(ValueError, match="gone"):
        classify_index(_index_of("gone"), {}, AREAS)


def test_reindex_changes_only_classification_and_version(tmp_path):
    before = _index_of("a")
    before["documents"][0]["companions"] = [{"last_checked_at": "2026-12-17", "kind": "other"}]
    (tmp_path / "index.json").write_text(json.dumps(before), encoding="utf-8")
    reindex(tmp_path, {"a": _curated("climate-action")}, AREAS)
    after = json.loads((tmp_path / "index.json").read_text())
    assert after["version"] == CONTRACT_VERSION
    entry = after["documents"][0]
    assert {k: entry[k] for k in before["documents"][0]} == before["documents"][0]
    assert entry["policy_area"] == "climate-action"
    assert after["failed"] == before["failed"]


def test_published_index_classification_stays_out_of_meta(
        record, fetch_record, structure_record, assemble_dir, tmp_path):
    index, meta, _public = _run_c(tmp_path, record, fetch_record, structure_record,
                                  assemble_dir)
    assert not {"policy_area", "doc_type", "period", "reported_parts"} & set(meta)
