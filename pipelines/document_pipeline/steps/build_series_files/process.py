#!/usr/bin/env python3
"""Step: build_series_files — write crosswalk.json, changelog.json and
action-register.json for the published Climate Action Plan series.

Runs after `build_action_files` and `extract_targets_glossary`, before
`publish_bundles`. For each curated crosswalk in `plan_crosswalks.yml` it
writes `crosswalk.json` and `changelog.json` for the newer edition, and for the
newest edition of each series it writes `action-register.json` (a derived view
of the actions release built from the actions pipeline output). `publish_bundles`
packs these files into the comparable bundle and publishes loose copies with
the same bytes.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from documents import load_documents, slug_edition_year
from lib.action_dataset import DATASET_VERSION, attach_placement
from lib.cli_utils import add_doc_arg
from lib.file_utils import read_json, write_json, write_status
from plan_crosswalks import PLAN_CROSSWALKS_PATH, load_plan_crosswalks
from steps.assemble_html.cut import html_text
from steps.build_series_files.builders import (
    build_changelog,
    build_crosswalk,
    build_register,
    render_json,
)
from steps.publish_bundles.process import CONTRACT_VERSION

STEP_NAME = "build_series_files"
STEP_DIR = Path(__file__).parent
ACTIONS_PIPELINE = "actions_pipeline"
ACTIONS_STEP = "build_action_files"
TARGETS_STEP = "extract_targets_glossary"
SERIES_FILES = ("crosswalk.json", "changelog.json", "action-register.json")
RESOLVED_REL = Path("steps") / "resolve_action_identity" / "output.json"
STATED_REL = Path("steps") / "extract_stated_deadlines" / "output.json"
RELATIONSHIPS_REL = Path("steps") / "extract_relationships" / "output.json"


class SeriesBuildError(Exception):
    """The series files could not be built (for example a status date tie)."""


def _index_records(path: Path) -> dict:
    if not Path(path).is_file():
        return {}
    data = read_json(path).get("results", [])
    return {r["doc_slug"]: r for r in data if "doc_slug" in r}


def _load_actions_json(steps_dir: Path) -> dict:
    found = {}
    root = Path(steps_dir) / ACTIONS_STEP
    if not root.is_dir():
        return found
    for path in sorted(root.glob("*/actions.json")):
        content = read_json(path)
        slug = content.get("doc_slug") or path.parent.name
        found[slug] = content
    return found


def _load_optional_json(steps_dir: Path, slugs, filename: str) -> dict:
    found = {}
    root = Path(steps_dir) / TARGETS_STEP
    for slug in slugs:
        path = root / slug / filename
        if path.is_file():
            found[slug] = read_json(path)
    return found


def _meta_for(slug: str, public_documents_path, assemble_sections_by_doc) -> dict:
    meta_path = Path(public_documents_path) / slug / "meta.json"
    if meta_path.is_file():
        return read_json(meta_path)
    record = assemble_sections_by_doc.get(slug) or {}
    return {"doc_slug": slug, "chapters": [
        {"slug": c.get("slug"), "title": c.get("title")}
        for c in record.get("chapters") or []]}


def _report_texts(records, documents, assemble_dir: Path) -> dict:
    """report_slug -> plain text of its published sections, for CAP progress reports."""
    by_slug = {r["doc_slug"]: r for r in records}
    texts = {}
    for doc in documents:
        slug = doc["doc_slug"]
        if (doc.get("policy_id") != "climate-action-plan"
                or doc.get("role") != "report"):
            continue
        record = by_slug.get(slug)
        if not record:
            continue
        root = Path(assemble_dir) / record.get("bundle_dir", "")
        parts = []
        for section in sorted(record.get("sections") or [],
                              key=lambda s: s.get("file") or ""):
            rel = section.get("file")
            if not rel:
                continue
            path = root / rel
            if path.is_file():
                parts.append(html_text(path.read_text(encoding="utf-8")))
        texts[slug] = "\n".join(parts)
    return texts


def load_report_texts(repo_root: Path, documents) -> dict:
    """report_slug -> section text from the assembled HTML step, if present."""
    assemble_dir = (Path(repo_root) / "pipelines" / "document_pipeline"
                    / "steps" / "assemble_html")
    index = assemble_dir / "output.json"
    if not index.is_file():
        return {}
    records = read_json(index).get("results", [])
    return _report_texts(records, documents, assemble_dir)


def process(records, fetched_by_doc, documents, crosswalks, *, resolved, stated,
            relationships, reviews, action_files, targets_by_doc, glossaries_by_doc,
            term_aliases_by_doc, meta_by_doc, report_texts, step_dir,
            contract_version=CONTRACT_VERSION, dataset_version=DATASET_VERSION,
            doc_slug=None, dry_run=False, verbose=False) -> list[dict]:
    step_dir = Path(step_dir)
    by_slug = {r["doc_slug"]: r for r in records}

    def buildable(slug):
        record = by_slug.get(slug)
        if record is None:
            return False, "no_record"
        if (fetched_by_doc.get(slug) or {}).get("hold"):
            return False, "held"
        if not record.get("publishable", True):
            return False, "not_publishable"
        return True, None

    entries = list((crosswalks or {}).get("crosswalks") or [])
    placed_actions = attach_placement(resolved.get("actions") or [], action_files or {})
    action_records = {a["action_id"]: a for a in resolved.get("actions") or []}
    reprints = resolved.get("reprints") or []
    stated_records = (stated or {}).get("stated_deadlines") or []
    rel_list = (relationships or {}).get("relationships") or []
    observed = (resolved.get("observations") or [])
    docs_by_slug = {d["doc_slug"]: d for d in documents}
    all_slugs = sorted({e["from_doc"] for e in entries}
                       | {e["to_doc"] for e in entries})

    results = {}
    planned_files = {}

    def scope_ok(slug):
        return doc_slug is None or doc_slug == slug

    def write(slug, name, data):
        if dry_run:
            return
        out = step_dir / slug
        out.mkdir(parents=True, exist_ok=True)
        (out / name).write_bytes(render_json(data))
        planned_files.setdefault(slug, set()).add(name)

    # Crosswalk + changelog for each pair's newer edition.
    for entry in entries:
        target = entry["to_doc"]
        if not scope_ok(target):
            continue
        ok, reason = buildable(target)
        if not ok:
            results[target] = {"doc_slug": target, "status": "skipped", "reason": reason}
            continue
        meta = meta_by_doc or {}
        crosswalk_content = build_crosswalk(entry, meta, contract_version)
        changelog_content = build_changelog(
            from_doc=entry["from_doc"], to_doc=target,
            contract_version=contract_version, crosswalk_entry=crosswalk_content,
            actions_by_doc=action_files, targets_by_doc=targets_by_doc,
            glossaries_by_doc=glossaries_by_doc,
            term_aliases=(term_aliases_by_doc or {}).get(target),
            relationships=rel_list, reprints=reprints,
            action_records=action_records)
        write(target, "crosswalk.json", crosswalk_content)
        write(target, "changelog.json", changelog_content)
        results.setdefault(target, {"doc_slug": target, "status": "written"})
        results[target].setdefault("files", [])
        for name in ("crosswalk.json", "changelog.json"):
            if name not in results[target]["files"]:
                results[target]["files"].append(name)
        if verbose or dry_run:
            print(f"  {target}: crosswalk {len(crosswalk_content['mappings'])} mapping(s), "
                  f"changelog {len(changelog_content['entries'])} entry/entries")

    # Register for each newest edition (a to_doc with no newer crosswalk entry).
    from_docs = {e["from_doc"] for e in entries}
    to_docs = {e["to_doc"] for e in entries}
    newest_docs = sorted(to_docs - from_docs)
    for newest in newest_docs:
        if not scope_ok(newest):
            continue
        ok, reason = buildable(newest)
        if not ok:
            results.setdefault(newest, {"doc_slug": newest, "status": "skipped",
                                        "reason": reason})
            continue
        doc = docs_by_slug.get(newest) or {}
        try:
            register = build_register(
                actions=placed_actions, observations=observed,
                relationships=rel_list, documents=documents, newest_doc=newest,
                contract_version=contract_version, dataset_version=dataset_version,
                plan_action_files=action_files,
                reviewed_without_successor=reviews, report_texts=report_texts,
                stated_records=stated_records, reprints=reprints)
        except ValueError as err:
            raise SeriesBuildError(str(err)) from err
        write(newest, "action-register.json", register)
        results.setdefault(newest, {"doc_slug": newest, "status": "written"})
        results[newest].setdefault("files", [])
        if "action-register.json" not in results[newest]["files"]:
            results[newest]["files"].append("action-register.json")
        results[newest]["action_count"] = len(register["actions"])
        results[newest]["counts"] = register["counts"]
        if verbose or dry_run:
            print(f"  {newest}: register {len(register['actions'])} action(s), "
                  f"counts {register['counts']}, unmatched {len(register['unmatched_ids'])}")

    if not dry_run:
        # Remove stale files/directories from earlier runs not in this plan.
        planned_slugs = set(planned_files)
        if step_dir.is_dir():
            for child in sorted(step_dir.iterdir()):
                if not child.is_dir() or child.name in ("__pycache__",):
                    continue
                if child.name not in planned_slugs:
                    for name in SERIES_FILES:
                        path = child / name
                        if path.exists():
                            path.unlink()
                    try:
                        child.rmdir()
                    except OSError:
                        pass
                else:
                    for name in SERIES_FILES:
                        if name not in planned_files[child.name]:
                            path = child / name
                            if path.exists():
                                path.unlink()
    for slug, r in list(results.items()):
        if r.get("files"):
            r["files"] = sorted(r["files"])
    return sorted(results.values(), key=lambda r: r["doc_slug"])


def _load_actions_pipeline(pipelines_root: Path) -> tuple[dict, dict, dict, list]:
    actions_dir = pipelines_root / ACTIONS_PIPELINE
    resolved = read_json(actions_dir / RESOLVED_REL)
    stated = read_json(actions_dir / STATED_REL)
    relationships = read_json(actions_dir / RELATIONSHIPS_REL)
    reviews = []
    rel_file = actions_dir / "action_relationships.yml"
    if rel_file.is_file():
        actions_pipeline_dir = str(actions_dir)
        if actions_pipeline_dir not in sys.path:
            sys.path.insert(0, actions_pipeline_dir)
        from relationships import load_relationship_file
        from steps.extract_relationships.process import candidate_pairs
        loaded = load_relationship_file(
            rel_file, {a["action_id"] for a in resolved.get("actions") or []},
            candidates=candidate_pairs(resolved.get("observations") or []))
        reviews = loaded["reviewed_without_successor"]
    return resolved, stated, relationships, reviews


def main():
    parser = argparse.ArgumentParser(
        description="Write crosswalk.json, changelog.json and action-register.json")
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
    pipelines_root = step_dir.parents[2]
    repo_root = step_dir.parents[3]
    public_documents = repo_root / "public" / "documents"

    records = read_json(input_path).get("results", [])
    fetched = _index_records(steps_dir / "fetch_pdfs" / "output.json")
    documents = load_documents()
    crosswalks = load_plan_crosswalks(
        PLAN_CROSSWALKS_PATH, documents=documents,
        public_documents_path=public_documents)
    try:
        resolved, stated, relationships, reviews = _load_actions_pipeline(pipelines_root)
    except FileNotFoundError as err:
        print(f"ERROR: {err} does not exist. Run the actions pipeline first.", file=sys.stderr)
        sys.exit(1)
    action_files = _load_actions_json(steps_dir)
    slugs = sorted({e["from_doc"] for e in crosswalks["crosswalks"]}
                   | {e["to_doc"] for e in crosswalks["crosswalks"]})
    targets_by_doc = _load_optional_json(steps_dir, slugs, "targets.json")
    glossaries_by_doc = _load_optional_json(steps_dir, slugs, "glossary.json")
    term_aliases_by_doc = _load_optional_json(steps_dir, slugs, "term-aliases.json")
    assemble_sections = _index_records(steps_dir / "assemble_sections" / "output.json")
    meta_by_doc = {slug: _meta_for(slug, public_documents, assemble_sections)
                   for slug in slugs}
    report_texts = _report_texts(records, documents, assemble_dir)

    try:
        results = process(
            records, fetched, documents, crosswalks,
            resolved=resolved, stated=stated, relationships=relationships,
            reviews=reviews, action_files=action_files,
            targets_by_doc=targets_by_doc, glossaries_by_doc=glossaries_by_doc,
            term_aliases_by_doc=term_aliases_by_doc, meta_by_doc=meta_by_doc,
            report_texts=report_texts, step_dir=step_dir,
            contract_version=CONTRACT_VERSION, dataset_version=DATASET_VERSION,
            doc_slug=args.doc, dry_run=args.dry_run, verbose=args.verbose)
    except SeriesBuildError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        sys.exit(1)
    if args.dry_run:
        return
    write_json(output_path, {
        "metadata": {"step": STEP_NAME, "contract_version": CONTRACT_VERSION},
        "results": results,
    })
    write_status(step_dir, sum(1 for r in results if r["status"] == "written"))
    written = [r for r in results if r["status"] == "written"]
    print(f"Wrote series files for {len(written)} document(s)")


if __name__ == "__main__":
    main()
