#!/usr/bin/env python3
"""Step: build_action_files. Writes one `actions.json` per published action-source
document, from the actions pipeline output.

The actions pipeline resolves identity, status and deadlines across documents. This
step turns that result into one file per document that `publish_bundles` packs.
It never rewrites an upstream step file: it reads the actions pipeline and the
section structure, and writes only `<doc_slug>/actions.json` and `output.json` here.

Ordering. The actions pipeline reads `extract_actions/output.json` of this
pipeline, and this step reads the actions pipeline. So the run has three parts:
the document pipeline up to `extract_actions`, then the actions pipeline, then the
document pipeline from `convert_pdfs` on. See README.md.

The step refuses to run when the actions pipeline did not read the current
`extract_actions/output.json` (sha256 mismatch). It lists itself in `always_run`,
because the actions pipeline is an input outside this pipeline's step tree.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from documents import is_action_source, load_documents, slug_edition_year
from lib.cli_utils import add_doc_arg
from lib.file_utils import (append_errors, read_json, retained_errors, write_json,
                            write_status)
from steps.build_action_files.placement import place_row
from steps.publish_bundles.process import CONTRACT_VERSION

STEP_NAME = "build_action_files"
STEP_DIR = Path(__file__).parent
ACTIONS_PIPELINE = "actions_pipeline"
RESOLVED_REL = Path("steps") / "resolve_action_identity" / "output.json"
STATED_REL = Path("steps") / "extract_stated_deadlines" / "output.json"
RELATIONSHIPS_REL = Path("steps") / "extract_relationships" / "output.json"
LINEAGE_FAMILY = "lineage"


class StaleActionsPipeline(Exception):
    """The actions pipeline output does not match this pipeline's extract_actions."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_fresh(resolved: dict, extract_actions_path: Path) -> None:
    """Raise unless the actions pipeline read the current extract_actions output."""
    recorded = (resolved.get("metadata") or {}).get("extract_actions_sha256")
    if not Path(extract_actions_path).is_file():
        raise StaleActionsPipeline(
            f"{extract_actions_path} does not exist. Run the document pipeline "
            "up to extract_actions, then the actions pipeline.")
    if recorded != _sha256(extract_actions_path):
        raise StaleActionsPipeline(
            "the actions pipeline did not read the current extract_actions output "
            "(sha256 mismatch). Run the actions pipeline first.")


def _due(start, end, precision):
    if not precision:
        return None
    return {"start": start, "end": end, "precision": precision}


def _text_or_none(value):
    value = (value or "").strip() if isinstance(value, str) else value
    return value or None


def load_sections(assemble_dir: Path, record: dict) -> list:
    """The bundle sections of one document with their Markdown text."""
    sections = []
    for chapter in record.get("chapters") or []:
        for section in chapter.get("sections") or []:
            path = Path(assemble_dir) / section["file"]
            text = path.read_text(encoding="utf-8") if path.is_file() else ""
            sections.append({"chapter": chapter["slug"], "section": section["slug"],
                             "source_pages": section["source_pages"], "text": text})
    return sections


def _status_index(observations: list) -> dict:
    """action_id -> its latest observation (latest `as_of`, then report slug)."""
    latest = {}
    for o in observations:
        key = (o.get("as_of") or "", o.get("report_slug") or "")
        current = latest.get(o["action_id"])
        if current is None or key > current[0]:
            latest[o["action_id"]] = (key, o)
    return {k: v[1] for k, v in latest.items()}


def _stated_index(stated: list) -> dict:
    """action_id -> its latest stated deadline from a progress report."""
    latest = {}
    for s in stated:
        key = (s.get("as_of") or "", s.get("report_slug") or "")
        current = latest.get(s["action_id"])
        if current is None or key > current[0]:
            latest[s["action_id"]] = (key, s)
    return {k: _due(v[1].get("stated_deadline_start"), v[1].get("stated_deadline_end"),
                    v[1].get("stated_deadline_precision")) for k, v in latest.items()}


def _reprint_index(reprints: list, actions_by_id: dict) -> dict:
    """action_id -> the latest reprint due date that differs from the original."""
    best = {}
    for r in reprints:
        action = actions_by_id.get(r["action_id"])
        if not action:
            continue
        if (r.get("stated_due_start") == action.get("original_deadline_start")
                and r.get("stated_due_end") == action.get("original_deadline_end")):
            continue
        due = _due(r.get("stated_due_start"), r.get("stated_due_end"),
                   r.get("stated_due_precision"))
        if due is None:
            continue
        key = slug_edition_year(r["source_slug"]) or 0
        current = best.get(r["action_id"])
        if current is None or key > current[0]:
            best[r["action_id"]] = (key, due)
    return {k: v[1] for k, v in best.items()}


def _replaces_index(relationships: list) -> dict:
    """action_id -> sorted action ids with a curated lineage edge to it."""
    found = {}
    for r in relationships:
        if r.get("method") == "curated" and r.get("family") == LINEAGE_FAMILY \
                and r.get("to_action_id"):
            found.setdefault(r["to_action_id"], set()).add(r["from_action_id"])
    return {k: sorted(v) for k, v in found.items()}


class ActionContext:
    """Lookups over the actions pipeline output, shared by every document."""

    def __init__(self, resolved: dict, stated: list, relationships: list):
        self.actions = resolved["actions"]
        self.by_id = {a["action_id"]: a for a in self.actions}
        self.own_rows = {}
        for a in self.actions:
            self.own_rows.setdefault(a["plan_slug"], []).append(a)
        self.joined_rows = {}
        for j in resolved.get("joined_rows") or []:
            self.joined_rows.setdefault(j["source_slug"], []).append(j)
        self.status = _status_index(resolved["observations"])
        self.stated = _stated_index(stated)
        self.reprints = _reprint_index(resolved.get("reprints") or [], self.by_id)
        self.replaces = _replaces_index(relationships)

    def doc_slugs(self) -> set:
        return set(self.own_rows) | set(self.joined_rows)


def _action_entry(row: dict, action: dict, ctx: ActionContext, joined: bool) -> dict:
    """One `actions.json` row. A joined row takes its text, printed reference and
    page from the plan, and everything else from the annex action it joins."""
    action_id = action["action_id"]
    observation = ctx.status.get(action_id)
    original = _due(action.get("original_deadline_start"), action.get("original_deadline_end"),
                    action.get("original_deadline_precision"))
    stated = ctx.stated.get(action_id) or ctx.reprints.get(action_id)
    return {
        "id": row["action_number"],
        "id_printed": row.get("action_reference_printed") or row["action_number"],
        "id_variants": list(row.get("id_variants") or action.get("id_variants") or []),
        "action_id": action_id,
        "text": row["action_text_clean"],
        "lead_body": _text_or_none(action.get("lead")),
        "support": _text_or_none(action.get("support")),
        "timeline": _text_or_none(action.get("original_timeline_raw")),
        "chapter_slug": None,
        "section_slug": None,
        "source_page": row.get("source_page"),
        "in_annex": action.get("in_annex"),
        "in_annex_source": action.get("in_annex_source"),
        "sector": action.get("sector"),
        "original_due": original,
        "stated_due": stated,
        "due_raw": _text_or_none(action.get("original_deadline_raw")),
        "recurring": bool(action.get("recurring")),
        "status": observation.get("status") if observation else None,
        "status_as_of": observation.get("as_of") if observation else None,
        "status_source_doc": observation.get("report_slug") if observation else None,
        "replaces": ctx.replaces.get(action_id, []),
    }


def _sort_key(item):
    entry, ref = item
    page = entry["source_page"]
    return (page is None, page or 0, ref or "", entry["action_id"])


def build_document(doc_slug: str, ctx: ActionContext, sections: list) -> tuple:
    """(actions.json content, placement errors) for one document."""
    items = []
    for a in ctx.own_rows.get(doc_slug, []):
        items.append((_action_entry(a, a, ctx, joined=False), a.get("source_ref"), False))
    for j in ctx.joined_rows.get(doc_slug, []):
        annex_action = ctx.by_id[j["action_id"]]
        items.append((_action_entry(j, annex_action, ctx, joined=True),
                      j.get("source_ref"), True))
    items.sort(key=lambda t: _sort_key((t[0], t[1])))

    errors = []
    actions = []
    for entry, _ref, joined in items:
        references = [entry["id_printed"], entry["id"], *entry["id_variants"]]
        placement = place_row(entry["source_page"], references, sections)
        entry["chapter_slug"] = placement.chapter_slug
        entry["section_slug"] = placement.section_slug
        if placement.error_type:
            errors.append({"error_type": placement.error_type,
                           "error_message": placement.message,
                           "context": {"doc_slug": doc_slug, "action_id": entry["action_id"],
                                       "source_page": entry["source_page"],
                                       "joined": joined}})
        actions.append(entry)
    return {"doc_slug": doc_slug, "contract_version": CONTRACT_VERSION,
            "actions": actions}, errors


def render(content: dict) -> bytes:
    return (json.dumps(content, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def select_documents(records: list, fetched_by_doc: dict, source_slugs: set,
                     ctx: ActionContext, doc_slug=None) -> tuple:
    """(slugs to build, {slug: reason it is skipped}). A document gets a file only when
    it is an action source, has rows, is publishable and is not held."""
    build, skipped = [], {}
    for record in records:
        slug = record["doc_slug"]
        if doc_slug and slug != doc_slug:
            continue
        if slug not in source_slugs:
            continue
        if slug not in ctx.doc_slugs():
            skipped[slug] = "no_actions"
        elif (fetched_by_doc.get(slug) or {}).get("hold"):
            skipped[slug] = "held"
        elif not record.get("publishable"):
            skipped[slug] = "not_publishable"
        else:
            build.append(slug)
    return build, skipped


def process(records, fetched_by_doc, source_slugs, ctx, assemble_dir, step_dir,
            doc_slug=None, dry_run=False, verbose=False, force=False) -> list:
    step_dir = Path(step_dir)
    errors_path = step_dir / "errors.json"
    previous_errors = read_json(errors_path) if errors_path.exists() else []
    input_keys = {r["doc_slug"] for r in records}
    build, skipped = select_documents(records, fetched_by_doc, source_slugs, ctx, doc_slug)
    eligible = set()
    for record in records:
        slug = record["doc_slug"]
        if slug not in source_slugs or slug not in ctx.doc_slugs():
            continue
        if (fetched_by_doc.get(slug) or {}).get("hold") or not record.get("publishable"):
            continue
        eligible.add(slug)
    if force and doc_slug is None:
        processed_keys = input_keys
    else:
        processed_keys = (input_keys - eligible) | set(build)
    by_slug = {r["doc_slug"]: r for r in records}
    results, errors = [], []
    for slug in sorted(build):
        sections = load_sections(assemble_dir, by_slug[slug])
        content, doc_errors = build_document(slug, ctx, sections)
        errors.extend(doc_errors)
        actions = content["actions"]
        results.append({
            "doc_slug": slug, "status": "written", "action_count": len(actions),
            "joined_count": sum(1 for a in actions
                                if a["action_id"].split("#")[0] != slug),
            "unplaced_count": sum(1 for a in actions if a["chapter_slug"] is None),
        })
        if verbose or dry_run:
            print(f"  {slug}: {len(actions)} row(s), "
                  f"{results[-1]['unplaced_count']} unplaced")
        if not dry_run:
            out = step_dir / slug
            out.mkdir(parents=True, exist_ok=True)
            (out / "actions.json").write_bytes(render(content))
    for slug in sorted(skipped):
        results.append({"doc_slug": slug, "status": "skipped", "reason": skipped[slug]})
        stale = step_dir / slug / "actions.json"
        if not dry_run and stale.is_file():
            stale.unlink()
    if not dry_run:
        write_json(errors_path,
                   retained_errors(previous_errors, input_keys, processed_keys))
        append_errors(step_dir, errors)
    return results, errors


def main():
    parser = argparse.ArgumentParser(
        description="Write actions.json for each published action-source document")
    parser.add_argument("--input", required=True, help="Path to assemble_html/output.json")
    parser.add_argument("--output", default=None, help="Path to write output.json")
    parser.add_argument("--force", action="store_true",
                        help="Accepted for the runner; the step always rebuilds")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--dry-run", action="store_true",
                        help="List the documents and row counts, write nothing")
    add_doc_arg(parser)
    args = parser.parse_args()

    step_dir = STEP_DIR
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    input_path = Path(args.input)
    steps_dir = input_path.resolve().parent.parent
    assemble_dir = steps_dir / "assemble_sections"
    pipelines_root = step_dir.parents[2]
    actions_dir = pipelines_root / ACTIONS_PIPELINE

    resolved_path = actions_dir / RESOLVED_REL
    if not resolved_path.is_file():
        print(f"ERROR: {resolved_path} does not exist. Run the actions pipeline first.",
              file=sys.stderr)
        sys.exit(1)
    resolved = read_json(resolved_path)
    try:
        check_fresh(resolved, steps_dir / "extract_actions" / "output.json")
    except StaleActionsPipeline as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
    stated = read_json(actions_dir / STATED_REL)["stated_deadlines"]
    relationships = read_json(actions_dir / RELATIONSHIPS_REL)["relationships"]
    ctx = ActionContext(resolved, stated, relationships)

    records = read_json(input_path).get("results", [])
    fetched = {r["doc_slug"]: r for r in read_json(steps_dir / "fetch_pdfs" / "output.json")
               .get("results", []) if "doc_slug" in r}
    sections_by_doc = {r["doc_slug"]: r for r in
                       read_json(assemble_dir / "output.json").get("results", [])}
    # The sections record carries `chapters`; the assemble_html record does not.
    merged = [{**sections_by_doc.get(r["doc_slug"], {}), **r} for r in records]
    source_slugs = {d["doc_slug"] for d in load_documents() if is_action_source(d)}

    results, errors = process(merged, fetched, source_slugs, ctx, assemble_dir, step_dir,
                              doc_slug=args.doc, dry_run=args.dry_run, verbose=args.verbose,
                              force=args.force)
    if args.dry_run:
        return
    write_json(output_path, {"metadata": {
        "step": STEP_NAME,
        "extract_actions_sha256": resolved["metadata"]["extract_actions_sha256"],
    }, "results": results})
    written = [r for r in results if r["status"] == "written"]
    write_status(step_dir, len(written))
    print(f"Wrote actions.json for {len(written)} document(s); "
          f"{len(errors)} row(s) not placed in a section")


if __name__ == "__main__":
    main()
