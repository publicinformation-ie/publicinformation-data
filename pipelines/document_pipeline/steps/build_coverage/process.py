#!/usr/bin/env python3
"""Step: build_coverage — write one `coverage.json` per published document.

The manifest compares what the source says it contains with what was
extracted: page count against section page ranges, printed contents entries
against matched top-level chapters, curated `expected_action_count` and
resolved source action IDs against the published `actions.json`, curated
`expected_parts` against published titles/headings and the PDF-absence
declarations, and image-only placeholder table cells. It also derives the
short `coverage_flags` list that `publish_bundles` overlays on `index.json`.

Nothing here guesses: a missing action is listed, an absent appendix needs the
curated `absent_from_pdf: true` evidence, and a document with no published
structure reports parts as `unverified`. The output has no timestamps, so two
builds from the same inputs give identical bytes.
"""
from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import re
import sys
import unicodedata
from pathlib import Path

from documents import load_documents
from lib.cli_utils import add_doc_arg
from lib.file_utils import read_json, write_json, write_status
from steps.publish_bundles.process import (
    CONTRACT_VERSION,
    build_toc,
    contract_meta,
    meta_companions,
)

STEP_NAME = "build_coverage"
STEP_DIR = Path(__file__).parent
ACTIONS_PIPELINE = "actions_pipeline"
ACTIONS_STEP = "build_action_files"
RESOLVED_REL = Path("steps") / "resolve_action_identity" / "output.json"

VALID_PART_STATUSES = (
    "present", "absent-in-source", "missing-from-extraction", "unverified")


class _SectionParser(HTMLParser):
    """Collect heading texts and count image-only table cells in section HTML."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.headings: list[str] = []
        self.image_only_cells = 0
        self._heading: list[str] | None = None
        self._cells: list[dict] = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._heading = []
        elif tag in {"th", "td"}:
            self._cells.append({"text": False, "image": False})
        elif tag == "img" and self._cells:
            self._cells[-1]["image"] = True
        elif tag == "br" and self._cells:
            pass

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"} and self._heading is not None:
            text = " ".join("".join(self._heading).split())
            if text:
                self.headings.append(text)
            self._heading = None
        elif tag in {"th", "td"} and self._cells:
            cell = self._cells.pop()
            if cell["image"] and not cell["text"]:
                self.image_only_cells += 1

    def handle_data(self, data):
        if self._heading is not None:
            self._heading.append(data)
        if self._cells and data.strip():
            self._cells[-1]["text"] = True


def _parse_section(html: str) -> _SectionParser:
    parser = _SectionParser()
    parser.feed(html or "")
    parser.close()
    return parser


def normalize_title(text) -> str:
    """Case-, accent-, punctuation- and whitespace-insensitive title key."""
    value = unicodedata.normalize("NFKD", str(text or ""))
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.casefold()
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def _heading_matches(label: str, titles: list[str], headings: list[str]) -> bool:
    wanted = normalize_title(label)
    if not wanted:
        return False
    for candidate in (*titles, *headings):
        norm = normalize_title(candidate)
        if norm == wanted or norm.startswith(wanted + " "):
            return True
    return False


def image_placeholder_count(section_html) -> int:
    """Count table cells that contain only image(s) and no text."""
    if isinstance(section_html, dict):
        values = section_html.values()
    else:
        values = section_html or []
    return sum(_parse_section(html).image_only_cells for html in values)


def _extracted_pages(meta: dict) -> int:
    pages = set()
    for chapter in meta.get("chapters") or []:
        for section in chapter.get("sections") or []:
            source = section.get("source_pages") or []
            numbers = [int(p) for p in source if isinstance(p, (int, float))]
            if not numbers:
                continue
            pages.update(range(min(numbers), max(numbers) + 1))
    return len(pages)


def _section_metrics(meta: dict, toc: dict) -> dict:
    printed = toc.get("printed_contents") or []
    if not printed:
        return {"printed_toc": None, "extracted": 0}
    top = [entry for entry in printed
           if isinstance(entry, dict) and entry.get("level") == 1]
    if not top:
        return {"printed_toc": None, "extracted": 0}
    printed_titles = {normalize_title(entry.get("title")) for entry in top}
    chapters = meta.get("chapters") or []
    matched = sum(1 for chapter in chapters
                  if normalize_title(chapter.get("title")) in printed_titles)
    return {"printed_toc": len(top), "extracted": matched}


def _action_metrics(entry: dict, actions_doc: dict | None,
                    source_action_ids) -> dict:
    expected = entry.get("expected_action_count")
    published = []
    if actions_doc is not None:
        published = [a for a in actions_doc.get("actions") or []
                     if isinstance(a, dict)]
    extracted = len(published)
    published_ids = {a.get("action_id") for a in published if a.get("action_id")}
    source_ids = set(source_action_ids or [])
    missing_ids = sorted(source_ids - published_ids)
    return {"expected": expected, "extracted": extracted,
            "missing_ids": missing_ids}


def _part_status(part: dict, titles: list[str], headings: list[str],
                 structure_available: bool) -> str:
    if not structure_available:
        return "unverified"
    if _heading_matches(part.get("label"), titles, headings):
        return "present"
    if part.get("absent_from_pdf"):
        return "absent-in-source"
    return "missing-from-extraction"


def build_document(doc_slug: str, meta: dict, toc: dict, section_html,
                   entry: dict | None, actions_doc: dict | None,
                   source_action_ids=None,
                   contract_version: str = CONTRACT_VERSION) -> dict:
    """The deterministic `coverage.json` content for one document."""
    entry = entry or {}
    meta = meta or {}
    toc = toc or {}
    html_by_file = section_html if isinstance(section_html, dict) else {}
    headings = [text for html in html_by_file.values()
                for text in _parse_section(html).headings]
    chapters = meta.get("chapters") or []
    titles = [chapter.get("title") for chapter in chapters]
    for chapter in chapters:
        titles.extend(section.get("title")
                      for section in chapter.get("sections") or [])
    structure_available = bool(chapters) or bool(html_by_file)

    parts = []
    for part in entry.get("expected_parts") or []:
        parts.append({
            "label": part.get("label"),
            "status": _part_status(part, titles, headings, structure_available),
            "evidence": part.get("evidence"),
        })

    return {
        "doc_slug": doc_slug,
        "contract_version": contract_version,
        "pages": {
            "expected": int(meta.get("page_count") or 0),
            "extracted": _extracted_pages(meta),
        },
        "sections": _section_metrics(meta, toc),
        "actions": _action_metrics(entry, actions_doc, source_action_ids),
        "parts": parts,
        "image_placeholders": image_placeholder_count(html_by_file),
    }


def coverage_flags(coverage: dict) -> list[str]:
    """Sorted `index.json` flag codes derived from one manifest."""
    flags = set()
    pages = coverage.get("pages") or {}
    if pages.get("extracted", 0) < pages.get("expected", 0):
        flags.add("pages_gap")
    sections = coverage.get("sections") or {}
    printed = sections.get("printed_toc")
    if printed is not None and sections.get("extracted", 0) < printed:
        flags.add("sections_missing")
    actions = coverage.get("actions") or {}
    expected = actions.get("expected")
    if ((expected is not None and actions.get("extracted", 0) < expected)
            or actions.get("missing_ids")):
        flags.add("actions_missing")
    statuses = {p.get("status") for p in coverage.get("parts") or []}
    if "missing-from-extraction" in statuses:
        flags.add("part_missing")
    if "absent-in-source" in statuses:
        flags.add("part_absent_in_source")
    if "unverified" in statuses:
        flags.add("part_unverified")
    if coverage.get("image_placeholders", 0) > 0:
        flags.add("image_placeholders")
    return sorted(flags)


def render_coverage(content: dict) -> bytes:
    """Deterministic coverage.json bytes: fixed key order, indent 2, newline."""
    return (json.dumps(content, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _index_records(path: Path) -> dict:
    if not Path(path).is_file():
        return {}
    data = read_json(path).get("results", [])
    return {r["doc_slug"]: r for r in data if "doc_slug" in r}


def _load_actions(step_dir: Path, slugs: list[str]) -> dict:
    found = {}
    for slug in slugs:
        path = Path(step_dir) / ACTIONS_STEP / slug / "actions.json"
        if path.is_file():
            found[slug] = read_json(path)
    return found


def _source_action_ids(actions_dir: Path) -> dict[str, list[str]]:
    """doc_slug -> resolved source action IDs (own rows + joined rows).

    Raw out-of-edition reprints are not included: the actions pipeline keeps
    them in `reprints`, and they are not actions of this document's edition.
    """
    path = Path(actions_dir) / RESOLVED_REL
    if not path.is_file():
        return {}
    resolved = read_json(path)
    by_doc: dict[str, list[str]] = {}
    for action in resolved.get("actions") or []:
        slug = action.get("plan_slug")
        action_id = action.get("action_id")
        if slug and action_id:
            by_doc.setdefault(slug, []).append(action_id)
    for row in resolved.get("joined_rows") or []:
        slug = row.get("source_slug")
        action_id = row.get("action_id")
        if slug and action_id:
            by_doc.setdefault(slug, []).append(action_id)
    return by_doc


def _read_sections(record: dict, assemble_dir: Path) -> dict[str, str]:
    bundle_root = Path(assemble_dir) / record.get("bundle_dir", "")
    bodies = {}
    for section in record.get("sections") or []:
        relative = section.get("file")
        if not relative:
            continue
        path = bundle_root / relative
        bodies[relative] = path.read_text(encoding="utf-8") if path.is_file() else ""
    return bodies


def process(records: list[dict], fetched_by_doc: dict, structures_by_doc: dict,
            documents: list[dict], assemble_dir: Path, step_dir: Path,
            *, actions_by_doc: dict | None = None,
            source_action_ids_by_doc: dict | None = None,
            doc_slug: str | None = None,
            contract_version: str = CONTRACT_VERSION,
            dry_run: bool = False, verbose: bool = False) -> list[dict]:
    step_dir = Path(step_dir)
    assemble_dir = Path(assemble_dir)
    docs_by_slug = {d["doc_slug"]: d for d in documents}
    actions_by_doc = actions_by_doc or {}
    source_action_ids_by_doc = source_action_ids_by_doc or {}
    results = []

    for record in records:
        slug = record["doc_slug"]
        if doc_slug is not None and slug != doc_slug:
            continue
        hold = (fetched_by_doc.get(slug) or {}).get("hold")
        if hold:
            skipped, reason = True, "held"
        elif record.get("publishable", True) is False:
            skipped, reason = True, "not_publishable"
        else:
            skipped, reason = False, None

        out_dir = step_dir / slug
        out_path = out_dir / "coverage.json"
        if skipped:
            if not dry_run and out_path.exists():
                out_path.unlink()
            results.append({"doc_slug": slug, "status": "skipped",
                            "reason": reason, "coverage_flags": []})
            continue

        actions_doc = actions_by_doc.get(slug)
        section_html = _read_sections(record, assemble_dir)
        fetch_record = fetched_by_doc.get(slug) or {}
        structure_record = structures_by_doc.get(slug) or {}
        entry = docs_by_slug.get(slug) or {}
        record_for_meta = {**record, "coverage": record.get("coverage") or {
            "gaps": [], "overlaps": []}}
        companions = meta_companions(entry.get("companions") or [], actions_doc)
        problems: list = []
        meta = contract_meta(
            record_for_meta, fetch_record, structure_record, companions,
            section_titles=entry.get("section_titles") or {},
            section_bodies=section_html, actions_doc=actions_doc,
            printed_contents=structure_record.get("printed_contents"),
            problems=problems)
        toc = build_toc(meta, actions_doc,
                        structure_record.get("printed_contents"))
        content = build_document(
            slug, meta, toc, section_html, entry, actions_doc,
            source_action_ids=source_action_ids_by_doc.get(slug),
            contract_version=contract_version)
        flags = coverage_flags(content)
        if not dry_run:
            out_dir.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(render_coverage(content))
        if verbose or dry_run:
            print(f"  {slug}: pages {content['pages']['extracted']}/"
                  f"{content['pages']['expected']}, "
                  f"sections {content['sections']['extracted']}/"
                  f"{content['sections']['printed_toc']}, "
                  f"actions {content['actions']['extracted']}/"
                  f"{content['actions']['expected']}, "
                  f"flags {flags}")
        results.append({"doc_slug": slug, "status": "written",
                        "coverage_flags": flags})
    results.sort(key=lambda r: r["doc_slug"])

    if not dry_run:
        # Remove coverage files of documents that no longer qualify but were
        # not in this result set (stale directories from prior runs).
        valid = {r["doc_slug"] for r in results
                 if r["status"] == "written"}
        if doc_slug is None and step_dir.is_dir():
            for child in sorted(step_dir.iterdir()):
                if not child.is_dir() or child.name in valid:
                    continue
                stale = child / "coverage.json"
                if stale.exists():
                    stale.unlink()
    return results


def main():
    parser = argparse.ArgumentParser(
        description="Write coverage.json for each published document")
    parser.add_argument("--input", required=True, help="Path to assemble_html/output.json")
    parser.add_argument("--output", default=None, help="Path to write output.json")
    parser.add_argument("--force", action="store_true",
                        help="Accepted for the runner; the step always rebuilds")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print coverage counts and write nothing")
    add_doc_arg(parser)
    args = parser.parse_args()

    step_dir = STEP_DIR
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    input_path = Path(args.input)
    assemble_dir = input_path.resolve().parent
    steps_dir = assemble_dir.parent
    records = read_json(input_path).get("results", [])
    fetched = _index_records(steps_dir / "fetch_pdfs" / "output.json")
    structures = _index_records(steps_dir / "detect_structure" / "output.json")
    documents = load_documents()
    slugs = [r["doc_slug"] for r in records]
    actions = _load_actions(steps_dir, slugs)
    pipelines_root = step_dir.parents[2]
    source_ids = _source_action_ids(pipelines_root / ACTIONS_PIPELINE)

    results = process(
        records, fetched, structures, documents, assemble_dir, step_dir,
        actions_by_doc=actions, source_action_ids_by_doc=source_ids,
        doc_slug=args.doc, dry_run=args.dry_run, verbose=args.verbose)
    if args.dry_run:
        return

    merged = results
    if args.doc and output_path.is_file():
        prior = read_json(output_path).get("results", [])
        scope = {r["doc_slug"] for r in results}
        merged = sorted(
            [r for r in prior if r.get("doc_slug") not in scope] + results,
            key=lambda r: r["doc_slug"])
    write_json(output_path, {
        "metadata": {"step": STEP_NAME, "contract_version": CONTRACT_VERSION},
        "results": merged,
    })
    write_status(step_dir, sum(1 for r in merged if r["status"] == "written"))
    written = [r for r in merged if r["status"] == "written"]
    print(f"Wrote coverage.json for {len(written)} document(s)")


if __name__ == "__main__":
    main()
