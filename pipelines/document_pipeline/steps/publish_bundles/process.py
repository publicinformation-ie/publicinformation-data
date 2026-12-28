#!/usr/bin/env python3
"""Step: publish_bundles — pack each publishable document's HTML sections and
assets into a reproducible `.tar.gz` bundle, plus the `index.json` library
manifest the web repo's seed fetches first.

Final data-side step. Consumes `assemble_html/output.json` and resolves two
further fan-ins by path: `detect_structure/` (`detection_method`, and each
chapter's `order`) and `fetch_pdfs/` (`title`, `url`, `public_body_id`,
`publisher`, `published_date`, `source_sha256`, `fetched_at`, `hold`
provenance that exists nowhere downstream of the fetch). The section HTML
and the WebP assets are read from `assemble_html/<record.bundle_dir>/`.

Output shape is fixed by `pipelines/document_pipeline/document-bundle-contract.md`
2.0.0 §3 (`index.json`) and §4 (bundle interior: `meta.json`, `llms.txt`,
`full.html`, `full.md`, `sections/**/*.html`, `assets/*.webp`).

`full.html` is built from the sections (h1 document, h2 chapter, h3 section
title, section headings shifted down two levels). `full.md` is *derived* from
`full.html` by the pinned `markdownify` converter, never authored separately.

**Reproducibility (contract §7).** The web repo's skip-if-unchanged cache
keys on `bundle_sha256`, so the same inputs must produce byte-identical
archives: the gzip wrapper is written with `mtime=0`, every tar field is
pinned, `meta.json` is written with sorted keys, and `built_at` is the PDF's
`fetched_at`, never the wall clock.

A document `assemble_html` marked `publishable: false` is skipped and listed
under `index.json`'s `failed` (`reason: "not_publishable"`, the blocking error
types in `message`). A document whose `documents.yml` entry sets `hold` is
listed under `failed` with `reason: "held"` and the hold string as `message`,
no bundle written — regardless of `publishable`. Hold takes precedence.

**Companions.** Each document's curated `companions` (documents.yml, read
directly) go into `meta.json` with a derived `expected_action_count` and no
watcher fields, so a check never changes `bundle_sha256`. `index.json` adds
`last_checked_at` and `check_outcome` from `check_companions/output.json` at
write time, on published and failed entries alike. A resumed run rebuilds a
document whose companions differ from its cached entry.

**Classification.** `index.json` entries also carry `policy_area`, `doc_type`,
`period` and `reported_parts` from documents.yml and policy_areas.yml, and the
index lists the areas in use. They are added at write time and never reach
`meta.json`, so reclassifying changes no `bundle_sha256`; `--index-only`
rewrites them in the published index without building anything.
"""
from __future__ import annotations

import argparse
import hashlib
from html import escape
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import NoReturn

from markdownify import MarkdownConverter

from documents import load_curated_roles, load_documents
from policy_areas import load_vocabulary
from lib.cli_utils import add_doc_arg
from lib.document_bundles import _assert_safe_arcname, archive_only_paths, build_bundle_bytes
from lib.file_utils import (IncrementalWriter, append_error, append_errors, read_json,
                            retained_errors, write_json, write_status)
from steps.assemble_html.cut import html_text, html_word_counts
from steps.detect_structure.process import is_artefact_title

STEP_NAME = "publish_bundles"
# Where each document's actions.json is built before packing (see _load_actions).
ACTIONS_STEP = "build_action_files"
# Where targets.json / glossary.json / term-aliases.json are built before packing.
TARGETS_STEP = "extract_targets_glossary"
# Where coverage.json is built before packing.
COVERAGE_STEP = "build_coverage"
# Where crosswalk.json / changelog.json / action-register.json are built.
SERIES_STEP = "build_series_files"
STEP_DIR = Path(__file__).parent

# SemVer over the bundle contract (pipelines/document_pipeline/document-bundle-contract.md
# §8), not over content. Bump MAJOR on a removed/retyped field, a changed slug
# rule or a changed bundle layout; MINOR on a new optional field or
# `detection_method` value. Coordinate with the web repo on any bump.
# 3.0.0 (document-html-cleanup): `style.css` joins the closed bundle layout,
# `full.html` is a complete standalone document, sections may carry <caption>,
# and meta coverage gains `accepted_image_loss`.
# 3.1.0 (document-html-cleanup-fixes): the bundle stylesheet is sections-only
# (element selectors for the section subset; no page-chrome rules), the
# standalone `full.html` page-frame rule is a separate embedded block, and
# the library index page has its own stylesheet.
# 3.2.0 (track-pending-companion-documents): meta.json and index.json gain
# `companions`; index.json companions also carry `last_checked_at` and
# `check_outcome`.
# 3.3.0 (document-toc-and-section-titles): toc.json joins the bundle and loose
# files; meta.json gains titles' source/confidence, table_word_count, number
# and md_file; loose per-section Markdown; word counts defined.
# 3.4.0 (repair-document-text-and-tables): text and table repairs in section
# HTML, `tr` may carry data-page, full.md keeps inline sup/sub.
# 3.5.0 (publish-climate-action-plan-chapter-actions): a document that prints
# actions gains `actions.json`, in the bundle and loose, and `toc.json` action
# counts are filled from it.
# 3.6.0 (publish-plan-targets-and-glossary): a Plan edition may gain
# `targets.json` and `glossary.json`, and the newest Plan edition gains
# `term-aliases.json`, all optional and packed inside the bundle and loose.
# 3.7.0 (publish-document-coverage-manifest): every document gains
# `coverage.json` (packed and loose) and `index.json` gains `coverage_flags`.
# 3.8.0 (climate-action-plan-crosswalk-and-legacy-register): the newer/newest
# Plan edition gains `crosswalk.json`, `changelog.json` and
# `action-register.json`; `index.json` documents gain `role`, `reports_on` and
# `status_annex_url`.
# 3.9.0 (classify-documents): `index.json` documents gain `policy_area`,
# `doc_type`, `period` and `reported_parts`, and the index gains `policy_areas`.
CONTRACT_VERSION = "3.9.0"

CLASSIFICATION_FIELDS = ("policy_area", "doc_type", "period", "reported_parts")

# The bundle stylesheet (contract §4): written byte-identically as the
# bundle's `style.css` and embedded in `full.html`. Sections-only since
# 3.1.0: every selector is a bare element name from the section subset
# (plus h1/h5/h6 for full.html's shifted hierarchy) — no `body`, `a`,
# `code`, combinators, classes or pseudo-classes, because fragments carry
# no classes and consumers scope these rules under their own container.
# Deterministic: a constant, never generated.
STYLESHEET = """\
h1 { font-size: 1.9rem; line-height: 1.25; margin: 1.2em 0 0.6em; }
h2 { font-size: 1.5rem; line-height: 1.3; margin: 1.6em 0 0.6em; }
h3 { font-size: 1.25rem; line-height: 1.35; margin: 1.4em 0 0.6em; }
h4 { font-size: 1.1rem; line-height: 1.4; margin: 1.2em 0 0.5em; }
h5, h6 { font-size: 1rem; line-height: 1.45; margin: 1.1em 0 0.5em; }
p { margin: 0 0 1em; }
ul, ol { margin: 0 0 1em; padding-left: 1.6em; }
li { margin: 0.25em 0; }
table { border-collapse: collapse; margin: 1.2em 0; width: 100%; }
caption { caption-side: top; text-align: left; font-weight: 600; padding: 0 0 0.4em; }
th, td { text-align: left; padding: 0.5rem 0.6rem; border-bottom: 1px solid #ddd; font-size: 0.95em; vertical-align: top; }
th { color: #555; font-weight: 600; }
figure { margin: 1.2em 0; }
img { max-width: 100%; height: auto; }
figcaption { margin-top: 0.4em; color: #333; font-size: 0.95em; }
details { margin: 1em 0; }
summary { cursor: pointer; font-weight: 600; margin-bottom: 0.4em; }
sub, sup { font-size: 0.75em; }
"""

# The standalone-page frame rule: embedded in `full.html` after STYLESHEET,
# never shipped as a bundle file (contract §4). Page chrome, not document
# styling — consumers of section fragments must not inherit it.
FULL_PAGE_CSS = """\
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
       max-width: 64rem; margin: 2rem auto; padding: 0 1rem; color: #1a1a1a; line-height: 1.6; }
"""

# The library index page (`public/documents/index.html`) is a site page, not
# a document fragment: it gets the document rules plus its own page chrome
# (frame rule, lead-paragraph rule, link styling).
INDEX_CSS = STYLESHEET + FULL_PAGE_CSS + """\
body > p { font-size: 1.05rem; color: #333; }
a { color: #0645ad; text-decoration: none; }
a:hover { text-decoration: underline; }
code { background: #f2f2f2; padding: 0.1em 0.35em; border-radius: 3px; }
"""

_FIGURE_ASSET_RE = re.compile(r"^p\d{3,4}-f\d{2}\.webp$")
_HEADING_RE = re.compile(r"<(/?)h([1-6])(?=[\s>])")
_CONVERTER_NAMES = {"marker": "Marker", "docling": "Docling"}


# --------------------------------------------------------------------------
# Pure builders: no disk I/O, so they're testable against hand-written
# fixtures the same way assemble_html's build is.
# --------------------------------------------------------------------------

def _page_span(pages) -> list:
    """Contract `source_pages` is `[first, last]`; assemble_html records the
    sorted list of every page a section draws on (one page, or gaps, possible)."""
    pages = [int(p) for p in pages]
    return [min(pages), max(pages)] if pages else [0, 0]


DOMINANCE_THRESHOLD = 0.90
_HEADING_ELEMENT_RE = re.compile(r"<h([1-6])[^>]*>(.*?)</h\1>", re.IGNORECASE | re.DOTALL)
_NUMBERED_HEADING_RE = re.compile(r"^\d+(?:\.\d+)*\s")


def _heading_texts(html: str) -> list:
    return [html_text(body) for _level, body in _HEADING_ELEMENT_RE.findall(html or "")]


def _first_derived_title(html: str) -> str | None:
    """The first non-artefact h2-h4 heading in the HTML, 120 characters or fewer."""
    for _level, body in _HEADING_ELEMENT_RE.findall(html or ""):
        text = html_text(body)
        if (text and len(text) <= 120 and not is_artefact_title(text)):
            return text
    return None


def _page_label(pages) -> str:
    pages = [int(p) for p in pages]
    if not pages:
        return "Page 0"
    first, last = min(pages), max(pages)
    return f"Page {first}" if first == last else f"Pages {first}–{last}"


def _numbered_heading_candidates(html: str) -> list:
    found = []
    for text in _heading_texts(html):
        if _NUMBERED_HEADING_RE.match(text) and text not in found:
            found.append(text)
    return found


def _resolve_titles(record: dict, nodes_by_slug: dict, section_bodies: dict | None,
                    section_titles: dict | None, problems: list | None):
    """Resolve every chapter and section title (design D5).

    Returns ({chapter_slug: (title, source, confidence)},
             {section_key: (title, source, confidence)}). Curated titles win;
    a non-artefact tree title is kept as its tree source; an artefact or
    absent title derives from the first real heading, then a page label. The
    synthetic `overview` section inherits its chapter; `front-matter` keeps
    its fixed pipeline label (`derived`, `high`)."""
    curated = section_titles or {}
    bodies = section_bodies or {}
    issues = problems if problems is not None else []
    used_slugs = set()
    groups: dict[str, list] = {}
    for section in record["sections"]:
        groups.setdefault(section["chapter"], []).append(section)
    for slug in groups:
        used_slugs.add(slug)
        for sec in groups[slug]:
            used_slugs.add(sec["slug"])

    chapter_titles: dict = {}
    section_titles_out: dict = {}

    for chapter_slug, secs in groups.items():
        secs = sorted(secs, key=lambda s: (s["source_pages"][0] if s["source_pages"] else 0,
                                           s.get("order", 0)))
        node = nodes_by_slug.get(chapter_slug)
        is_front_matter = (len(secs) == 1
                           and secs[0].get("key") == "front-matter/front-matter")
        tree_title = (node.get("title") if node and node.get("title")
                      else secs[0].get("chapter_title"))
        tree_source = node.get("title_source", "source") if node else "source"
        tree_artefact = (bool(node.get("artefact_title"))
                         if node and "artefact_title" in node
                         else is_artefact_title(tree_title, node.get("number") if node else None))

        if is_front_matter:
            chapter_res = (secs[0].get("chapter_title") or "Front Matter", "derived", "high")
        elif chapter_slug in curated:
            if tree_source == "override":
                issues.append({
                    "error_type": "ConflictingTitleOverride",
                    "error_message": (f"section_titles and override.json both set a title for "
                                      f"{chapter_slug!r}; section_titles wins"),
                    "context": {"slug": chapter_slug}})
            chapter_res = (curated[chapter_slug], "override", "high")
        elif tree_title and not tree_artefact:
            chapter_res = (tree_title, tree_source, "high")
        else:
            first_html = bodies.get(secs[0]["file"], "")
            derived = _first_derived_title(first_html)
            pages = [p for s in secs for p in s["source_pages"]]
            chapter_res = ((derived, "derived", "low") if derived
                           else (_page_label(pages), "derived", "low"))
        chapter_titles[chapter_slug] = chapter_res

        for sec in secs:
            key = sec["key"]
            sec_slug = sec["slug"]
            sec_node = nodes_by_slug.get(sec_slug)
            if is_front_matter:
                section_titles_out[key] = (sec.get("title") or "Front Matter", "derived", "high")
                continue
            if sec_slug == "overview":
                section_titles_out[key] = chapter_res
                continue
            sec_tree_title = (sec_node.get("title") if sec_node and sec_node.get("title")
                              else sec.get("title"))
            sec_tree_source = sec_node.get("title_source", "source") if sec_node else "source"
            sec_artefact = (bool(sec_node.get("artefact_title"))
                            if sec_node and "artefact_title" in sec_node
                            else is_artefact_title(sec_tree_title,
                                                   sec_node.get("number") if sec_node else None))
            if sec_slug in curated:
                if sec_tree_source == "override":
                    issues.append({
                        "error_type": "ConflictingTitleOverride",
                        "error_message": (f"section_titles and override.json both set a title for "
                                          f"{sec_slug!r}; section_titles wins"),
                        "context": {"slug": sec_slug}})
                section_titles_out[key] = (curated[sec_slug], "override", "high")
            elif sec_tree_title and not sec_artefact:
                section_titles_out[key] = (sec_tree_title, sec_tree_source, "high")
            else:
                derived = _first_derived_title(bodies.get(sec["file"], ""))
                section_titles_out[key] = ((derived, "derived", "low") if derived
                                           else (_page_label(sec["source_pages"]), "derived", "low"))

    for slug in curated:
        if slug not in used_slugs:
            issues.append({
                "error_type": "UnknownSectionTitleSlug",
                "error_message": (f"section_titles names slug {slug!r}, which the published tree "
                                  "does not contain; ignored"),
                "context": {"slug": slug}})
    return chapter_titles, section_titles_out


def _apply_dominance(chapters: list, section_bodies: dict | None, problems: list) -> None:
    """Lower `title_confidence` for dominant unstructured nodes and report
    them for re-split review (design D7). Never changes boundaries."""
    total = sum(chapter["word_count"] for chapter in chapters)
    if total <= 0:
        return
    for chapter in chapters:
        share = chapter["word_count"] / total
        strong_sections = [s for s in chapter["sections"]
                           if s["title_source"] in ("source", "override")]
        chapter_dominant = share >= DOMINANCE_THRESHOLD and len(strong_sections) < 2
        if chapter_dominant:
            chapter["title_confidence"] = "low"
            for section in chapter["sections"]:
                section["title_confidence"] = "low"
            html = "\n".join((section_bodies or {}).get(s["file"], "")
                             for s in chapter["sections"])
            problems.append({
                "error_type": "DominantUnstructuredNode",
                "error_message": (f"Chapter {chapter['slug']!r} holds {share:.0%} of the document's "
                                  "words with fewer than two structured sections; review for a "
                                  "re-split (informational, boundaries unchanged)."),
                "context": {"slug": chapter["slug"], "kind": "chapter",
                            "word_share": round(share, 3),
                            "candidates": _numbered_heading_candidates(html)}})
        for section in chapter["sections"]:
            sec_share = section["word_count"] / total
            if sec_share >= DOMINANCE_THRESHOLD:
                section["title_confidence"] = "low"
                if not chapter_dominant:
                    html = (section_bodies or {}).get(section["file"], "")
                    problems.append({
                        "error_type": "DominantUnstructuredNode",
                        "error_message": (f"Section {section['slug']!r} holds {sec_share:.0%} of "
                                          "the document's words; review for a re-split "
                                          "(informational, boundaries unchanged)."),
                        "context": {"slug": section["slug"], "kind": "section",
                                    "word_share": round(sec_share, 3),
                                    "candidates": _numbered_heading_candidates(html)}})


def _chapters(record: dict, nodes_by_slug: dict, *, section_bodies: dict | None = None,
              section_titles: dict | None = None, problems: list | None = None) -> list:
    """Build the chapter tree in source page order, with resolved titles,
    word counts and positional `order` from the detect_structure node. The
    printing number (`number`) is the detect_structure printed number, not the
    positional index."""
    groups: dict[str, list] = {}
    chapter_order: list = []
    for section in record["sections"]:
        if section["chapter"] not in groups:
            groups[section["chapter"]] = []
            chapter_order.append(section["chapter"])
        groups[section["chapter"]].append(section)
    chapter_titles, section_titles_out = _resolve_titles(
        record, nodes_by_slug, section_bodies, section_titles, problems)
    bodies = section_bodies or {}
    chapters = []
    for slug in chapter_order:
        secs = sorted(groups[slug], key=lambda s: (
            s["source_pages"][0] if s["source_pages"] else 0, s.get("order", 0)))
        node = nodes_by_slug.get(slug)
        title, title_source, title_confidence = chapter_titles[slug]
        sections = []
        for s in secs:
            html = bodies.get(s["file"])
            if html is not None:
                words, table_words = html_word_counts(html)
            else:
                words, table_words = int(s.get("word_count") or 0), 0
            sec_title, sec_source, sec_confidence = section_titles_out[s["key"]]
            sections.append({
                "slug": s["slug"], "title": sec_title,
                "title_source": sec_source, "title_confidence": sec_confidence,
                "order": s["order"],
                "file": s["file"], "source_pages": _page_span(s["source_pages"]),
                "word_count": words, "table_word_count": table_words,
                "md_file": f"sections/{slug}/{s['slug']}.md",
                "assets": list(s["assets"]),
                # Only sections with machine-read (OCR) text carry the key.
                **({"ocr_pages": list(s["ocr_pages"])} if s.get("ocr_pages") else {}),
            })
        pages = [p for s in secs for p in s["source_pages"]]
        chapters.append({
            "slug": slug,
            "title": title,
            "title_source": title_source,
            "title_confidence": title_confidence,
            "order": int(node["order"]) if node and "order" in node else secs[0]["order"],
            "number": node.get("number") if node else None,
            "source_pages": ([sections[0]["source_pages"][0], sections[-1]["source_pages"][1]]
                             if sections else ([min(pages), max(pages)] if pages else [0, 0])),
            "word_count": sum(s["word_count"] for s in sections),
            "table_word_count": sum(s["table_word_count"] for s in sections),
            "sections": sections,
        })
    chapters.sort(key=lambda c: c["order"])
    _apply_dominance(chapters, section_bodies, problems if problems is not None else [])
    return chapters


def action_counts(actions_doc: dict | None, chapter_slug: str, section_slug: str):
    """`(action_count, action_count_by_theme)` for one section from its
    actions.json; both None when the document has no actions.json. Rows with
    null slugs match no section; a null sector is counted in the count but not
    in the theme map."""
    if actions_doc is None:
        return None, None
    rows = [a for a in actions_doc.get("actions") or []
            if a.get("chapter_slug") == chapter_slug
            and a.get("section_slug") == section_slug]
    themes: dict = {}
    for action in rows:
        sector = action.get("sector")
        if sector:
            themes[sector] = themes.get(sector, 0) + 1
    return len(rows), dict(sorted(themes.items()))


def build_toc(meta: dict, actions_doc: dict | None = None,
              printed_contents: list | None = None) -> dict:
    """The per-document `toc.json` (contract §4), derived from meta.json so the
    two cannot disagree. Keys are fixed and there are no timestamps, so two
    builds give identical bytes."""
    chapters = []
    for chapter in meta["chapters"]:
        sections = []
        for section in chapter["sections"]:
            count, themes = action_counts(actions_doc, chapter["slug"], section["slug"])
            sections.append({
                "slug": section["slug"],
                "title": section["title"],
                "title_source": section["title_source"],
                "title_confidence": section["title_confidence"],
                "source_pages": list(section["source_pages"]),
                "word_count": section["word_count"],
                "table_word_count": section["table_word_count"],
                "action_count": count,
                "action_count_by_theme": themes,
                "md_file": section["md_file"],
            })
        if actions_doc is None:
            chapter_count, chapter_themes = None, None
        else:
            chapter_count = sum(s["action_count"] for s in sections)
            aggregated: dict = {}
            for section in sections:
                for code, value in (section["action_count_by_theme"] or {}).items():
                    aggregated[code] = aggregated.get(code, 0) + value
            chapter_themes = dict(sorted(aggregated.items()))
        chapters.append({
            "slug": chapter["slug"],
            "title": chapter["title"],
            "title_source": chapter["title_source"],
            "title_confidence": chapter["title_confidence"],
            "number": chapter.get("number"),
            "source_pages": list(chapter["source_pages"]),
            "word_count": chapter["word_count"],
            "table_word_count": chapter["table_word_count"],
            "action_count": chapter_count,
            "action_count_by_theme": chapter_themes,
            "sections": sections,
        })
    return {
        "doc_slug": meta["doc_slug"],
        "title": meta["title"],
        "page_count": meta["page_count"],
        "contract_version": CONTRACT_VERSION,
        "printed_contents": list(printed_contents or []),
        "chapters": chapters,
    }


def toc_json_text(toc: dict) -> str:
    # Compact JSON keeps toc.json smaller than meta.json even with the
    # printed_contents list; sorted keys and no timestamps keep it reproducible.
    return json.dumps(toc, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"


def expected_action_count(companion: dict, actions_doc: dict | None) -> int | None:
    """How many of the document's actions say they appear in `companion`.

    Only annex membership is recorded on an action (`in_annex`), so the count
    exists only for an `annex-of-actions` companion, and only when the
    document has an `actions.json`. Otherwise null: unknown, never 0.
    """
    if actions_doc is None or companion["kind"] != "annex-of-actions":
        return None
    return sum(1 for action in actions_doc.get("actions") or []
               if action.get("in_annex") is True)


def meta_companions(curated: list | None, actions_doc: dict | None) -> list:
    """`meta.json` `companions`: the curated fields from documents.yml plus
    the derived `expected_action_count`. No watcher fields: they change on
    every run and would break reproducible bundles (contract §7)."""
    return [{
        "kind": c["kind"],
        "title": c["title"],
        "landing_url": c["landing_url"],
        "status": c["status"],
        "doc_slug": c.get("doc_slug"),
        "evidence": c["evidence"],
        "checked_on": c["checked_on"],
        "expected_fields": list(c.get("expected_fields") or []),
        "expected_action_count": expected_action_count(c, actions_doc),
    } for c in curated or []]


def index_companions(companions: list, check_record: dict | None) -> list:
    """`index.json` `companions`: the `meta.json` fields plus the latest
    check_companions result, matched on (kind, landing_url). Null watcher
    fields when the companion was never checked (or is published)."""
    checks = {(c["kind"], c["landing_url"]): c
              for c in (check_record or {}).get("companions") or []}
    out = []
    for c in companions:
        check = checks.get((c["kind"], c["landing_url"])) if c["status"] == "pending" else None
        out.append({**c,
                    "last_checked_at": (check or {}).get("last_checked_at"),
                    "check_outcome": (check or {}).get("check_outcome")})
    return out


def contract_meta(record: dict, fetch_record: dict, structure_record: dict | None = None,
                  companions: list | None = None, *, section_titles: dict | None = None,
                  section_bodies: dict | None = None, actions_doc: dict | None = None,
                  printed_contents: list | None = None, problems: list | None = None) -> dict:
    """The bundle's `meta.json` (contract §4): the per-document record plus
    the navigation tree. Section `file` paths are already bundle-relative.
    `companions` is the output of meta_companions(). Title resolution,
    dominance confidence and word counts need the section HTML, so
    `_write_document` passes `section_bodies`; the pure tests may omit it.
    Any `UnknownSectionTitleSlug`, `ConflictingTitleOverride` or
    `DominantUnstructuredNode` diagnostics are appended to `problems`."""
    structure_record = structure_record or {}
    nodes = {n["slug"]: n for n in structure_record.get("nodes") or []}
    coverage = record["coverage"]
    issues: list = []
    chapters = _chapters(record, nodes, section_bodies=section_bodies,
                         section_titles=section_titles, problems=issues)
    if problems is not None:
        problems.extend(issues)
    return {
        "doc_slug": record["doc_slug"],
        "title": fetch_record.get("title") or record["doc_slug"],
        "publisher": fetch_record.get("publisher"),
        "public_body_id": fetch_record.get("public_body_id"),
        "source_url": fetch_record.get("url") or "",
        "published_date": fetch_record.get("published_date"),
        "page_count": record["page_count"],
        "detection_method": structure_record.get("detection_method"),
        "source_sha256": fetch_record.get("source_sha256"),
        # Pinned to the PDF fetch, not to this run — see the module docstring.
        "built_at": fetch_record.get("fetched_at"),
        "converter": record.get("converter"),
        "converter_version": record.get("converter_version"),
        "converter_config_sha256": record.get("converter_config_sha256"),
        "chapters": chapters,
        "coverage": {
            "page_count": record["page_count"],
            "gaps": list(coverage["gaps"]),
            "overlaps": list(coverage["overlaps"]),
            "furniture_pages": list(record.get("furniture_pages") or []),
            "accepted_text_loss": list(coverage.get("accepted_text_loss") or []),
            "accepted_image_loss": list(coverage.get("accepted_image_loss") or []),
        },
        "companions": list(companions or []),
    }


def figure_count(meta: dict) -> int:
    """Distinct `f` assets (figures) only; `t` and `g` assets are not figures."""
    return len({a for c in meta["chapters"] for s in c["sections"]
                for a in s["assets"] if _FIGURE_ASSET_RE.match(a)})


def _reports_on_list(value):
    """`reports_on` as a list, or None when the document declares none."""
    if value is None:
        return None
    if isinstance(value, str):
        return [value]
    return list(value)


def index_entry(fetch_record: dict, meta: dict, bundle_rel_path: str,
                bundle_sha256: str, bundle_bytes: int,
                document_entry: dict | None = None) -> dict:
    """One `index.json` `documents[]` entry (contract §3)."""
    section_count = sum(len(c["sections"]) for c in meta["chapters"])
    doc = document_entry if document_entry is not None else fetch_record
    annex = doc.get("status_annex")
    status_annex_url = (annex.get("url") if isinstance(annex, dict) else None)
    if status_annex_url is None:
        status_annex_url = doc.get("status_annex_url")
    return {
        "doc_slug": meta["doc_slug"],
        "title": meta["title"],
        "publisher": meta["publisher"],
        "public_body_id": meta["public_body_id"],
        "source_url": meta["source_url"],
        "published_date": meta["published_date"],
        "page_count": meta["page_count"],
        "chapter_count": len(meta["chapters"]),
        "section_count": section_count,
        "figure_count": figure_count(meta),
        "detection_method": meta["detection_method"],
        "bundle": bundle_rel_path,
        "bundle_sha256": bundle_sha256,
        "bundle_bytes": bundle_bytes,
        "source_sha256": meta["source_sha256"],
        "built_at": meta["built_at"],
        # Which transport policy this document belongs to, and in what
        # capacity; .get(): a record fetched before these fields existed
        # publishes null rather than failing the whole index.
        "policy_id": fetch_record.get("policy_id"),
        "policy_role": fetch_record.get("policy_role"),
        # Series place and report links, copied from the curated entry:
        # `role` is the curated value (null when not stated), `reports_on`
        # is null or a list, `status_annex_url` is the companion XLSX URL.
        "role": doc.get("role"),
        "reports_on": _reports_on_list(doc.get("reports_on")),
        "status_annex_url": status_annex_url,
        # The companions exactly as this bundle's meta.json has them. Cached
        # in output.json so a resumed run can tell when they changed;
        # _write_index_json adds the watcher fields.
        "companions": meta.get("companions", []),
    }


def _shift_headings(html: str, by: int = 2) -> str:
    """h2->h4, h3->h5, h4->h6 (section files only use h2-h4)."""
    return _HEADING_RE.sub(lambda m: f"<{m.group(1)}h{min(int(m.group(2)) + by, 6)}", html)


def build_full_html(meta: dict, section_bodies: dict[str, str]) -> str:
    """The whole document as one HTML fragment: h1 document title, h2 per
    chapter, h3 per section title, section-internal headings shifted down
    two levels so the hierarchy stays valid (contract §4)."""
    parts = [f"<h1>{escape(meta['title'])}</h1>\n",
             f"<p>Source: {escape(meta['source_url'])}</p>\n"]
    for chapter in meta["chapters"]:
        parts.append(f"<h2>{escape(chapter['title'])}</h2>\n")
        for section in chapter["sections"]:
            pages = section["source_pages"]
            body = _shift_headings(section_bodies[section["file"]]).strip()
            parts.append(f"<h3>{escape(section['title'])}</h3>\n"
                         f"<p><em>Pages {pages[0]}–{pages[1]}</em></p>\n{body}\n")
    return "\n".join(parts)


def wrap_full_html(fragment: str, meta: dict) -> str:
    """A complete standalone document around the `build_full_html` fragment:
    doctype, head (charset, title, the bundle stylesheet embedded plus the
    separate FULL_PAGE_CSS frame rule) and body. Applied only when writing
    `full.html` (bundle and loose); `full.md` is still derived from the bare
    fragment (design D6)."""
    title = escape(meta["title"])
    body = fragment if fragment.endswith("\n") else fragment + "\n"
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        f"<title>{title}</title>\n"
        "<style>\n"
        f"{STYLESHEET}{FULL_PAGE_CSS}"
        "</style>\n"
        "</head>\n"
        "<body>\n"
        f"{body}"
        "</body>\n"
        "</html>\n"
    )


class _DocMarkdown(MarkdownConverter):
    """Pipe-table cells must not contain a raw `|`. `sup` and `sub` stay as inline
    HTML: Markdown has no superscript, and flattening `MtCO2eq.<sup>25</sup>`
    to `MtCO2eq.25` loses the footnote marker."""

    def convert_sup(self, el, text, parent_tags=None):
        return f"<sup>{text}</sup>" if text.strip() else text

    def convert_sub(self, el, text, parent_tags=None):
        return f"<sub>{text}</sub>" if text.strip() else text

    def convert_td(self, el, text, parent_tags=None):
        return super().convert_td(el, text.replace("|", "\\|"), parent_tags)  # pyright: ignore[reportAttributeAccessIssue]

    def convert_th(self, el, text, parent_tags=None):
        return super().convert_th(el, text.replace("|", "\\|"), parent_tags)  # pyright: ignore[reportAttributeAccessIssue]


def html_to_markdown(html: str) -> str:
    """Pinned HTML-to-Markdown conversion (markdownify): ATX headings, `-`
    bullets, pipe tables. A cell with `colspan=N` keeps its text in the first
    column and is padded with N-1 empty cells; `rowspan` is not expressed.
    `data-*` attributes and `<details>` structure are dropped (text kept)."""
    out = _DocMarkdown(heading_style="ATX", bullets="-").convert(html)
    return re.sub(r"\n{3,}", "\n\n", out).strip() + "\n"


def build_full_md(full_html: str) -> str:
    return html_to_markdown(full_html)


def converter_credit(meta: dict) -> str | None:
    name = meta.get("converter")
    if not name:
        return None
    label = _CONVERTER_NAMES.get(name, name)
    version = meta.get("converter_version")
    return f"Converted with {label} {version}" if version else f"Converted with {label}"


def build_llms_txt(meta: dict) -> str:
    """A per-document `llms.txt` (contract §4). Links the section `.html`
    files and credits the converter by name and version (the converter's
    model licence requires attribution)."""
    section_count = sum(len(c["sections"]) for c in meta["chapters"])
    lines = [
        f"# {meta['title']}",
        "",
        f"> {meta.get('publisher') or 'Unknown publisher'} — "
        f"{len(meta['chapters'])} chapters, {section_count} sections, "
        f"{meta['page_count']} source pages.",
        f"> Source: {meta['source_url']}",
        "> Full text: full.md (derived from full.html)",
    ]
    credit = converter_credit(meta)
    if credit:
        lines.append(f"> {credit}. Keep this credit if you republish the text.")
    lines += ["", "## Chapters", ""]
    for chapter in meta["chapters"]:
        pages = chapter["source_pages"]
        lines.append(f"- [{chapter['title']}](sections/{chapter['slug']}/) "
                     f"— pages {pages[0]}–{pages[1]}")
        for section in chapter["sections"]:
            spages = section["source_pages"]
            lines.append(f"  - [{section['title']}]({section['file']}) "
                         f"— pages {spages[0]}–{spages[1]}")
    return "\n".join(lines) + "\n"

def build_index_html(documents: list[dict]) -> str:
    """The `public/documents/index.html` page: one row per published document
    with its public body name, title, its resources (LLMS.txt and bundle
    download) and its source PDF — so a scraper starting at the homepage can
    reach every document's machine-readable index. `documents` is the same
    shape as `index.json`'s `documents[]`."""
    rows = []
    for doc in sorted(documents, key=lambda d: d["doc_slug"]):
        publisher = escape(doc.get("publisher") or "Unknown publisher")
        title = escape(doc["title"])
        source_url = escape(doc["source_url"])
        bundle_rel = escape(doc["bundle"])
        llms_rel = escape(f"{doc['doc_slug']}/llms.txt")
        rows.append(
            "  <tr>\n"
            f"    <td>{publisher}</td>\n"
            f"    <td>{title}</td>\n"
            f'    <td><a href="{llms_rel}">LLMS.txt</a><br>'
            f'<a href="{bundle_rel}">gzip file</a></td>\n'
            f'    <td><a href="{source_url}">PDF</a></td>\n'
            "  </tr>"
        )
    body_rows = "\n".join(rows)
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        "<title>Strategies and Plans — PublicInformation.ie</title>\n"
        "<style>\n"
        f"{INDEX_CSS}"
        "</style>\n"
        "</head>\n"
        "<body>\n"
        "<h1>Strategies and Plans</h1>\n"
        '<p>Large public-interest strategy and plan documents from Irish public '
        "bodies, split into per-section HTML (plus a Markdown rendering of the whole text) with extracted figures. Download a document as a "
        "reproducible bundle, or read its machine-readable LLMS.txt index.</p>\n"
        "<table>\n"
        "  <tr><th>Public Body Name</th><th>Document Title</th><th>Resources</th><th>Source PDF</th></tr>\n"
        f"{body_rows}\n"
        "</table>\n"
        "</body>\n"
        "</html>\n"
    )


def meta_json_text(meta: dict) -> str:
    """Deterministic `meta.json`: sorted keys, fixed indent, trailing newline."""
    return json.dumps(meta, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def build_section_markdown(section: dict, body: str) -> str:
    """Per-section Markdown: the resolved title as the heading plus that
    section's HTML fragment converted exactly as `full.md` is. Loose only."""
    fragment = f"<h1>{escape(section['title'])}</h1>\n{body}"
    return html_to_markdown(fragment)


def bundle_entries(meta: dict, section_bodies: dict[str, str], asset_bytes: dict[str, bytes],
                   llms_txt: str, full_html: str, full_md: str,
                   toc: dict | None = None,
                   actions_bytes: bytes | None = None,
                   coverage_bytes: bytes | None = None,
                   targets_bytes: bytes | None = None,
                   glossary_bytes: bytes | None = None,
                   term_aliases_bytes: bytes | None = None,
                   crosswalk_bytes: bytes | None = None,
                   changelog_bytes: bytes | None = None,
                   action_register_bytes: bytes | None = None) -> list[tuple[str, bytes]]:
    """The bundle's file list, sorted by path (contract §7: reproducibility).
    An optional JSON argument is the exact file: the tar member and the loose
    file carry the same bytes. Without it the member is absent."""
    if toc is None:
        toc = build_toc(meta)
    entries = {
        "meta.json": meta_json_text(meta).encode("utf-8"),
        "toc.json": toc_json_text(toc).encode("utf-8"),
        "llms.txt": llms_txt.encode("utf-8"),
        "full.html": full_html.encode("utf-8"),
        "full.md": full_md.encode("utf-8"),
        "style.css": STYLESHEET.encode("utf-8"),
    }
    # Same names as OPTIONAL_LOOSE_FILES in src/lib/document_bundles.py.
    for name, data in (("actions.json", actions_bytes),
                       ("coverage.json", coverage_bytes),
                       ("targets.json", targets_bytes),
                       ("glossary.json", glossary_bytes),
                       ("term-aliases.json", term_aliases_bytes),
                       ("crosswalk.json", crosswalk_bytes),
                       ("changelog.json", changelog_bytes),
                       ("action-register.json", action_register_bytes)):
        if data is not None:
            entries[name] = data
    for path, body in section_bodies.items():
        entries[path] = body.encode("utf-8")
    for name, data in asset_bytes.items():
        entries[f"assets/{name}"] = data
    return sorted(entries.items())


# --------------------------------------------------------------------------
# process(): the disk I/O and per-document orchestration
# --------------------------------------------------------------------------

def _index_by_doc(path: Path) -> dict:
    if not Path(path).exists():
        return {}
    return {record["doc_slug"]: record
            for record in read_json(path).get("results", [])
            if "doc_slug" in record}


def _load_actions(steps_dir: Path, slugs: list) -> dict:
    """doc_slug -> parsed actions.json, for documents that have one.

    `actions.json` is built per document before packing by the
    `ACTIONS_STEP` step (change publish-climate-action-plan-chapter-actions,
    design D7). Until that step exists no document has one, and every
    companion's `expected_action_count` is null. An unreadable file is an
    error, never silently treated as "no actions".
    """
    found = {}
    for slug in slugs:
        path = Path(steps_dir) / ACTIONS_STEP / slug / "actions.json"
        if path.is_file():
            found[slug] = read_json(path)
    return found


def _load_actions_bytes(steps_dir: Path, slugs: list) -> dict:
    """doc_slug -> the exact bytes of its actions.json. The bundle and the
    loose file both carry these bytes, so they cannot differ."""
    found = {}
    for slug in slugs:
        path = Path(steps_dir) / ACTIONS_STEP / slug / "actions.json"
        if path.is_file():
            found[slug] = path.read_bytes()
    return found

def _load_optional_bytes(steps_dir: Path, slugs: list, filename: str) -> dict:
    """doc_slug -> exact bytes of one optional file from TARGETS_STEP."""
    found = {}
    for slug in slugs:
        path = Path(steps_dir) / TARGETS_STEP / slug / filename
        if path.is_file():
            found[slug] = path.read_bytes()
    return found

def _load_coverage_bytes(steps_dir: Path, slugs: list) -> dict:
    """doc_slug -> exact bytes of its coverage.json from COVERAGE_STEP."""
    found = {}
    for slug in slugs:
        path = Path(steps_dir) / COVERAGE_STEP / slug / "coverage.json"
        if path.is_file():
            found[slug] = path.read_bytes()
    return found


def _load_coverage_flags(steps_dir: Path) -> dict:
    """doc_slug -> list of coverage_flags from build_coverage/output.json."""
    path = Path(steps_dir) / COVERAGE_STEP / "output.json"
    if not path.is_file():
        return {}
    results = read_json(path).get("results", [])
    return {r["doc_slug"]: list(r.get("coverage_flags") or [])
            for r in results if "doc_slug" in r}


def _load_series_bytes(steps_dir: Path, slugs: list, filename: str) -> dict:
    """doc_slug -> exact bytes of one build_series_files output file."""
    found = {}
    for slug in slugs:
        path = Path(steps_dir) / SERIES_STEP / slug / filename
        if path.is_file():
            found[slug] = path.read_bytes()
    return found


def _sha256_or_none(data: bytes | None) -> str | None:
    return hashlib.sha256(data).hexdigest() if data is not None else None

def _error_dict(error_type: str, message: str, context: dict) -> dict:
    # The keys lib.file_utils.append_error keeps; any others are dropped.
    return {"step": STEP_NAME, "error_type": error_type, "error_message": message,
            "context": context}


class SlugSetChangedError(ValueError):
    """The candidate section slug set differs from the published one.

    Slugs are permanent public identifiers (design D8): publishing renamed
    sections would silently break every existing URL, so the run fails this
    document and leaves its published directory untouched unless the
    operator explicitly opts in with --allow-slug-changes."""

    def __init__(self, doc_slug: str, added: list, removed: list):
        self.doc_slug = doc_slug
        self.added = added
        self.removed = removed
        super().__init__(
            f"section slug set changed for {doc_slug}: "
            f"added {added or '[]'}, removed {removed or '[]'}; "
            "rerun with --allow-slug-changes if this is intentional")


class PublishGuardError(Exception):
    """The run is refused: carrying on could damage what is already published."""

    def __init__(self, errors: list[dict]):
        super().__init__("; ".join(e["error_message"] for e in errors))
        self.errors = errors


def preflight_errors(records: list[dict], fetched_by_doc: dict, structures_by_doc: dict,
                     assemble_dir: Path, doc_slug: str | None = None) -> list[dict]:
    """Every reason the inputs are missing or inconsistent; empty means safe to
    run. A wholly missing input is reported once, not once per document."""
    errors = []
    for missing, message in (
            (not records, "assemble_html output has no results"),
            (not fetched_by_doc, "fetch_pdfs/output.json is missing or has no results"),
            (not structures_by_doc, "detect_structure/output.json is missing or has no results")):
        if missing:
            errors.append(_error_dict("PublishBundlesInputMissing", message, {}))

    def mismatch(slug, message):
        errors.append(_error_dict("PublishBundlesInputMismatch", message, {"doc_slug": slug}))

    # Without a record, process() would index without it and prune its directory.
    if records and doc_slug is not None and all(r["doc_slug"] != doc_slug for r in records):
        mismatch(doc_slug, "--doc names a document not in assemble_html output")

    for record in records:
        slug = record["doc_slug"]
        if doc_slug is not None and slug != doc_slug:
            continue
        if fetched_by_doc and slug not in fetched_by_doc:
            mismatch(slug, "no fetch_pdfs record")
        # Held and non-publishable documents are never built, so need no more.
        if (fetched_by_doc.get(slug) or {}).get("hold") or not record.get("publishable"):
            continue
        if structures_by_doc and slug not in structures_by_doc:
            mismatch(slug, "no detect_structure record")
        if not (Path(assemble_dir) / record["bundle_dir"]).is_dir():
            mismatch(slug, f"assemble_html bundle_dir not found: {record['bundle_dir']}")
    return errors


def index_errors(results: list[dict], record_slugs: set[str], public_root: Path) -> list[dict]:
    """Every reason the accumulated results can't be indexed as they stand;
    empty means safe to carry on. A resumed run skips documents on the
    strength of output.json alone, so check them here."""
    errors = []
    for result in results:
        if result.get("status") not in ("published", "failed"):
            continue
        context = {"doc_slug": result["doc_slug"]}
        if result["doc_slug"] not in record_slugs:
            errors.append(_error_dict(
                "PublishBundlesStaleResult",
                "result from an earlier run for a document not in assemble_html output; "
                "rerun with --force and without --doc", context))
        if result["status"] != "published":
            continue
        name, size, sha256 = (result.get(k)
                              for k in ("bundle", "bundle_bytes", "bundle_sha256"))
        if name is None or size is None or sha256 is None:
            errors.append(_error_dict(
                "PublishBundlesIndexMismatch",
                "result lacks bundle fields; rerun with --force and without --doc", context))
            continue
        bundle = Path(public_root) / name
        if not bundle.is_file():
            errors.append(_error_dict(
                "PublishBundlesIndexMismatch",
                "bundle not found under public_root; build archives with "
                "`python scripts/build_document_bundles.py`, then rerun with "
                "--force and without --doc", context))
            continue
        data = bundle.read_bytes()
        if len(data) != size or hashlib.sha256(data).hexdigest() != sha256:
            errors.append(_error_dict(
                "PublishBundlesIndexMismatch",
                "bundle on disk does not match its result; rerun with --force and without --doc", context))
    return errors


def _exit_refused(errors: list[dict]) -> NoReturn:
    for error in errors:
        slug = error["context"].get("doc_slug")
        prefix = f"{slug}: " if slug else ""
        print(f"{error['error_type']}: {prefix}{error['error_message']}", file=sys.stderr)
    sys.exit(1)


def _meta_slug_set(meta: dict) -> set:
    """Section identity set of a contract meta: `chapter-slug/section-slug`."""
    return {f"{chapter['slug']}/{section['slug']}"
            for chapter in meta.get("chapters") or []
            for section in chapter.get("sections") or []}


def _check_slug_set(meta: dict, public_root: Path, *, allow_slug_changes: bool) -> None:
    """Fail (SlugSetChangedError) when the candidate slug set differs from
    the currently published loose meta.json. No published meta (first
    publication) is exempt; an explicit opt-in skips the check (design D8)."""
    if allow_slug_changes:
        return
    existing_path = public_root / meta["doc_slug"] / "meta.json"
    if not existing_path.is_file():
        return
    existing = _meta_slug_set(read_json(existing_path))
    candidate = _meta_slug_set(meta)
    if existing != candidate:
        raise SlugSetChangedError(
            meta["doc_slug"], sorted(candidate - existing), sorted(existing - candidate))


def _write_section_markdowns(doc_root: Path, meta: dict,
                              section_bodies: dict[str, str]) -> None:
    """Write each section's loose Markdown and remove stale loose `.md` files
    (for example after a slug change) under this document's `sections/`."""
    expected = set()
    for chapter in meta["chapters"]:
        for section in chapter["sections"]:
            rel = section["md_file"]
            path = doc_root / rel
            expected.add(path.resolve())
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(build_section_markdown(section, section_bodies[section["file"]]),
                            encoding="utf-8")
    sections_root = doc_root / "sections"
    if sections_root.is_dir():
        for old in sorted(sections_root.rglob("*.md")):
            if old.resolve() not in expected:
                old.unlink()
        for directory in sorted((p for p in sections_root.rglob("*") if p.is_dir()),
                                key=lambda p: len(p.parts), reverse=True):
            try:
                directory.rmdir()
            except OSError:
                pass


def _write_bundle_assets(bundle_assets_root: Path, doc_slug: str,
                         entries: dict[str, bytes]) -> None:
    """Write one document's archive-only files, removing stale files and empty
    folders. Files whose bytes are unchanged are left untouched."""
    doc_root = _safe_doc_root(bundle_assets_root, doc_slug)
    doc_root.mkdir(parents=True, exist_ok=True)
    expected = set(entries)
    for rel, data in sorted(entries.items()):
        path = doc_root / rel
        if path.is_file() and path.read_bytes() == data:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    for path in sorted(doc_root.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if path.is_file() or path.is_symlink():
            if path.relative_to(doc_root).as_posix() not in expected:
                path.unlink()
        elif path.is_dir():
            try:
                path.rmdir()
            except OSError:
                pass


def _write_document(record: dict, fetch_record: dict, structure_record: dict | None,
                    assemble_dir: Path, public_root: Path,
                    allow_slug_changes: bool = False,
                    companions: list | None = None, *,
                    bundle_assets_root: Path,
                    section_titles: dict | None = None,
                    actions_doc: dict | None = None,
                    actions_bytes: bytes | None = None,
                    coverage_bytes: bytes | None = None,
                    targets_bytes: bytes | None = None,
                    glossary_bytes: bytes | None = None,
                    term_aliases_bytes: bytes | None = None,
                    crosswalk_bytes: bytes | None = None,
                    changelog_bytes: bytes | None = None,
                    action_register_bytes: bytes | None = None,
                    step_dir: Path | None = None,
                    document_entry: dict | None = None) -> dict:
    """Build and write one document's bundle + loose files. Returns the
    index.json entry. Raises on any problem — the caller isolates failures
    per document. Raises SlugSetChangedError before writing anything when
    the candidate slug set differs from the published one (design D8)."""
    doc_slug = record["doc_slug"]
    if re.search(r"(^\.\.$|/|\\)", doc_slug) or doc_slug in (".", ".."):
        raise ValueError(f"unsafe doc_slug: {doc_slug!r}")
    bundle_root = (assemble_dir / record["bundle_dir"]).resolve()
    if not bundle_root.is_relative_to(assemble_dir.resolve()):
        raise ValueError(f"bundle_dir escapes the assemble_html step: {record['bundle_dir']!r}")

    section_bodies = {}
    for section in record["sections"]:
        if not section["file"].endswith(".html"):
            raise ValueError(f"section file is not .html: {section['file']!r}")
        section_bodies[section["file"]] = (
            bundle_root / section["file"]).read_text(encoding="utf-8")

    structure_record = structure_record or {}
    problems: list = []
    meta = contract_meta(record, fetch_record, structure_record, companions,
                         section_titles=section_titles, section_bodies=section_bodies,
                         actions_doc=actions_doc,
                         printed_contents=structure_record.get("printed_contents"),
                         problems=problems)
    _check_slug_set(meta, public_root, allow_slug_changes=allow_slug_changes)

    if step_dir is not None:
        for problem in problems:
            append_error(step_dir, {
                "step": STEP_NAME,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "error_type": problem["error_type"],
                "error_message": problem["error_message"],
                "context": {"doc_slug": doc_slug, **problem["context"]},
            })

    wanted_assets = sorted({asset for chapter in meta["chapters"]
                            for section in chapter["sections"] for asset in section["assets"]})
    asset_bytes = {name: (bundle_root / "assets" / name).read_bytes() for name in wanted_assets}

    toc = build_toc(meta, actions_doc, structure_record.get("printed_contents"))
    llms_txt = build_llms_txt(meta)
    fragment = build_full_html(meta, section_bodies)
    full_md = build_full_md(fragment)
    full_html = wrap_full_html(fragment, meta)
    entries = bundle_entries(meta, section_bodies, asset_bytes, llms_txt, full_html, full_md,
                             toc=toc, actions_bytes=actions_bytes,
                             coverage_bytes=coverage_bytes,
                             targets_bytes=targets_bytes, glossary_bytes=glossary_bytes,
                             term_aliases_bytes=term_aliases_bytes,
                             crosswalk_bytes=crosswalk_bytes,
                             changelog_bytes=changelog_bytes,
                             action_register_bytes=action_register_bytes)
    bundle = build_bundle_bytes(entries)
    bundle_sha256 = hashlib.sha256(bundle).hexdigest()

    archive_only = {"style.css": STYLESHEET.encode("utf-8")}
    for chapter in meta["chapters"]:
        for section in chapter["sections"]:
            archive_only[section["file"]] = section_bodies[section["file"]].encode("utf-8")
    for name, data in asset_bytes.items():
        archive_only[f"assets/{name}"] = data
    expected_archive_only = set(archive_only_paths(meta))
    if set(archive_only) != expected_archive_only:
        missing = sorted(expected_archive_only - set(archive_only))
        extra = sorted(set(archive_only) - expected_archive_only)
        raise ValueError(
            f"{doc_slug}: archive-only files do not match meta.json "
            f"(missing {missing}, extra {extra})")
    _write_bundle_assets(bundle_assets_root, doc_slug, archive_only)

    doc_root = public_root / doc_slug
    if doc_root.resolve().parent != public_root.resolve():
        raise ValueError(f"computed document path escapes public_root: {doc_root}")
    doc_root.mkdir(parents=True, exist_ok=True)
    (doc_root / "bundle.tar.gz").write_bytes(bundle)
    (doc_root / "meta.json").write_text(meta_json_text(meta), encoding="utf-8")
    (doc_root / "toc.json").write_text(toc_json_text(toc), encoding="utf-8")
    (doc_root / "llms.txt").write_text(llms_txt, encoding="utf-8")
    (doc_root / "full.html").write_text(full_html, encoding="utf-8")
    (doc_root / "full.md").write_text(full_md, encoding="utf-8")
    _write_section_markdowns(doc_root, meta, section_bodies)
    for name, data in (("actions.json", actions_bytes),
                       ("coverage.json", coverage_bytes),
                       ("targets.json", targets_bytes),
                       ("glossary.json", glossary_bytes),
                       ("term-aliases.json", term_aliases_bytes),
                       ("crosswalk.json", crosswalk_bytes),
                       ("changelog.json", changelog_bytes),
                       ("action-register.json", action_register_bytes)):
        path = doc_root / name
        if data is not None:
            path.write_bytes(data)
        elif path.exists():
            path.unlink()    # the document no longer qualifies for this optional file

    entry = index_entry(fetch_record, meta,
                        bundle_rel_path=f"{doc_slug}/bundle.tar.gz",
                        bundle_sha256=bundle_sha256, bundle_bytes=len(bundle),
                        document_entry=document_entry)
    # Resume state only: process() compares it to spot a changed actions.json.
    # _write_index_json drops it, so index.json keeps its contract shape.
    entry["actions_sha256"] = _sha256_or_none(actions_bytes)
    entry["targets_sha256"] = _sha256_or_none(targets_bytes)
    entry["glossary_sha256"] = _sha256_or_none(glossary_bytes)
    entry["term_aliases_sha256"] = _sha256_or_none(term_aliases_bytes)
    entry["crosswalk_sha256"] = _sha256_or_none(crosswalk_bytes)
    entry["changelog_sha256"] = _sha256_or_none(changelog_bytes)
    entry["action_register_sha256"] = _sha256_or_none(action_register_bytes)
    return entry


def _safe_doc_root(public_root: Path, doc_slug: str) -> Path:
    """Resolve `public_root/<doc_slug>`, raising if the slug isn't a plain,
    direct child name — same posture as the doc_slug/arcname safety checks
    above (`_write_document`, `_assert_safe_arcname`), applied here so a
    directory-removal path can never be tricked outside `public_root`."""
    if re.search(r"(^\.\.$|/|\\)", doc_slug) or doc_slug in (".", ".."):
        raise ValueError(f"unsafe doc_slug: {doc_slug!r}")
    doc_root = public_root / doc_slug
    if doc_root.resolve().parent != public_root.resolve():
        raise ValueError(f"computed document path escapes public_root: {doc_root}")
    return doc_root


def _remove_stale_doc_dir(public_root: Path, bundle_assets_root: Path,
                          doc_slug: str) -> None:
    """Remove a document's published directory and its archive-only files, if
    any. Called whenever a doc_slug is no longer among the current run's
    successfully-published or -failed set, so `bundle.tar.gz`/`meta.json`/
    `full.md`/`llms.txt` from a stale prior run never outlive their
    `index.json` entry (contract §3: "a document that disappears from
    index.json should disappear from the site")."""
    public_doc_root = _safe_doc_root(public_root, doc_slug)
    assets_doc_root = _safe_doc_root(bundle_assets_root, doc_slug)
    if public_doc_root.is_dir():
        shutil.rmtree(public_doc_root)
    if assets_doc_root.is_dir():
        shutil.rmtree(assets_doc_root)


def _prune_orphaned_doc_dirs(public_root: Path, bundle_assets_root: Path,
                             valid_slugs: set, step_dir: Path) -> None:
    """Remove any `public_root` subdirectory whose name isn't a slug present
    in this run's `index.json` (`documents[]` or `failed[]`), and any
    `bundle_assets_root` subdirectory without a matching published directory.
    Covers a doc_slug being deleted from `documents.yml` entirely or renamed —
    not just the not-publishable regression handled inline in `process()` —
    without ever half-publishing (per-directory failures are logged and
    skipped, not fatal to the batch)."""
    if public_root.is_dir():
        for child in sorted(public_root.iterdir()):
            if not child.is_dir() or child.name in valid_slugs:
                continue
            try:
                _remove_stale_doc_dir(public_root, bundle_assets_root, child.name)
            except Exception as e:
                append_error(step_dir, _error_dict(
                    "PublishBundlesStaleDirRemovalFailed", str(e),
                    {"doc_slug": child.name}))
    if bundle_assets_root.is_dir():
        for child in sorted(bundle_assets_root.iterdir()):
            if not child.is_dir():
                continue
            if child.name in valid_slugs and (public_root / child.name).is_dir():
                continue
            try:
                _remove_stale_doc_dir(public_root, bundle_assets_root, child.name)
            except Exception as e:
                append_error(step_dir, _error_dict(
                    "PublishBundlesStaleDirRemovalFailed", str(e),
                    {"doc_slug": child.name}))


def _blocking_message(record: dict) -> str:
    blocking = record.get("blocking_errors") or []
    kinds = sorted({e.get("error_type", "?") for e in blocking})
    detail = ", ".join(
        f"{e['error_type']}" + (f" p{e['page']}" if "page" in e else "")
        for e in blocking[:20])
    more = f" (+{len(blocking) - 20} more)" if len(blocking) > 20 else ""
    return (f"assemble_html marked this document not publishable "
            f"({', '.join(kinds) or 'no blocking errors recorded'}): {detail}{more}")


def process(records, fetched_by_doc, structures_by_doc, assemble_dir,
           step_dir, public_root, writer, doc_slug=None, verbose=False,
           allow_slug_changes=False, companions_by_doc=None, checks_by_doc=None,
           actions_by_doc=None, section_titles_by_doc=None,
           actions_bytes_by_doc=None, coverage_bytes_by_doc=None,
           coverage_by_doc=None, targets_bytes_by_doc=None,
           glossary_bytes_by_doc=None, term_aliases_bytes_by_doc=None,
           crosswalk_bytes_by_doc=None, changelog_bytes_by_doc=None,
           action_register_bytes_by_doc=None, documents_by_doc=None, *,
           areas=None, bundle_assets_root):
    """Pack every publishable document into a bundle and (re)write
    `public/documents/index.json` from the full accumulated result set.

    `companions_by_doc` is each document's curated `companions` from
    documents.yml, `section_titles_by_doc` its curated `section_titles`,
    `checks_by_doc` the check_companions records and `actions_by_doc` each
    document's parsed `actions.json` (absent: none). `areas` is the
    policy-area vocabulary; with it, index.json is classified."""
    step_dir = Path(step_dir)
    assemble_dir = Path(assemble_dir)
    public_root = Path(public_root)
    bundle_assets_root = Path(bundle_assets_root)
    errors_path = step_dir / "errors.json"
    previous_errors = read_json(errors_path) if errors_path.exists() else []
    input_keys = {r["doc_slug"] for r in records}

    def check_index():
        # Against the unfiltered records: --doc must not make other documents stale.
        return index_errors(writer.results, {r["doc_slug"] for r in records}, public_root)

    # Resumed results first, so a refusal leaves everything published as it was.
    guard_errors = check_index()
    if guard_errors:
        replaced = {(e.get("context") or {}).get("doc_slug")
                    for e in guard_errors if isinstance(e, dict)}
        write_json(errors_path,
                   retained_errors(previous_errors, input_keys, replaced))
        append_errors(step_dir, guard_errors)
        writer.flush_errors()
        raise PublishGuardError(guard_errors)

    documents = records
    if doc_slug is not None:
        documents = [r for r in documents if r["doc_slug"] == doc_slug]

    # What each document's meta.json `companions` should be. A resumed run
    # skips documents already published, and fetch_pdfs (also resumable) may
    # not have re-read documents.yml, so compare against the cached entry and
    # rebuild any in-scope document whose companions changed (D3, task 3.1).
    actions_by_doc = actions_by_doc or {}
    actions_bytes_by_doc = actions_bytes_by_doc or {}
    coverage_bytes_by_doc = coverage_bytes_by_doc or {}
    coverage_by_doc = coverage_by_doc or {}
    targets_bytes_by_doc = targets_bytes_by_doc or {}
    glossary_bytes_by_doc = glossary_bytes_by_doc or {}
    term_aliases_bytes_by_doc = term_aliases_bytes_by_doc or {}
    crosswalk_bytes_by_doc = crosswalk_bytes_by_doc or {}
    changelog_bytes_by_doc = changelog_bytes_by_doc or {}
    action_register_bytes_by_doc = action_register_bytes_by_doc or {}
    documents_by_doc = documents_by_doc or {}
    wanted = {r["doc_slug"]: meta_companions((companions_by_doc or {}).get(r["doc_slug"]),
                                             actions_by_doc.get(r["doc_slug"]))
              for r in records}
    in_scope = {r["doc_slug"] for r in documents}
    stale = {r["doc_slug"] for r in writer.results
             if r.get("status") == "published" and r["doc_slug"] in in_scope
             and (r.get("companions") != wanted[r["doc_slug"]]
                  or r.get("actions_sha256")
                  != _sha256_or_none(actions_bytes_by_doc.get(r["doc_slug"]))
                  or r.get("targets_sha256")
                  != _sha256_or_none(targets_bytes_by_doc.get(r["doc_slug"]))
                  or r.get("glossary_sha256")
                  != _sha256_or_none(glossary_bytes_by_doc.get(r["doc_slug"]))
                  or r.get("term_aliases_sha256")
                  != _sha256_or_none(term_aliases_bytes_by_doc.get(r["doc_slug"]))
                  or r.get("crosswalk_sha256")
                  != _sha256_or_none(crosswalk_bytes_by_doc.get(r["doc_slug"]))
                  or r.get("changelog_sha256")
                  != _sha256_or_none(changelog_bytes_by_doc.get(r["doc_slug"]))
                  or r.get("action_register_sha256")
                  != _sha256_or_none(action_register_bytes_by_doc.get(r["doc_slug"])))}
    if stale:
        writer.results = [r for r in writer.results if r.get("doc_slug") not in stale]
        writer.processed_keys -= stale

    force = bool(getattr(writer, "_force", False))
    if force and doc_slug is None:
        processed_keys = input_keys
    else:
        processed_keys = {r["doc_slug"] for r in documents
                          if not writer.is_processed(r["doc_slug"])}
    write_json(errors_path,
               retained_errors(previous_errors, input_keys, processed_keys))

    for record in documents:
        slug = record["doc_slug"]
        if writer.is_processed(slug):
            continue
        if verbose:
            print(f"  {slug} ...", end=" ", flush=True)

        hold = (fetched_by_doc.get(slug) or {}).get("hold")
        if hold:
            # Explicit withholding wins over every other state, including a
            # document that happens to be publishable.
            writer.append([{
                "doc_slug": slug, "status": "failed", "reason": "held",
                "message": hold,
            }])
            try:
                _remove_stale_doc_dir(public_root, bundle_assets_root, slug)
            except Exception as e:
                append_error(step_dir, _error_dict(
                    "PublishBundlesStaleDirRemovalFailed", str(e), {"doc_slug": slug}))
            if verbose:
                print("[held]", flush=True)
            continue

        if not record.get("publishable"):
            writer.append([{
                "doc_slug": slug, "status": "failed", "reason": "not_publishable",
                "message": _blocking_message(record),
            }])
            # A document that published successfully on a prior run and now
            # regresses to not-publishable must not leave its old bundle
            # live at its old URL — see contract §3.
            try:
                _remove_stale_doc_dir(public_root, bundle_assets_root, slug)
            except Exception as e:
                append_error(step_dir, _error_dict(
                    "PublishBundlesStaleDirRemovalFailed", str(e), {"doc_slug": slug}))
            if verbose:
                print("[not publishable]", flush=True)
            continue

        fetch_record = fetched_by_doc.get(slug)
        if fetch_record is None:
            append_error(step_dir, _error_dict(
                "PublishBundlesFailed", "no fetch_pdfs record for this document",
                {"doc_slug": slug}))
            writer.append([])
            if verbose:
                print("[error]", flush=True)
            continue

        try:
            entry = _write_document(
                record, fetch_record, structures_by_doc.get(slug),
                assemble_dir, public_root,
                allow_slug_changes=allow_slug_changes,
                companions=wanted[slug],
                bundle_assets_root=bundle_assets_root,
                section_titles=(section_titles_by_doc or {}).get(slug),
                actions_doc=actions_by_doc.get(slug),
                actions_bytes=actions_bytes_by_doc.get(slug),
                coverage_bytes=coverage_bytes_by_doc.get(slug),
                targets_bytes=targets_bytes_by_doc.get(slug),
                glossary_bytes=glossary_bytes_by_doc.get(slug),
                term_aliases_bytes=term_aliases_bytes_by_doc.get(slug),
                crosswalk_bytes=crosswalk_bytes_by_doc.get(slug),
                changelog_bytes=changelog_bytes_by_doc.get(slug),
                action_register_bytes=action_register_bytes_by_doc.get(slug),
                step_dir=step_dir,
                document_entry=documents_by_doc.get(slug))
        except SlugSetChangedError as e:
            # Design D8: the existing published directory stays untouched.
            # Recording the document as failed (not merely unprocessed) keeps
            # the orphan-prune below from removing that directory.
            append_error(step_dir, _error_dict(
                "PublishBundlesSlugChanged", str(e),
                {"doc_slug": slug, "added": e.added, "removed": e.removed}))
            writer.append([{
                "doc_slug": slug, "status": "failed", "reason": "slug_changed",
                "message": str(e)}])
            if verbose:
                print("[slug-changed]", flush=True)
            continue
        except Exception as e:
            # One document's bundle failing to build (a missing asset file, a
            # stale sibling record) must not abort the batch. Not marked
            # processed, so a later run retries it.
            append_error(step_dir, _error_dict(
                "PublishBundlesFailed", str(e), {"doc_slug": slug}))
            writer.append([])
            if verbose:
                print("[error]", flush=True)
            continue

        writer.append([{**entry, "status": "published"}])
        if verbose:
            print("published", flush=True)

    # Backstop for what this run wrote.
    backstop = check_index()
    if backstop:
        append_errors(step_dir, backstop)
        writer.flush_errors()
        raise PublishGuardError(backstop)

    _write_index_json(writer.results, public_root, wanted, checks_by_doc or {},
                      coverage_by_doc,
                      documents_by_doc=documents_by_doc, areas=areas)

    # General orphan-prune (contract §3, "never half-published"): remove any
    # public_root subdirectory that isn't a slug in the index we just wrote.
    valid_slugs = {r["doc_slug"] for r in writer.results
                  if r.get("status") in ("published", "failed")}
    _prune_orphaned_doc_dirs(public_root, bundle_assets_root, valid_slugs, step_dir)


def _coverage_flags(value) -> list:
    if isinstance(value, dict):
        value = value.get("coverage_flags") or []
    if not isinstance(value, (list, tuple, set)):
        return []
    return sorted({str(flag) for flag in value if flag})


def classify_index(index: dict, documents_by_doc: dict, areas: dict) -> dict:
    """Add each published entry's classification and the `policy_areas` list
    (contract §3). `areas` is the policy-area vocabulary by notation. A
    published document with no curated classification is an error."""
    used = set()
    for entry in index["documents"]:
        curated = documents_by_doc.get(entry["doc_slug"])
        if curated is None or "policy_area" not in curated:
            raise ValueError(f"{entry['doc_slug']}: published but not classified in documents.yml")
        entry.update({field: curated[field] for field in CLASSIFICATION_FIELDS})
        used.add(curated["policy_area"])
    index["policy_areas"] = [
        {key: areas[notation][key] for key in ("notation", "label", "uri", "cofog")}
        for notation in sorted(used)]
    return index


def reindex(public_root: Path, documents_by_doc: dict, areas: dict) -> dict:
    """Refresh the classification in the published index.json. Every other
    field of every entry is left as it is, so no bundle is read or built."""
    path = Path(public_root) / "index.json"
    index = classify_index(read_json(path), documents_by_doc, areas)
    index["version"] = CONTRACT_VERSION
    index["generated_at"] = datetime.now(timezone.utc).isoformat()
    write_json(path, index)
    return index


def _write_index_json(results: list, public_root: Path, companions_by_doc: dict | None = None,
                      checks_by_doc: dict | None = None,
                      coverage_by_doc: dict | None = None,
                      documents_by_doc: dict | None = None,
                      areas: dict | None = None) -> None:
    """Write index.json and index.html. Every entry's `companions` is
    overlaid here, not cached, so the latest check shows even when no bundle
    was rebuilt (design D3). A published entry keeps the companions its
    meta.json has; a failed entry (no bundle) takes them from documents.yml,
    so a held document still lists a pending annex."""
    companions_by_doc = companions_by_doc or {}
    checks_by_doc = checks_by_doc or {}
    coverage_by_doc = coverage_by_doc or {}

    def entry(r):
        out = {k: v for k, v in r.items()
               if k not in ("status", "actions_sha256", "targets_sha256",
                            "glossary_sha256", "term_aliases_sha256",
                            "crosswalk_sha256", "changelog_sha256",
                            "action_register_sha256")}
        slug = r["doc_slug"]
        base = (r["companions"] if r["status"] == "published" and "companions" in r
                else companions_by_doc.get(slug, []))
        out["companions"] = index_companions(base, checks_by_doc.get(slug))
        out["coverage_flags"] = _coverage_flags(coverage_by_doc.get(slug))
        return out

    published = sorted((r for r in results if r["status"] == "published"),
                       key=lambda r: r["doc_slug"])
    failed = sorted((r for r in results if r["status"] == "failed"),
                    key=lambda r: r["doc_slug"])
    index = {
        "version": CONTRACT_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "documents": [entry(r) for r in published],
        "failed": [entry(r) for r in failed],
    }
    if areas is not None:  # None only in tests of the other index fields
        classify_index(index, documents_by_doc or {}, areas)
    public_root.mkdir(parents=True, exist_ok=True)
    write_json(public_root / "index.json", index)
    (public_root / "index.html").write_text(
        build_index_html(index["documents"]), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(
        description="Pack each publishable document into a reproducible bundle "
                    "and write public/documents/index.json")
    parser.add_argument("--input", default=None, help="Path to assemble_html/output.json")
    parser.add_argument("--index-only", action="store_true",
                        help="Only refresh the classification in the published index.json")
    parser.add_argument("--output", default=None, help="Path to write output.json")
    parser.add_argument("--force", action="store_true", help="Re-publish every document")
    parser.add_argument("--verbose", action="store_true", help="Print progress")
    parser.add_argument("--public-root", type=Path, default=None,
                        help="Override public/documents/ (defaults to the repo root's)")
    parser.add_argument("--bundle-assets-root", type=Path, default=None,
                        help="Override pipelines/document_pipeline/bundle_assets/ "
                             "(defaults to the repo root's; required with --public-root)")
    parser.add_argument("--allow-slug-changes", action="store_true",
                        help="Publish documents whose section slug set changed "
                             "vs the published bundle (slugs are permanent "
                             "public identifiers; use only for an intentional "
                             "restructure)")
    add_doc_arg(parser)
    args = parser.parse_args()
    if args.input is None and not args.index_only:
        parser.error("--input is required")
    if args.index_only:
        public_root = args.public_root or (STEP_DIR.parents[3] / "public" / "documents")
        index = reindex(public_root, {d["doc_slug"]: d for d in load_documents()},
                        load_vocabulary())
        print(f"Reclassified {len(index['documents'])} document(s) in {public_root / 'index.json'}")
        return
    if (args.public_root is None) != (args.bundle_assets_root is None):
        parser.error("--public-root and --bundle-assets-root must be given together")
    if args.allow_slug_changes:
        print("WARNING: --allow-slug-changes given: section slug changes vs "
              "the published bundles will be published.", file=sys.stderr)

    step_dir = STEP_DIR
    output_path = Path(args.output) if args.output else step_dir / "output.json"

    input_path = Path(args.input)
    records = read_json(input_path).get("results", [])

    # Fan-in, resolved by path: the shared runner passes exactly one --input.
    assemble_dir = input_path.resolve().parent
    steps_dir = assemble_dir.parent
    structures_by_doc = _index_by_doc(steps_dir / "detect_structure" / "output.json")
    fetched_by_doc = _index_by_doc(steps_dir / "fetch_pdfs" / "output.json")
    # Companions come straight from documents.yml (not the fetch record), so
    # an edit reaches meta.json without a forced re-fetch; check results come
    # from check_companions, which runs just before this step.
    documents = load_documents()
    curated_roles = load_curated_roles()
    documents_by_doc = {
        d["doc_slug"]: {**d, "role": curated_roles.get(d["doc_slug"])}
        for d in documents
    }
    companions_by_doc = {d["doc_slug"]: d["companions"] or [] for d in documents}
    section_titles_by_doc = {d["doc_slug"]: d.get("section_titles") or {} for d in documents}
    checks_by_doc = _index_by_doc(steps_dir / "check_companions" / "output.json")
    actions_by_doc = _load_actions(steps_dir, [r["doc_slug"] for r in records])
    actions_bytes_by_doc = _load_actions_bytes(steps_dir, [r["doc_slug"] for r in records])
    slugs = [r["doc_slug"] for r in records]
    targets_bytes_by_doc = _load_optional_bytes(steps_dir, slugs, "targets.json")
    glossary_bytes_by_doc = _load_optional_bytes(steps_dir, slugs, "glossary.json")
    term_aliases_bytes_by_doc = _load_optional_bytes(steps_dir, slugs, "term-aliases.json")
    coverage_bytes_by_doc = _load_coverage_bytes(steps_dir, slugs)
    coverage_by_doc = _load_coverage_flags(steps_dir)
    crosswalk_bytes_by_doc = _load_series_bytes(steps_dir, slugs, "crosswalk.json")
    changelog_bytes_by_doc = _load_series_bytes(steps_dir, slugs, "changelog.json")
    action_register_bytes_by_doc = _load_series_bytes(
        steps_dir, slugs, "action-register.json")

    public_root = args.public_root or (step_dir.parents[3] / "public" / "documents")
    bundle_assets_root = (args.bundle_assets_root
                          or step_dir.parents[3] / "pipelines" / "document_pipeline"
                          / "bundle_assets")

    # Refuse before anything is written: with an input missing, process() would
    # empty index.json and prune every published document.
    errors = preflight_errors(records, fetched_by_doc, structures_by_doc,
                              assemble_dir, doc_slug=args.doc)
    if errors:
        errors_path = step_dir / "errors.json"
        previous_errors = [] if args.force else (
            read_json(errors_path) if errors_path.exists() else [])
        input_keys = {r["doc_slug"] for r in records}
        replaced = {(e.get("context") or {}).get("doc_slug")
                    for e in errors if isinstance(e, dict)}
        write_json(errors_path,
                   retained_errors(previous_errors, input_keys, replaced) + errors)
        _exit_refused(errors)

    writer = IncrementalWriter(output_path, STEP_NAME, key_field="doc_slug",
                               force=args.force, target_key=args.doc, input_path=args.input)
    if writer.processed_keys:
        print(f"Resuming: {len(writer.processed_keys)} already done, skipping...")

    try:
        process(records, fetched_by_doc, structures_by_doc, assemble_dir,
                step_dir, public_root, writer, doc_slug=args.doc, verbose=args.verbose,
                allow_slug_changes=args.allow_slug_changes,
                companions_by_doc=companions_by_doc, checks_by_doc=checks_by_doc,
                actions_by_doc=actions_by_doc,
                actions_bytes_by_doc=actions_bytes_by_doc,
                coverage_bytes_by_doc=coverage_bytes_by_doc,
                coverage_by_doc=coverage_by_doc,
                targets_bytes_by_doc=targets_bytes_by_doc,
                glossary_bytes_by_doc=glossary_bytes_by_doc,
                term_aliases_bytes_by_doc=term_aliases_bytes_by_doc,
                crosswalk_bytes_by_doc=crosswalk_bytes_by_doc,
                changelog_bytes_by_doc=changelog_bytes_by_doc,
                action_register_bytes_by_doc=action_register_bytes_by_doc,
                section_titles_by_doc=section_titles_by_doc,
                documents_by_doc=documents_by_doc,
                areas=load_vocabulary(),
                bundle_assets_root=bundle_assets_root)
    except PublishGuardError as e:
        # process() has already appended these to errors.json.
        _exit_refused(e.errors)

    count = writer.finalize()
    write_status(step_dir, count)
    published = sum(1 for r in read_json(output_path).get("results", [])
                    if r.get("status") == "published")
    print(f"Wrote {published} of {len(records)} document bundle(s) to {public_root}")


if __name__ == "__main__":
    main()
