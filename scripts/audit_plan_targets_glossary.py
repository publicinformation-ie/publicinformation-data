#!/usr/bin/env python3
"""Read-only audit of the published Climate Action Plan editions for target/KPI
tables and glossary/defined-terms sections.

The audit is deterministic and never edits published data. It writes
`docs/analysis/2026-12-plan-targets-glossary-baseline.md` unless `--check` is
given, in which case it exits 1 when the committed baseline differs.

Every `<table>` in every published Plan edition is classified as either a
target/KPI candidate, an action table, or another table. Nothing is dropped
without a classification, so the baseline can show what was looked at and why a
table was skipped.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tarfile
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DOCUMENTS = REPO_ROOT / "public" / "documents"
OUTPUT_PATH = REPO_ROOT / "docs" / "analysis" / "2026-12-plan-targets-glossary-baseline.md"

GLOSSARY_RE = re.compile(r"\b(glossary|definitions?|defined\s+terms?|terms)\b", re.IGNORECASE)
TARGET_HEADING_RE = re.compile(
    r"(key\s+metrics?(?:\s+to\s+deliver)?|key\s+targets?|national\s+target|"
    r"targets?\s+(?:20\d{2}|for\s+20\d{2})|20\d{2}\s+kpis?|2030\s+kpi|"
    r"overview\s+of\s+emissions\s+targets?|abatement)",
    re.IGNORECASE,
)
ACTION_TABLE_RE = re.compile(
    r"(new\s+actions\s+to\s+support\s+delivery|action\s+number|"
    r"key\s+actions\s+to\s+deliver|actions?\s+for\s+20\d{2})",
    re.IGNORECASE,
)
GARBLED_NUMBER_RE = re.compile(r"(?<![\d,])\d{1,3}(?:,\d{3}){1,}\d(?![\d,])")


class _TableAndHeadingParser(HTMLParser):
    """Collect headings and tables (with caption, page and row text) in order."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items: list[dict] = []
        self._heading: list[str] | None = None
        self._table: dict | None = None
        self._caption: list[str] | None = None
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._cell_tag: str | None = None
        self._depth = 0

    @staticmethod
    def _clean(parts: list[str]) -> str:
        text = "".join(parts)
        return re.sub(r"\s+", " ", text).strip()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._heading = []
        elif tag == "table":
            self._table = {
                "kind": "table",
                "page": int(attrs.get("data-page") or 0),
                "caption": "",
                "caption_parts": [],
                "heading": self._last_heading(),
                "rows": [],
            }
        elif self._table is not None:
            if tag == "caption":
                self._caption = []
            elif tag == "tr":
                self._row = []
            elif tag in {"th", "td"} and self._row is not None:
                self._cell = []
                self._cell_tag = tag
                self._depth += 1
            elif tag == "br" and self._cell is not None:
                self._cell.append(" ")

    def handle_endtag(self, tag):
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"} and self._heading is not None:
            text = self._clean(self._heading)
            if text:
                self.items.append({"kind": "heading", "text": text})
            self._heading = None
        elif self._table is not None:
            if tag == "caption" and self._caption is not None:
                self._table["caption"] = self._clean(self._caption)
                self._table["caption_parts"] = list(self._caption)
                self._caption = None
            elif tag in {"th", "td"} and self._cell is not None:
                if self._row is not None:
                    self._row.append(self._clean(self._cell))
                self._cell = None
                self._cell_tag = None
                self._depth = max(0, self._depth - 1)
            elif tag == "tr" and self._row is not None:
                if any(c for c in self._row):
                    self._table["rows"].append(self._row)
                self._row = None
            elif tag == "table":
                self.items.append(self._table)
                self._table = None

    def handle_data(self, data):
        if self._heading is not None:
            self._heading.append(data)
        if self._cell is not None:
            self._cell.append(data)
        if self._caption is not None:
            self._caption.append(data)

    def _last_heading(self) -> str:
        for item in reversed(self.items):
            if item["kind"] == "heading":
                return item["text"]
        return ""


@dataclass
class PlanEdition:
    slug: str
    title: str
    sections: list[dict]


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def published_plan_editions(public_documents: Path = PUBLIC_DOCUMENTS) -> list[PlanEdition]:
    """Published CAP Plan editions (policy_role primary), in index order."""
    index_path = public_documents / "index.json"
    if not index_path.is_file():
        return []
    index = _load_json(index_path)
    entries = {d["doc_slug"]: d for d in index.get("documents", [])}
    # The published library index is the source of truth: a held Plan edition
    # is under failed[], not documents[].
    documents = index.get("documents", [])
    editions = []
    for entry in documents:
        slug = entry["doc_slug"]
        if not slug.startswith("climate-action-plan-"):
            continue
        if slug.endswith("-annex-of-actions") or "progress-report" in slug:
            continue
        meta_path = public_documents / slug / "meta.json"
        if not meta_path.is_file():
            continue
        meta = _load_json(meta_path)
        sections = []
        for chapter in meta.get("chapters", []):
            for section in chapter.get("sections", []):
                sections.append({
                    "chapter_slug": chapter["slug"],
                    "chapter_title": chapter.get("title") or chapter["slug"],
                    "slug": section["slug"],
                    "title": section.get("title") or section["slug"],
                    "file": section["file"],
                    "source_pages": section.get("source_pages") or [],
                })
        editions.append(PlanEdition(slug=slug, title=entry.get("title") or slug,
                                    sections=sections))
    return sorted(editions, key=lambda e: e.slug)


def parse_section_html(html: str) -> list[dict]:
    parser = _TableAndHeadingParser()
    parser.feed(html or "")
    parser.close()
    return parser.items


def _bundle_section_html(doc_slug: str, file_name: str,
                         public_documents: Path = PUBLIC_DOCUMENTS) -> str:
    """Read one section HTML from the published bundle archive."""
    bundle = public_documents / doc_slug / "bundle.tar.gz"
    if not bundle.is_file():
        raise FileNotFoundError(
            f"missing document archive: {bundle}; build it with "
            "`uv run python scripts/build_document_bundles.py`")
    with tarfile.open(bundle, mode="r:gz") as tar:
        try:
            member = tar.getmember(file_name)
        except KeyError:
            return ""
        handle = tar.extractfile(member)
        return handle.read().decode("utf-8") if handle is not None else ""


def _section_html(edition: PlanEdition, section: dict,
                  public_documents: Path = PUBLIC_DOCUMENTS) -> str:
    return _bundle_section_html(edition.slug, section["file"], public_documents)


def classify_tables(edition: PlanEdition, public_documents: Path = PUBLIC_DOCUMENTS) -> list[dict]:
    """Every table in an edition, classified; order is source order."""
    out: list[dict] = []
    for section in edition.sections:
        html = _section_html(edition, section, public_documents)
        if not html:
            continue
        items = parse_section_html(html)
        previous_candidate = False
        table_ordinal = 0
        current_heading = ""
        for item in items:
            if item["kind"] == "heading":
                current_heading = item["text"]
                continue
            table_ordinal += 1
            table = item
            rows = table["rows"]
            header = rows[0] if rows else []
            caption = table["caption"]
            heading = table["heading"] or current_heading
            joined = " ".join([caption, heading, *[" ".join(r) for r in rows[:3]]])
            if ACTION_TABLE_RE.search(joined):
                classification, reason = "skipped", "action table"
            elif TARGET_HEADING_RE.search(" ".join([caption, heading])) or (
                    previous_candidate and not caption
                    and any(re.search(r"\b(19|20)\d{2}\b.*(kpi|abatement)", " ".join(h),
                                      re.IGNORECASE) for h in header)):
                classification, reason = "candidate", "target/KPI table signal"
            elif TARGET_HEADING_RE.search(caption or ""):
                classification, reason = "candidate", "target/KPI caption"
            elif previous_candidate and not caption:
                classification, reason = "candidate", "continuation of a target table"
            else:
                classification, reason = "skipped", "no target/KPI table signal"
            previous_candidate = classification == "candidate"
            garbled = []
            for row in rows:
                for cell in row:
                    garbled.extend(GARBLED_NUMBER_RE.findall(cell))
            out.append({
                "doc_slug": edition.slug,
                "chapter_slug": section["chapter_slug"],
                "section_slug": section["slug"],
                "section_title": section["title"],
                "page": table["page"],
                "table_ordinal": table_ordinal,
                "caption": caption,
                "heading": heading,
                "columns": len(header),
                "rows": len(rows),
                "classification": classification,
                "reason": reason,
                "garbled_cells": sorted(set(garbled)),
            })
    return out


def glossary_sections(edition: PlanEdition, public_documents: Path = PUBLIC_DOCUMENTS) -> list[dict]:
    found = []
    for section in edition.sections:
        if not (GLOSSARY_RE.search(section["title"]) or GLOSSARY_RE.search(section["slug"])):
            continue
        html = _section_html(edition, section, public_documents)
        items = parse_section_html(html)
        tables = sum(1 for i in items if i["kind"] == "table")
        found.append({
            "doc_slug": edition.slug,
            "chapter_slug": section["chapter_slug"],
            "section_slug": section["slug"],
            "title": section["title"],
            "source_pages": section["source_pages"],
            "tables": tables,
            "figures": html.count("<figure"),
        })
    return found


def render_baseline(public_documents: Path = PUBLIC_DOCUMENTS) -> str:
    editions = published_plan_editions(public_documents)
    all_tables = []
    all_glossaries = []
    for edition in editions:
        all_tables.extend(classify_tables(edition, public_documents))
        all_glossaries.extend(glossary_sections(edition, public_documents))

    lines = [
        "# Climate Action Plan target/KPI tables and glossary baseline",
        "",
        "Generated read-only by `scripts/audit_plan_targets_glossary.py` from",
        "the published `public/documents` bundles. Do not hand-edit; rerun the script.",
        "",
        "## Published Plan editions",
        "",
    ]
    for edition in editions:
        lines.append(f"- `{edition.slug}` — {edition.title}")
    lines += [
        "",
        "## Glossary / defined-terms sections",
        "",
    ]
    for item in all_glossaries:
        lines.append(
            f"- `{item['doc_slug']}` — {item['chapter_slug']}/{item['section_slug']} "
            f"({item['title']}), pages {item['source_pages']}, "
            f"{item['tables']} table(s), {item['figures']} figure(s)"
        )

    candidates = [t for t in all_tables if t["classification"] == "candidate"]
    skipped = [t for t in all_tables if t["classification"] == "skipped"]
    lines += [
        "",
        "## Table audit summary",
        "",
        f"- Tables scanned: {len(all_tables)}",
        f"- Target/KPI candidates: {len(candidates)}",
        f"- Action tables skipped: {sum(1 for t in skipped if t['reason'] == 'action table')}",
        f"- Other tables skipped: {sum(1 for t in skipped if t['reason'] != 'action table')}",
        "",
        "Every table is listed below with its classification; no candidate is silently skipped.",
        "",
        "### Target/KPI candidates",
        "",
    ]
    for item in candidates:
        caption = item["caption"] or "(no caption)"
        garble = (f"; garbled cell examples: {', '.join(item['garbled_cells'])}"
                  if item["garbled_cells"] else "")
        lines.append(
            f"- `{item['doc_slug']}` — p{item['page']} #{item['table_ordinal']} in "
            f"`{item['chapter_slug']}/{item['section_slug']}`: {caption}; "
            f"heading: {item['heading'] or '(none)'}; {item['rows']} rows x "
            f"{item['columns']} columns{garble}"
        )

    lines += ["", "### Skipped tables", ""]
    for item in skipped:
        caption = item["caption"] or "(no caption)"
        lines.append(
            f"- `{item['doc_slug']}` — p{item['page']} #{item['table_ordinal']} in "
            f"`{item['chapter_slug']}/{item['section_slug']}`: {caption}; "
            f"reason: {item['reason']}"
        )

    lines += ["", "## Published extraction files", ""]
    for edition in editions:
        doc_root = public_documents / edition.slug
        targets_path = doc_root / "targets.json"
        glossary_path = doc_root / "glossary.json"
        aliases_path = doc_root / "term-aliases.json"
        target_text = ("absent" if not targets_path.is_file() else
                       f"{len(_load_json(targets_path).get('targets', []))} target row(s)")
        glossary_text = ("absent" if not glossary_path.is_file() else
                         f"{len(_load_json(glossary_path).get('terms', []))} term(s)")
        aliases_text = ("absent" if not aliases_path.is_file() else
                        f"{len(_load_json(aliases_path).get('aliases', []))} alias entry(ies)")
        lines.append(
            f"- `{edition.slug}` — targets.json: {target_text}; "
            f"glossary.json: {glossary_text}; term-aliases.json: {aliases_text}"
        )

    lines += ["", "## Known review examples", ""]
    by_caption: dict[str, list[dict]] = {}
    for item in candidates:
        for key in ("Table 14.5", "Table 14.6", "Table 15.5"):
            if item["caption"].startswith(key):
                by_caption.setdefault(key, []).append(item)
    for key in ("Table 14.5", "Table 14.6", "Table 15.5"):
        hits = by_caption.get(key, [])
        if hits:
            lines.append(
                f"- `{key}` found on CAP24 page(s) "
                f"{', '.join(str(h['page']) for h in hits)}"
            )
        else:
            lines.append(f"- `{key}` NOT FOUND")
    garbled = sorted({g for t in all_tables for g in t["garbled_cells"]})
    lines.append(
        "- Garbled numeric cells: "
        + (", ".join(f"`{g}`" for g in garbled) if garbled else "none found")
    )
    lines.append(
        "- CAP26/27 target/KPI tables: "
        + (", ".join(
            f"{t['chapter_slug']} p{t['page']}"
            for t in candidates if t["doc_slug"] == "climate-action-plan-2026-2027"
        ) or "none found")
    )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="Exit 1 when the committed baseline differs")
    args = parser.parse_args()
    text = render_baseline()
    if args.check:
        if not OUTPUT_PATH.is_file() or OUTPUT_PATH.read_text(encoding="utf-8") != text:
            print(f"Out of date: {OUTPUT_PATH.relative_to(REPO_ROOT)}. "
                  "Run scripts/audit_plan_targets_glossary.py.", file=sys.stderr)
            return 1
        print("plan targets/glossary baseline is up to date")
        return 0
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(text, encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
