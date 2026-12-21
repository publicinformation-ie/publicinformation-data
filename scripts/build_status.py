#!/usr/bin/env python3
"""Build public/status.json: per-dataset data age, refresh target, size,
pipeline state and error counts, for readers deciding what is overdue.

The file never says "overdue": it carries dates and `refresh_target_days` and
the reader works out the verdict. Only error counts are published, never
messages. Generation is local-only (step outputs are untracked, so CI cannot
rebuild it); CI instead verifies the committed file against public/ with --check.

`data_as_of` is when the pipeline last completed a regular step: always-run
change detectors (e.g. fingerprinting) are ignored, as they run without
refreshing any data. Steps with no pipeline-status.json fall back to the
modified time of their output.json.

Each dataset also has a `coverage` block (what the dataset covers, against what denominator, and how many
rows are held or withheld) and a `known_limitations` list. Coverage numbers come from named counters that
read committed files only, so `--check` can recompute them in CI. A number that cannot be computed is null
with a reason, never 0. For each dataset with errors, a sanitised summary (step, error type, count, nothing
else) is written to public/status-errors/<dataset>.json and linked from `errors.summary_url`.
Each summary entry carries its category (`fault`, `finding` or `review`); dataset
and summary error blocks publish `by_category` counts that always include all
three keys and sum to the total.

Usage:
  uv run python scripts/build_status.py          # write public/status.json and public/status-errors/
  uv run python scripts/build_status.py --check  # verify they match public/
  uv run python scripts/build_status.py --pipelines-root /path/to/checkout
      # read the untracked pipeline outputs from another checkout (for example from a git worktree)
"""
from __future__ import annotations

import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.pipeline_status import PipelineReport, build_report, load_config
from scripts.status_datasets import CoverageSpec, DatasetSpec, Measure, content_sha256, load_specs, record_stats, resolve_files
from src.lib.error_categories import CATEGORIES, category_for

SCHEMA_VERSION = 3
DATA_HOST = "https://data.publicinformation.ie/"
ERRORS_DIR = "public/status-errors"
STATUS_SCHEMA_PATH = "public/schemas/status.schema.json"
ERROR_TYPE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]{0,79}$")
SPECS_PATH = "scripts/status_datasets.yml"
STATUS_PATH = "public/status.json"
STATE_SEVERITY = {"up_to_date": 0, "needs_run": 1, "blocked": 2}
BY_STEP_LIMIT = 5


class StatusError(Exception):
    pass


Counter = tuple[int | None, str | None]  # (value, reason when the value is None)
HELD_BACK = "pipelines/minutes_pipeline/steps/export_motions/held_back.json"


def _read_csv(path: Path) -> list[dict[str, str]] | None:
    if not path.exists():
        return None
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _bodies(repo_root: Path) -> tuple[list[dict[str, str]] | None, str | None]:
    rows = _read_csv(repo_root / "public/latest/public-bodies/public-bodies.csv")
    return rows, None if rows is not None else "public/latest/public-bodies/public-bodies.csv is not available"


def counter_local_authorities(repo_root: Path) -> Counter:
    rows, why = _bodies(repo_root)
    return (None, why) if rows is None else (sum(1 for r in rows if r["type"] == "local_authority"), None)


def counter_foi_in_scope_bodies(repo_root: Path) -> Counter:
    rows, why = _bodies(repo_root)
    return (None, why) if rows is None else (sum(1 for r in rows if r["foi_scope"].endswith("#FullScope")), None)


def counter_motions_authorities(repo_root: Path) -> Counter:
    """Local authorities with at least one published motion."""
    rows, why = _bodies(repo_root)
    manifest_path = repo_root / "public/latest/motions/manifest.json"
    if not manifest_path.is_file():
        return None, why or "public/latest/motions/manifest.json is not available"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        files = manifest["files"]
        if not isinstance(files, list):
            raise TypeError("files is not a list")
        motion_bodies = set()
        for entry in files:
            if not isinstance(entry, dict):
                raise TypeError("files entry is not an object")
            if entry.get("kind") != "body":
                continue
            body = entry["public_body"]
            row_count = entry["row_count"]
            if (not isinstance(body, str)
                    or not isinstance(row_count, int)
                    or isinstance(row_count, bool)
                    or row_count < 0):
                raise TypeError("invalid body entry")
            if row_count:
                motion_bodies.add(body)
    except (OSError, ValueError, KeyError, TypeError):
        return None, "public/latest/motions/manifest.json cannot be read"
    if rows is None:
        return None, why
    authorities = {r["id"] for r in rows if r["type"] == "local_authority"}
    return len(motion_bodies & authorities), None


def counter_foi_bodies_with_disclosures(repo_root: Path) -> Counter:
    """In-scope bodies with at least one disclosure row in the per-body files. The ndjson rows carry the
    body name and an internal id but no URI, so a body is matched to its public-bodies record by exact name."""
    rows, why = _bodies(repo_root)
    files = sorted((repo_root / "public/latest/foi-disclosures/bodies").glob("*.ndjson"))
    if rows is None or not files:
        return None, why or "the per-body FOI disclosure files are not available"
    in_scope = {r["name"] for r in rows if r["foi_scope"].endswith("#FullScope")}
    seen: set[str] = set()
    for f in files:
        with f.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    seen.add(str(json.loads(line).get("name")))
                    break
    return len(seen & in_scope), None


def counter_motions_held_back(repo_root: Path) -> Counter:
    """Held bodies plus held source files in the committed hold list."""
    path = repo_root / HELD_BACK
    if not path.exists():
        return None, f"{HELD_BACK} is not available"
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
        return len(held.get("bodies", {})) + len(held.get("file_urls", {})), None
    except (ValueError, AttributeError):
        return None, f"{HELD_BACK} cannot be read"


COUNTERS = {
    "local_authorities": counter_local_authorities,
    "foi_in_scope_bodies": counter_foi_in_scope_bodies,
    "motions_authorities": counter_motions_authorities,
    "foi_bodies_with_disclosures": counter_foi_bodies_with_disclosures,
    "motions_held_back": counter_motions_held_back,
}


def _measure(repo_root: Path, m: Measure | None) -> tuple[int | None, str | None, str | None]:
    """(value, basis, null reason) for one coverage number."""
    if m is None:
        return None, None, None
    if m.zero_reason:
        return 0, m.zero_reason, None
    if m.null_reason:
        return None, None, m.null_reason
    if m.counter not in COUNTERS:
        raise StatusError(f"unknown coverage counter '{m.counter}'")
    value, why = COUNTERS[m.counter](repo_root)
    return value, m.unit, why


def coverage_entry(repo_root: Path, cov: CoverageSpec) -> dict:
    den, _, den_why = _measure(repo_root, cov.denominator)
    covered, _, cov_why = _measure(repo_root, cov.covered)
    held, held_basis, held_why = _measure(repo_root, cov.held)
    withheld, withheld_basis, withheld_why = _measure(repo_root, cov.withheld)
    return {
        "unit": cov.unit,
        "denominator": den,
        "denominator_source": cov.denominator_source,
        "covered": covered,
        "held": held,
        "held_basis": held_basis,
        "withheld": withheld,
        "withheld_basis": withheld_basis,
        "null_reason": cov.null_reason or den_why or cov_why,
        "held_null_reason": held_why,
        "withheld_null_reason": withheld_why,
    }


def _summarise_errors(reports: list[PipelineReport]) -> list[dict]:
    """Error counts by (step, error_type) from the local errors.json files. Only those two names and a
    count are kept: never a message, value, path or URL. An error type that is not a plain identifier is
    reported as 'Other' so a raw value can never reach the published file."""
    counts: dict[tuple[str, str], int] = {}
    for report in reports:
        for step in report.steps:
            if step.errors <= 0 or step.state == "upstream":
                continue
            data = _read_errors(step.output.parent / "errors.json")
            for rec in data:
                et = rec.get("error_type") if isinstance(rec, dict) else None
                et = et if isinstance(et, str) and ERROR_TYPE.match(et) else "Other"
                counts[(step.name, et)] = counts.get((step.name, et), 0) + 1
    return [{"step": st, "error_type": et, "category": category_for(et), "count": n}
            for (st, et), n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


def _category_totals(entries: list) -> dict[str, int]:
    """Counts by category for one summary, always with all three keys present."""
    counts = {category: 0 for category in CATEGORIES}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        category = entry.get("category")
        count = entry.get("count")
        if category in counts and isinstance(count, int) and not isinstance(count, bool):
            counts[category] += count
    return counts


def _read_errors(path: Path) -> list:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def _data_as_of(report: PipelineReport, as_of_step: str | None = None) -> str | None:
    """Completion time of `as_of_step` if the pipeline has it, else of its last
    regular step. Steps that write no pipeline-status.json (older pipelines)
    fall back to their output file's mtime, which is meaningful because
    generation runs where the pipelines do."""
    steps = [s for s in report.steps if s.state not in ("upstream", "always")]
    named = [s for s in steps if s.name == as_of_step]
    for step in reversed(named or steps):
        if step.completed_at:
            return step.completed_at
        if step.output.exists():
            return datetime.fromtimestamp(step.output.stat().st_mtime, timezone.utc).isoformat()
    return None


def _pipeline_entries(repo_root: Path, spec: DatasetSpec) -> list[tuple[PipelineReport, int | None, str]]:
    """`repo_root` here is where the pipelines and their untracked outputs live."""
    out = []
    for name in spec.pipelines:
        pipeline_dir = repo_root / "pipelines" / name
        report = build_report(repo_root, pipeline_dir)
        as_of = _data_as_of(report, spec.as_of_step)
        if as_of is None:
            raise StatusError(
                f"dataset '{spec.id}': pipeline '{name}' has no completed step on this machine; "
                "run it (mind the paid/compute step rules) or generate status on the machine that has its outputs"
            )
        out.append((report, load_config(pipeline_dir).get("refresh_target_days"), as_of))
    return out


def _dataset_entry(repo_root: Path, spec: DatasetSpec, now: datetime, pipelines_root: Path | None = None) -> tuple[dict, list[dict]]:
    """The status entry and its sanitised error summary (empty when the dataset has no errors)."""
    public = repo_root / "public"
    try:
        files = resolve_files(public, spec)
    except ValueError as exc:
        raise StatusError(str(exc)) from None
    reports = _pipeline_entries(pipelines_root or repo_root, spec)
    data_as_of = min((a for _, _, a in reports), key=datetime.fromisoformat, default=None)
    # Records cannot postdate the export that produced them: later dates are scraped typos.
    newest_cap = datetime.fromisoformat(data_as_of).date() if data_as_of else now.date()
    stats = record_stats(public, spec, today=newest_cap)
    entry: dict = {
        "id": spec.id,
        "title": spec.title,
        "page_url": spec.page_url,
        "pipelines": spec.pipelines,
        "refresh_target_days": None,
        "data_as_of": data_as_of,
        "newest_record_date": stats.newest_record_date,
        "record_count": stats.record_count,
        "body_count": stats.body_count,
        "pipeline_state": None,
        "errors": {"total": 0, "by_category": _category_totals([]), "by_step": []},
        "content_sha256": content_sha256(public, files),
        "file_count": len(files),
        "coverage": coverage_entry(repo_root, spec.coverage) if spec.coverage else None,
        "known_limitations": [{"title": t, "url": u} for t, u in spec.known_limitations],
    }
    if not reports:
        return entry, []
    by_step: dict[str, int] = {}
    for report, _, _ in reports:
        for step, count in report.top_error_steps:
            by_step[step] = by_step.get(step, 0) + count
    targets = [t for _, t, _ in reports if t is not None]
    total = sum(r.error_total for r, _, _ in reports)
    summary = _summarise_errors([r for r, _, _ in reports]) if total else []
    errors_entry = {
        "total": total,
        "by_category": _category_totals(summary),
        "by_step": [[s, c] for s, c in sorted(by_step.items(), key=lambda kv: (-kv[1], kv[0]))[:BY_STEP_LIMIT]],
    }
    if summary:
        errors_entry["summary_url"] = f"{DATA_HOST}status-errors/{spec.id}.json"
    entry.update(
        refresh_target_days=min(targets) if targets else None,
        pipeline_state=max((r.status for r, _, _ in reports), key=STATE_SEVERITY.__getitem__),
        errors=errors_entry,
    )
    return entry, summary


def build_status_with_summaries(repo_root: Path, now: datetime, pipelines_root: Path | None = None) -> tuple[dict, dict[str, list[dict]]]:
    specs = load_specs(repo_root / SPECS_PATH)
    entries, summaries = [], {}
    for spec in specs:
        entry, summary = _dataset_entry(repo_root, spec, now, pipelines_root)
        entries.append(entry)
        if summary:
            summaries[spec.id] = summary
    doc = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "datasets": entries,
    }
    return doc, summaries


def build_status(repo_root: Path, now: datetime, pipelines_root: Path | None = None) -> dict:
    return build_status_with_summaries(repo_root, now, pipelines_root)[0]


def write_status(repo_root: Path | None = None, now: datetime | None = None, pipelines_root: Path | None = None) -> Path:
    repo_root = repo_root or REPO_ROOT
    doc, summaries = build_status_with_summaries(repo_root, now or datetime.now(timezone.utc), pipelines_root)
    errors_dir = repo_root / ERRORS_DIR
    for stale in errors_dir.glob("*.json") if errors_dir.exists() else []:
        if stale.stem not in summaries:
            stale.unlink()
    for dataset_id, summary in summaries.items():
        errors_dir.mkdir(parents=True, exist_ok=True)
        body = {"dataset": dataset_id, "total": sum(e["count"] for e in summary),
                "by_category": _category_totals(summary), "errors": summary}
        (errors_dir / f"{dataset_id}.json").write_text(json.dumps(body, indent=2) + "\n")
    path = repo_root / STATUS_PATH
    path.write_text(json.dumps(doc, indent=2) + "\n")
    return path


def refresh_status() -> None:
    """Regenerate status.json after a transform. A failure only warns: the
    transform's own output must not be lost, and CI's --check catches a stale file."""
    try:
        print(f"Updated {write_status(REPO_ROOT).relative_to(REPO_ROOT)}")
    except StatusError as exc:
        print(f"WARNING: status.json not updated: {exc}", file=sys.stderr)


def verify_status(repo_root: Path) -> list[str]:
    """Mismatches between the committed status.json and the files in public/."""
    path = repo_root / STATUS_PATH
    if not path.exists():
        return [f"{STATUS_PATH} does not exist"]
    published = {d["id"]: d for d in json.loads(path.read_text())["datasets"]}
    public = repo_root / "public"
    problems: list[str] = []
    specs = load_specs(repo_root / SPECS_PATH)
    for spec in specs:
        entry = published.get(spec.id)
        if entry is None:
            problems.append(f"{spec.id}: missing from status.json")
            continue
        try:
            files = resolve_files(public, spec)
        except ValueError as exc:
            problems.append(str(exc))
            continue
        if entry["file_count"] != len(files):
            problems.append(f"{spec.id}: file_count {entry['file_count']} != {len(files)} on disk")
        elif entry["content_sha256"] != content_sha256(public, files):
            problems.append(f"{spec.id}: files changed since status.json was generated")
        problems += _verify_extras(repo_root, spec, entry)
    for extra in sorted(set(published) - {s.id for s in specs}):
        problems.append(f"{extra}: in status.json but not in {SPECS_PATH}")
    doc_version = json.loads(path.read_text()).get("schema_version")
    if doc_version != SCHEMA_VERSION:
        problems.append(f"schema_version is {doc_version}, expected {SCHEMA_VERSION}")
    errors_dir = repo_root / ERRORS_DIR
    for f in sorted(errors_dir.glob("*.json")) if errors_dir.exists() else []:
        if f.stem not in published or not published[f.stem].get("errors", {}).get("total"):
            problems.append(f"{ERRORS_DIR}/{f.name}: no dataset with errors in status.json")
    return problems


def _verify_extras(repo_root: Path, spec: DatasetSpec, entry: dict) -> list[str]:
    """Coverage, known limitations and error-summary checks that need only committed files."""
    out: list[str] = []
    if spec.coverage is not None and entry.get("coverage") != coverage_entry(repo_root, spec.coverage):
        out.append(f"{spec.id}: coverage differs from what the committed files give; regenerate status.json")
    if entry.get("known_limitations") != [{"title": t, "url": u} for t, u in spec.known_limitations]:
        out.append(f"{spec.id}: known_limitations differ from {SPECS_PATH}")
    for _, url in spec.known_limitations:
        if url.startswith(DATA_HOST) and not (repo_root / "public" / url[len(DATA_HOST):]).is_file():
            out.append(f"{spec.id}: known_limitations URL {url} has no file in public/")
    errors = entry.get("errors", {})
    summary_url = errors.get("summary_url")
    summary_path = repo_root / ERRORS_DIR / f"{spec.id}.json"
    expected_categories = set(CATEGORIES)
    by_category = errors.get("by_category")
    if not isinstance(by_category, dict) or set(by_category) != expected_categories:
        out.append(f"{spec.id}: errors.by_category must have exactly the categories {', '.join(CATEGORIES)}")
        by_category = None
    elif any(not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in by_category.values()):
        out.append(f"{spec.id}: errors.by_category counts must be non-negative integers")
    elif sum(by_category.values()) != errors.get("total"):
        out.append(f"{spec.id}: error category counts do not sum to errors.total {errors.get('total')}")
    if not errors.get("total"):
        if summary_url or summary_path.exists():
            out.append(f"{spec.id}: no errors, but an error summary is published")
        return out
    if summary_url != f"{DATA_HOST}status-errors/{spec.id}.json" or not summary_path.exists():
        out.append(f"{spec.id}: errors.summary_url is missing or its file does not exist")
        return out
    summary = json.loads(summary_path.read_text())
    allowed_summary_keys = {"dataset", "total", "by_category", "errors"}
    unexpected_keys = sorted(set(summary) - allowed_summary_keys)
    if unexpected_keys:
        out.append(f"{spec.id}: error summary has unexpected top-level key(s) {unexpected_keys}")
    by_step: dict[str, int] = {}
    entry_categories = {category: 0 for category in CATEGORIES}
    for e in summary.get("errors", []):
        if set(e) != {"step", "error_type", "count", "category"}:
            out.append(f"{spec.id}: error summary has fields other than step, error_type, count and category")
            break
        if e["category"] not in expected_categories:
            out.append(f"{spec.id}: error summary has unknown category {e['category']!r}")
            break
        by_step[e["step"]] = by_step.get(e["step"], 0) + e["count"]
        entry_categories[e["category"]] += e["count"]
    if sum(by_step.values()) != errors["total"] or summary.get("total") != errors["total"]:
        out.append(f"{spec.id}: error summary total does not match errors.total {errors['total']}")
    summary_categories = summary.get("by_category")
    if not isinstance(summary_categories, dict) or set(summary_categories) != expected_categories:
        out.append(f"{spec.id}: error summary by_category must have exactly the categories {', '.join(CATEGORIES)}")
    elif any(not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in summary_categories.values()):
        out.append(f"{spec.id}: error summary by_category counts must be non-negative integers")
    else:
        if sum(summary_categories.values()) != errors["total"]:
            out.append(f"{spec.id}: error summary category counts do not sum to errors.total {errors['total']}")
        if summary_categories != entry_categories:
            out.append(f"{spec.id}: error summary by_category does not match its entries")
        if by_category is not None and by_category != summary_categories:
            out.append(f"{spec.id}: errors.by_category does not match the error summary")
    for step, count in errors.get("by_step", []):
        if by_step.get(step) != count:
            out.append(f"{spec.id}: error summary for step {step} does not match errors.by_step")
    return out


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    pipelines_root = Path(args[args.index("--pipelines-root") + 1]).resolve() if "--pipelines-root" in args else None
    try:
        if "--check" in args:
            problems = verify_status(REPO_ROOT)
            for p in problems:
                print(p, file=sys.stderr)
            return 1 if problems else 0
        print(write_status(REPO_ROOT, pipelines_root=pipelines_root))
        return 0
    except StatusError as exc:
        print(f"status.json not written: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
