#!/usr/bin/env python3
import argparse
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from lib.body_refs import slugify
from lib.cli_utils import add_common_args
from lib.file_utils import read_json, write_json, write_status

STEP_NAME = "link_motion_topics"
STEP_DIR = Path(__file__).parent
MOTIONS_PATH = "pipelines/minutes_pipeline/steps/export_motions/output.json"


def _error(error_type, message, context):
    return {
        "step": STEP_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "error_type": error_type,
        "error_message": message,
        "context": context,
    }


def load_motions(path) -> tuple:
    path = Path(path)
    try:
        data = read_json(path)
    except (OSError, json.JSONDecodeError) as e:
        return [], [_error(
            "MotionsUnavailable",
            f"Motions export unavailable at {path}: {e}",
            {"path": str(path)},
        )]
    rows = data.get("results") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return [], [_error(
            "MotionsUnavailable",
            f"Motions export at {path} does not have a 'results' list",
            {"path": str(path)},
        )]
    return rows, []


def link_motion_topics(domain_register: list, motion_rows: list) -> tuple:
    updated = copy.deepcopy(domain_register)
    clusters = []
    for domain in updated:
        domain_id = domain["domain_id"]
        seen_keywords = set()
        cluster_ids = []
        for keyword in domain.get("motion_keywords", []) or []:
            if not isinstance(keyword, str) or not keyword.strip():
                continue
            keyword = keyword.strip()
            lowered = keyword.lower()
            if lowered in seen_keywords:
                continue
            seen_keywords.add(lowered)
            matched = [
                motion for motion in motion_rows
                if lowered in str(motion.get("motion_text") or "").lower()
            ]
            if not matched:
                continue
            motion_ids = []
            public_body_ids = []
            for motion in matched:
                motion_id = motion.get("motion_id")
                if motion_id is not None and motion_id not in motion_ids:
                    motion_ids.append(motion_id)
                public_body_id = motion.get("public_body_id")
                if public_body_id is not None and public_body_id not in public_body_ids:
                    public_body_ids.append(public_body_id)
            cluster_id = f"{domain_id}:{slugify(keyword)}"
            clusters.append({
                "cluster_id": cluster_id,
                "domain_id": domain_id,
                "matched_keyword": keyword,
                "motion_ids": motion_ids,
                "public_body_ids": public_body_ids,
                "count": len(motion_ids),
            })
            cluster_ids.append(cluster_id)
        domain["motion_cluster_ids"] = cluster_ids
    return updated, clusters


def main():
    parser = argparse.ArgumentParser(
        description="Link council motions to domains by keyword"
    )
    add_common_args(parser)
    parser.add_argument("--motions", default=None,
                        help="Path to export_motions output.json "
                             f"(defaults to <repo_root>/{MOTIONS_PATH})")
    args = parser.parse_args()

    step_dir = STEP_DIR
    pipeline_dir = Path(__file__).parent.parent.parent
    repo_root = pipeline_dir.parent.parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    motions_path = Path(args.motions) if args.motions else repo_root / MOTIONS_PATH

    try:
        input_data = read_json(args.input)
    except Exception as e:
        print(f"Fatal: could not read input: {e}", file=sys.stderr)
        sys.exit(1)

    motion_rows, errors = load_motions(motions_path)
    register, clusters = link_motion_topics(
        input_data.get("domain_register", []), motion_rows)

    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
        "results": input_data.get("results", []),
        "domain_register": register,
        "motion_clusters": clusters,
    })
    write_json(step_dir / "errors.json", errors)
    write_status(step_dir, len(clusters))
    print(f"Wrote {len(clusters)} motion clusters to {output_path} "
          f"({len(errors)} errors)")


if __name__ == "__main__":
    main()
