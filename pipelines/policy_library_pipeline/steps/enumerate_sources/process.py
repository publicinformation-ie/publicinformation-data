#!/usr/bin/env python3
import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from lib.body_matching import load_candidates
from lib.cli_utils import add_common_args
from lib.file_utils import read_json, write_json, write_status

from domain_model import resolve_body

STEP_NAME = "enumerate_sources"
CANDIDATES_PATH = "pipelines/cso_pipeline/steps/resolve_website_urls/output.json"
_SOURCE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_REQUIRED_KEYS = ("source_id", "public_body_name", "listing_url", "domain_hint")


def _error(error_type, message, context):
    return {
        "step": STEP_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "error_type": error_type,
        "error_message": message,
        "context": context,
    }


def validate_sources(data) -> list:
    """Validate sources.json strictly. Raises ValueError on any violation."""
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise ValueError("sources.json must be an object with a 'sources' list")
    rows = []
    seen = set()
    for idx, row in enumerate(data["sources"]):
        where = f"sources[{idx}]"
        if not isinstance(row, dict):
            raise ValueError(f"{where}: expected an object")
        missing = [key for key in _REQUIRED_KEYS if key not in row]
        if missing:
            raise ValueError(f"{where}: missing required key(s) {', '.join(missing)}")
        extra = sorted(set(row) - set(_REQUIRED_KEYS))
        if extra:
            raise ValueError(f"{where}: unexpected key(s) {', '.join(extra)}")
        source_id = row["source_id"]
        if not isinstance(source_id, str) or not _SOURCE_ID_RE.match(source_id):
            raise ValueError(f"{where}: source_id must be a lowercase slug")
        if source_id in seen:
            raise ValueError(f"{where}: duplicate source_id {source_id!r}")
        seen.add(source_id)
        name = row["public_body_name"]
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{where}: public_body_name must be a non-empty string")
        url = row["listing_url"]
        if not isinstance(url, str) or not url.strip():
            raise ValueError(f"{where}: listing_url must be a non-empty string")
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(f"{where}: listing_url must be an http(s) URL")
        hint = row["domain_hint"]
        if hint is not None and (not isinstance(hint, str) or not hint.strip()):
            raise ValueError(f"{where}: domain_hint must be a non-empty string or null")
        rows.append({
            "source_id": source_id,
            "public_body_name": name.strip(),
            "listing_url": url.strip(),
            "domain_hint": hint.strip() if hint is not None else None,
        })
    return rows


def enumerate_sources(sources: list, candidates: list) -> tuple:
    rows, errors = [], []
    for source in sources:
        resolved = resolve_body(source["public_body_name"], candidates)
        row = {**source, **resolved}
        rows.append(row)
        if row["public_body_id"] is None:
            errors.append(_error(
                "UnresolvedPublisher",
                f"Could not resolve publisher {source['public_body_name']!r} to a public_body_id",
                {
                    "source_id": source["source_id"],
                    "listing_url": source["listing_url"],
                    "public_body_name": source["public_body_name"],
                    "best_score": resolved["match_score"],
                },
            ))
    return rows, errors


def main():
    parser = argparse.ArgumentParser(
        description="Validate sources.json and resolve source publishers to public_body_id"
    )
    add_common_args(parser)
    parser.add_argument("--sources", default=None,
                        help="Path to sources.json (defaults to <pipeline_dir>/sources.json)")
    parser.add_argument("--candidates", default=None,
                        help="Path to resolve_website_urls output.json "
                             f"(defaults to <repo_root>/{CANDIDATES_PATH})")
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    pipeline_dir = step_dir.parent.parent
    repo_root = pipeline_dir.parent.parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    sources_path = Path(args.sources) if args.sources else pipeline_dir / "sources.json"
    candidates_path = Path(args.candidates) if args.candidates else repo_root / CANDIDATES_PATH

    try:
        sources = validate_sources(read_json(sources_path))
    except (OSError, ValueError) as e:
        print(f"Fatal: invalid sources file {sources_path}: {e}", file=sys.stderr)
        sys.exit(1)

    if not candidates_path.exists():
        print(f"Fatal: candidates file not found at {candidates_path}\n"
              f"Run cso_pipeline through resolve_website_urls first.", file=sys.stderr)
        sys.exit(1)
    candidates = load_candidates(candidates_path)

    rows, errors = enumerate_sources(sources, candidates)
    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
        "results": rows,
    })
    write_json(step_dir / "errors.json", errors)
    write_status(step_dir, len(rows))
    print(f"Wrote {len(rows)} source rows to {output_path} ({len(errors)} errors)")


if __name__ == "__main__":
    main()
