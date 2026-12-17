#!/usr/bin/env python3
"""Step: extract_targets_glossary — publish targets.json, glossary.json and the
series-level term-aliases.json for the published Climate Action Plan editions.

Reads published section HTML plus the PDF text layer (`extract_pages` page
JSON), and the curated `plan_targets.yml` / `term_aliases.yml`. Writes one
directory per Plan edition under this step's directory:

* `<doc_slug>/targets.json` when the edition has rows in a curated target table;
* `<doc_slug>/glossary.json` when the edition has a glossary/defined-terms section;
* `<doc_slug>/term-aliases.json` on the newest published edition only.

`publish_bundles` packs these files and writes the matching loose copies.
Nothing upstream is rewritten; source wording is never changed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from documents import load_documents
from lib.cli_utils import add_doc_arg
from lib.file_utils import read_json, write_json, write_status
from plan_targets import (
    PLAN_TARGETS_PATH,
    TERM_ALIASES_PATH,
    default_plan_edition_slugs,
    load_plan_targets,
    load_term_aliases,
)
from steps.extract_targets_glossary.aliases import build_term_aliases, render_term_aliases
from steps.extract_targets_glossary.glossary import extract_glossary, render_glossary
from steps.extract_targets_glossary.targets import extract_targets, render_targets
from steps.publish_bundles.process import CONTRACT_VERSION

STEP_NAME = "extract_targets_glossary"
STEP_DIR = Path(__file__).parent


def _index_records(path: Path) -> dict:
    if not Path(path).is_file():
        return {}
    data = read_json(path).get("results", [])
    return {r["doc_slug"]: r for r in data if "doc_slug" in r}


def _sections_with_html(record: dict, assemble_dir: Path) -> list[dict]:
    bundle_root = Path(assemble_dir) / record.get("bundle_dir", "")
    sections = []
    for section in record.get("sections") or []:
        item = dict(section)
        item["html"] = (bundle_root / section["file"]).read_text(encoding="utf-8")
        if not item.get("key"):
            item["key"] = f"{item.get('chapter', '')}/{item.get('slug', '')}"
        sections.append(item)
    return sections


def _edition_dates(documents: list[dict], fetched: dict) -> list[dict]:
    editions = []
    for doc in documents:
        if doc["doc_slug"] not in default_plan_edition_slugs(documents):
            continue
        fetched_record = fetched.get(doc["doc_slug"]) or {}
        editions.append({
            "doc_slug": doc["doc_slug"],
            "published_date": (fetched_record.get("published_date")
                               or doc.get("published_date")),
            "policy_id": doc.get("policy_id"),
        })
    return sorted(editions, key=lambda e: e["doc_slug"])


def _newest_edition(editions: list[dict]) -> str | None:
    if not editions:
        return None
    def key(e):
        date = e.get("published_date") or ""
        year = date[:4] if date else ""
        return (date, year, e["doc_slug"])
    return max(editions, key=key)["doc_slug"]


def process(records: list[dict], fetched_by_doc: dict, documents: list[dict],
            pages_by_doc: dict, assemble_dir: Path, step_dir: Path, config: dict,
            *, term_aliases_path=None, term_aliases_config: dict | None = None,
            contract_version: str = CONTRACT_VERSION, doc_slug: str | None = None,
            dry_run: bool = False, verbose: bool = False) -> tuple[list[dict], dict]:
    step_dir = Path(step_dir)
    assemble_dir = Path(assemble_dir)
    edition_slugs = default_plan_edition_slugs(documents)
    editions = _edition_dates(documents, fetched_by_doc)
    by_slug = {r["doc_slug"]: r for r in records}
    buildable, skipped = [], {}
    for doc in documents:
        slug = doc["doc_slug"]
        if slug not in edition_slugs or slug not in by_slug:
            continue
        record = by_slug[slug]
        if (fetched_by_doc.get(slug) or {}).get("hold"):
            skipped[slug] = "held"
        elif not record.get("publishable"):
            skipped[slug] = "not_publishable"
        else:
            buildable.append(slug)
    buildable.sort()
    published_editions = [e for e in editions if e["doc_slug"] in buildable]
    newest_slug = _newest_edition(published_editions)

    built: dict[str, dict] = {}
    audits = []
    for slug in buildable:
        record = by_slug[slug]
        sections = _sections_with_html(record, assemble_dir)
        pages = pages_by_doc.get(slug) or {}
        targets, target_audit = extract_targets(
            slug, sections, pages, config, contract_version)
        glossary, glossary_audit = extract_glossary(
            slug, sections, pages, config, contract_version)
        built[slug] = {
            "targets": targets, "glossary": glossary,
            "sections": sections, "pages": pages,
        }
        audits.append(target_audit)
        audits.append(glossary_audit)

    known_metric_keys = {alias["metric_key"] for alias in config.get("metric_aliases", [])}
    for slug in buildable:
        targets = built[slug]["targets"]
        if targets:
            known_metric_keys |= {row["metric_key"] for row in targets["targets"]}
    aliases_config = term_aliases_config
    if term_aliases_path is not None:
        aliases_config = load_term_aliases(
            term_aliases_path,
            edition_slugs=edition_slugs,
            known_metric_keys=known_metric_keys)
    aliases_content = None
    if aliases_config is not None:
        aliases_content = build_term_aliases(
            aliases_config, editions, contract_version)

    results = []
    written_count = 0
    for slug in buildable:
        in_scope = doc_slug is None or doc_slug == slug
        targets = built[slug]["targets"]
        glossary = built[slug]["glossary"]
        is_newest = slug == newest_slug
        if in_scope and not dry_run:
            out_dir = step_dir / slug
            out_dir.mkdir(parents=True, exist_ok=True)
            targets_path = out_dir / "targets.json"
            if targets is not None:
                targets_path.write_bytes(render_targets(targets))
            elif targets_path.exists():
                targets_path.unlink()
            glossary_path = out_dir / "glossary.json"
            if glossary is not None:
                glossary_path.write_bytes(render_glossary(glossary))
            elif glossary_path.exists():
                glossary_path.unlink()
            aliases_path = out_dir / "term-aliases.json"
            if is_newest and aliases_content is not None:
                aliases_path.write_bytes(render_term_aliases(aliases_content))
            elif aliases_path.exists():
                aliases_path.unlink()
        if in_scope:
            written_count += 1
        if verbose or dry_run:
            print(f"  {slug}: {len(targets['targets']) if targets else 0} target(s), "
                  f"{len(glossary['terms']) if glossary else 0} glossary term(s), "
                  f"term aliases {'yes' if is_newest and aliases_content else 'no'}")
        results.append({
            "doc_slug": slug, "status": "written",
            "target_count": len(targets["targets"]) if targets else 0,
            "glossary_count": len(glossary["terms"]) if glossary else 0,
            "has_targets": targets is not None,
            "has_glossary": glossary is not None,
            "has_term_aliases": bool(is_newest and aliases_content is not None),
        })
    for slug in sorted(skipped):
        if doc_slug is not None and slug != doc_slug:
            continue
        if not dry_run:
            out_dir = step_dir / slug
            for name in ("targets.json", "glossary.json", "term-aliases.json"):
                path = out_dir / name
                if path.exists():
                    path.unlink()
        results.append({"doc_slug": slug, "status": "skipped", "reason": skipped[slug]})

    audit = {
        "fallback_metric_keys": [
            entry for doc_audit in audits
            for entry in doc_audit.get("fallback_metric_keys", [])
        ],
        "notes": [
            note for doc_audit in audits
            for note in doc_audit.get("notes", [])
        ],
    }
    if not dry_run:
        write_json(step_dir / "audit.json", audit)
    return results, audit


def _load_pages_for(edition_slugs: set, steps_dir: Path) -> dict:
    pages_by_doc = {}
    extract_index = steps_dir / "extract_pages" / "output.json"
    if not extract_index.is_file():
        return pages_by_doc
    extract_dir = extract_index.parent
    for record in read_json(extract_index).get("results", []):
        slug = record.get("doc_slug")
        if slug not in edition_slugs:
            continue
        pages = {}
        for entry in record.get("pages") or []:
            path = extract_dir / entry["file"]
            if path.is_file():
                pages[int(entry["number"])] = read_json(path)
        pages_by_doc[slug] = pages
    return pages_by_doc


def main():
    parser = argparse.ArgumentParser(
        description="Write targets.json, glossary.json and term-aliases.json "
                    "for the published Climate Action Plan editions")
    parser.add_argument("--input", required=True, help="Path to assemble_html/output.json")
    parser.add_argument("--output", default=None, help="Path to write output.json")
    parser.add_argument("--force", action="store_true",
                        help="Accepted for the runner; the step always rebuilds")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print the counts and write nothing")
    add_doc_arg(parser)
    args = parser.parse_args()

    step_dir = STEP_DIR
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    input_path = Path(args.input)
    assemble_dir = input_path.resolve().parent
    steps_dir = assemble_dir.parent
    records = read_json(input_path).get("results", [])
    fetched = _index_records(steps_dir / "fetch_pdfs" / "output.json")
    documents = load_documents()
    config = load_plan_targets(document_slugs={d["doc_slug"] for d in documents})
    edition_slugs = default_plan_edition_slugs(documents)
    pages_by_doc = _load_pages_for(edition_slugs, steps_dir)

    results, audit = process(
        records, fetched, documents, pages_by_doc, assemble_dir, step_dir, config,
        term_aliases_path=TERM_ALIASES_PATH, contract_version=CONTRACT_VERSION,
        doc_slug=args.doc, dry_run=args.dry_run, verbose=args.verbose)
    if args.dry_run:
        return
    write_json(output_path, {
        "metadata": {"step": STEP_NAME, "contract_version": CONTRACT_VERSION},
        "results": results,
    })
    write_status(step_dir, sum(1 for r in results if r["status"] == "written"))
    written = [r for r in results if r["status"] == "written"]
    print(f"Wrote target/glossary files for {len(written)} Plan edition(s); "
          f"{len(audit['fallback_metric_keys'])} fallback metric key(s)")


if __name__ == "__main__":
    main()
