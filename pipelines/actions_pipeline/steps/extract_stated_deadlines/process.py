#!/usr/bin/env python3
"""Step: extract_stated_deadlines — delivery targets stated in progress updates.

Reads `resolve_action_identity/output.json` and, for the latest non-Complete
Climate Action Plan observation of each action, asks a model to copy the
delivery target the update states. Results are validated (verbatim quote,
parseable date) in `stated_deadlines.py` and cached in `cache.json`, so a
re-run with unchanged inputs makes no model call. Paid step: see README.
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from lib.file_utils import append_errors, read_json, write_json, write_status

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from stated_deadlines import (  # noqa: E402
    build_records, load_cache, model_id, save_cache)

STEP_NAME = "extract_stated_deadlines"


def _full_error(error: dict) -> dict:
    """Wrap a `build_records` error in the standard errors.json shape."""
    if "step" in error:
        return error
    return {"step": STEP_NAME,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "error_type": error["error_type"],
            "error_message": error.get("message", ""),
            "context": {"action_id": error.get("action_id"),
                        "report_slug": error.get("report_slug")}}


def run(input_path: Path, output_path: Path, step_dir: Path, *,
        model: str | None = None, api_fn=None) -> int:
    """Build the table, write all step files, return the record count."""
    step_dir = Path(step_dir)
    write_json(step_dir / "errors.json", [])

    data = read_json(Path(input_path))
    cache_path = step_dir / "cache.json"
    cache = load_cache(cache_path)
    records, errors, stats = build_records(
        data.get("actions", []), data.get("observations", []),
        model=model or model_id(), cache=cache, api_fn=api_fn)
    save_cache(cache_path, cache)

    append_errors(step_dir, [_full_error(e) for e in errors])
    write_json(Path(output_path), {
        "metadata": {"step": STEP_NAME,
                     "generated_at": datetime.now(timezone.utc).isoformat(),
                     "considered": stats["considered"],
                     "model_calls": stats["model_calls"],
                     "from_cache": stats["from_cache"],
                     "stated_deadline_count": len(records)},
        "stated_deadlines": records,
    })
    write_status(step_dir, len(records))
    return len(records)


def main():
    parser = argparse.ArgumentParser(
        description="Extract stated delivery targets from progress updates (paid model calls)")
    parser.add_argument("--input", required=True,
                        help="Path to resolve_action_identity/output.json")
    parser.add_argument("--output", default=None, help="Path to write output.json")
    parser.add_argument("--force", action="store_true",
                        help="Accepted for runner compatibility; cached model "
                             "responses are still replayed (delete cache.json to redo)")
    parser.add_argument("--verbose", action="store_true", help="Print progress")
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    count = run(Path(args.input), output_path, step_dir)
    print(f"Wrote {count} stated deadline(s) to {output_path}")


if __name__ == "__main__":
    main()
