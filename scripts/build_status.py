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

Usage:
  uv run python scripts/build_status.py          # write public/status.json
  uv run python scripts/build_status.py --check  # verify it matches public/
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.pipeline_status import PipelineReport, build_report, load_config
from scripts.status_datasets import DatasetSpec, content_sha256, load_specs, record_stats, resolve_files

SCHEMA_VERSION = 1
SPECS_PATH = "scripts/status_datasets.yml"
STATUS_PATH = "public/status.json"
STATE_SEVERITY = {"up_to_date": 0, "needs_run": 1, "blocked": 2}
BY_STEP_LIMIT = 5


class StatusError(Exception):
    pass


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


def _dataset_entry(repo_root: Path, spec: DatasetSpec, now: datetime) -> dict:
    public = repo_root / "public"
    files = resolve_files(public, spec)
    reports = _pipeline_entries(repo_root, spec)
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
        "errors": {"total": 0, "by_step": []},
        "content_sha256": content_sha256(public, files),
        "file_count": len(files),
    }
    if not reports:
        return entry
    by_step: dict[str, int] = {}
    for report, _, _ in reports:
        for step, count in report.top_error_steps:
            by_step[step] = by_step.get(step, 0) + count
    targets = [t for _, t, _ in reports if t is not None]
    entry.update(
        refresh_target_days=min(targets) if targets else None,
        pipeline_state=max((r.status for r, _, _ in reports), key=STATE_SEVERITY.__getitem__),
        errors={
            "total": sum(r.error_total for r, _, _ in reports),
            "by_step": [[s, c] for s, c in sorted(by_step.items(), key=lambda kv: (-kv[1], kv[0]))[:BY_STEP_LIMIT]],
        },
    )
    return entry


def build_status(repo_root: Path, now: datetime) -> dict:
    specs = load_specs(repo_root / SPECS_PATH)
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "datasets": [_dataset_entry(repo_root, spec, now) for spec in specs],
    }


def write_status(repo_root: Path | None = None, now: datetime | None = None) -> Path:
    repo_root = repo_root or REPO_ROOT
    doc = build_status(repo_root, now or datetime.now(timezone.utc))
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
        files = resolve_files(public, spec)
        if entry["file_count"] != len(files):
            problems.append(f"{spec.id}: file_count {entry['file_count']} != {len(files)} on disk")
        elif entry["content_sha256"] != content_sha256(public, files):
            problems.append(f"{spec.id}: files changed since status.json was generated")
    for extra in sorted(set(published) - {s.id for s in specs}):
        problems.append(f"{extra}: in status.json but not in {SPECS_PATH}")
    return problems


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    try:
        if "--check" in args:
            problems = verify_status(REPO_ROOT)
            for p in problems:
                print(p, file=sys.stderr)
            return 1 if problems else 0
        print(write_status(REPO_ROOT))
        return 0
    except StatusError as exc:
        print(f"status.json not written: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
