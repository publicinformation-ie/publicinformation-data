#!/usr/bin/env python3
import argparse
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from lib.cli_utils import add_common_args
from lib.file_utils import read_json, write_json, write_status

STEP_NAME = "build_cofog_nace_crosswalk"
BODIES_PATH = "pipelines/cso_pipeline/steps/resolve_website_urls/output.json"
_COFOG_CODE_RE = re.compile(r"^\d{2}\.\d$")
_REQUIRED_KEYS = ("cofog_code", "cofog_title", "candidate_nace_classes", "note")
COARSE_ADMIN_CLASSES = {"8411", "8412", "8413"}


def validate_cofog_groups(data) -> list:
    if not isinstance(data, list):
        raise ValueError("cofog_groups.json must be a list of COFOG group objects")
    rows, seen = [], set()
    for idx, entry in enumerate(data):
        where = f"cofog_groups[{idx}]"
        if not isinstance(entry, dict):
            raise ValueError(f"{where}: expected an object")
        missing = [key for key in _REQUIRED_KEYS if key not in entry]
        if missing:
            raise ValueError(f"{where}: missing required key(s) {', '.join(missing)}")
        extra = sorted(set(entry) - set(_REQUIRED_KEYS))
        if extra:
            raise ValueError(f"{where}: unexpected key(s) {', '.join(extra)}")
        code = entry["cofog_code"]
        if not isinstance(code, str) or not _COFOG_CODE_RE.match(code):
            raise ValueError(f"{where}: cofog_code must look like NN.N (got {code!r})")
        if code in seen:
            raise ValueError(f"{where}: duplicate cofog_code {code!r}")
        seen.add(code)
        title = entry["cofog_title"]
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"{where}: cofog_title must be a non-empty string")
        classes = entry["candidate_nace_classes"]
        if not isinstance(classes, list) or not all(
                isinstance(c, str) and c.strip() for c in classes):
            raise ValueError(f"{where}: candidate_nace_classes must be a list of non-empty strings")
        note = entry["note"]
        if note is not None and not isinstance(note, str):
            raise ValueError(f"{where}: note must be a string or null")
        rows.append({
            "cofog_code": code,
            "cofog_title": title.strip(),
            "candidate_nace_classes": list(dict.fromkeys(classes)),
            "note": note,
        })
    return rows


def load_bodies(path) -> list:
    data = read_json(path)
    if isinstance(data, dict):
        bodies = data.get("results")
        if bodies is None:
            bodies = data.get("public_bodies", [])
    elif isinstance(data, list):
        bodies = data
    else:
        raise ValueError(f"{path}: expected an object with results or a list")
    if not isinstance(bodies, list):
        raise ValueError(f"{path}: bodies must be a list")
    return bodies


def _is_department_level(body: dict) -> bool:
    legal = body.get("legal_status") or ""
    aegis = body.get("aegis") or ""
    name = body.get("name") or ""
    return (
        legal == "Vote"
        or aegis == "Local Government"
        or name.startswith("Department of")
        or "County Council" in name
        or "City Council" in name
    )


def build_crosswalk(cofog_groups: list, bodies: list) -> list:
    records = []
    for group in cofog_groups:
        classes = set(group["candidate_nace_classes"])
        owners = []
        dept_coarse = False
        for body in bodies:
            nace_class = str(body.get("nace_class") or "")
            if nace_class not in classes:
                continue
            owners.append({
                "name": body.get("name"),
                "public_body_id": body.get("public_body_id"),
                "nace_class": nace_class,
            })
            if nace_class in COARSE_ADMIN_CLASSES and _is_department_level(body):
                dept_coarse = True
        if owners:
            counts = Counter(o["nace_class"] for o in owners)
            majority = counts.most_common(1)[0][1] / len(owners) > 0.5
            discrimination = "coarse" if (majority or dept_coarse) else "good"
        else:
            discrimination = "good"
        records.append({
            "cofog_code": group["cofog_code"],
            "candidate_nace_classes": list(group["candidate_nace_classes"]),
            "owner_bodies": owners,
            "discrimination": discrimination,
        })
    return records


def main():
    parser = argparse.ArgumentParser(
        description="Map COFOG groups to candidate NACE classes and Irish public bodies"
    )
    add_common_args(parser)
    parser.add_argument("--cofog-groups", default=None,
                        help="Path to cofog_groups.json "
                             "(defaults to <pipeline_dir>/cofog_groups.json)")
    parser.add_argument("--bodies", default=None,
                        help="resolve_website_urls output.json path "
                             f"(defaults to <repo_root>/{BODIES_PATH})")
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    pipeline_dir = step_dir.parent.parent
    repo_root = pipeline_dir.parent.parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    groups_path = Path(args.cofog_groups) if args.cofog_groups else pipeline_dir / "cofog_groups.json"
    bodies_path = Path(args.bodies) if args.bodies else repo_root / BODIES_PATH

    try:
        groups = validate_cofog_groups(read_json(groups_path))
    except (OSError, ValueError) as e:
        print(f"Fatal: invalid cofog_groups file {groups_path}: {e}", file=sys.stderr)
        sys.exit(1)
    if not bodies_path.exists():
        print(f"Fatal: bodies file not found at {bodies_path}\n"
              f"Run cso_pipeline through resolve_website_urls first.", file=sys.stderr)
        sys.exit(1)
    try:
        bodies = load_bodies(bodies_path)
    except ValueError as e:
        print(f"Fatal: invalid bodies file {bodies_path}: {e}", file=sys.stderr)
        sys.exit(1)

    records = build_crosswalk(groups, bodies)
    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
        "results": records,
    })
    write_json(step_dir / "errors.json", [])
    write_status(step_dir, len(records))
    print(f"Wrote {len(records)} COFOG groups to {output_path}")


if __name__ == "__main__":
    main()
