#!/usr/bin/env python3
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import jsonschema

from lib.cli_utils import add_common_args
from lib.file_utils import read_json, write_json, write_status

from domain_model import candidate_key

STEP_NAME = "import_research_seed"
SCHEMA_PATH = Path(__file__).parent.parent.parent / "research_seed.schema.json"


def _validate_against_schema(data):
    schema = read_json(SCHEMA_PATH)
    try:
        jsonschema.validate(data, schema)
    except jsonschema.ValidationError as e:
        path = ".".join(str(p) for p in e.absolute_path) or "<root>"
        raise ValueError(f"research seed schema violation at {path}: {e.message}") from e


def validate_seed(data) -> list:
    """Validate seed JSON against the schema and return candidate records.

    Raises ValueError on schema violation or a date/date_evidence mismatch.
    """
    _validate_against_schema(data)
    candidates = []
    for idx, row in enumerate(data["candidates"]):
        has_date = row["published_date"] is not None
        expected_evidence = "seed" if has_date else "not_stated"
        if row["date_evidence"] != expected_evidence:
            raise ValueError(
                f"candidates[{idx}]: date_evidence {row['date_evidence']!r} does not "
                f"match published_date (expected {expected_evidence!r})"
            )
        candidates.append({
            "candidate_id": candidate_key({"url": row["url"]}),
            "source_kind": "research_seed",
            "title_as_listed": row["title_as_listed"],
            "url": row["url"],
            "publisher_name": row["publisher_name"],
            "published_date": row["published_date"],
            "date_evidence": row["date_evidence"],
            "lifecycle_stage": row["lifecycle_stage"],
            "document_type": row["document_type"],
            "geographic_scope": row["geographic_scope"],
            "origins": row["origins"],
            "policy_title": row["policy_title"],
            "reports_on_candidate": row["reports_on_candidate"],
            "supersedes_candidate": row["supersedes_candidate"],
            "eu_linkage_as_stated": row["eu_linkage_as_stated"],
            "domain_hint": row["domain_hint"],
        })
    return candidates


def load_seed(seed_path) -> list:
    try:
        data = read_json(seed_path)
    except OSError as e:
        raise ValueError(f"could not read seed file {seed_path}: {e}") from e
    except json.JSONDecodeError as e:
        raise ValueError(f"seed file {seed_path} is not valid JSON: {e}") from e
    return validate_seed(data)


def import_seed(input_data: dict, seed_path) -> dict:
    candidates = load_seed(seed_path)
    sources = input_data.get("results", []) if isinstance(input_data, dict) else []
    return {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
        "sources": sources,
        "results": candidates,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Validate and import the research seed bootstrap candidates"
    )
    add_common_args(parser)
    parser.add_argument("--seed", default=None,
                        help="Path to research_seed.json "
                             "(defaults to <pipeline_dir>/research_seed.json)")
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    pipeline_dir = step_dir.parent.parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    seed_path = Path(args.seed) if args.seed else pipeline_dir / "research_seed.json"

    try:
        input_data = read_json(args.input)
    except Exception as e:
        print(f"Fatal: could not read input: {e}", file=sys.stderr)
        sys.exit(1)

    try:
        output = import_seed(input_data, seed_path)
    except ValueError as e:
        print(f"Fatal: invalid research seed: {e}", file=sys.stderr)
        sys.exit(1)

    write_json(output_path, output)
    write_json(step_dir / "errors.json", [])
    write_status(step_dir, len(output["results"]))
    print(f"Wrote {len(output['results'])} seed candidates to {output_path}")


if __name__ == "__main__":
    main()
