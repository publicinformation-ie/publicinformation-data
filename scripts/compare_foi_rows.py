#!/usr/bin/env python3
"""Compare two folders of per-body FOI files by row_id.

Exit 0 when every old row is still there, unchanged; 1 when a row changed or
disappeared; 2 when a folder cannot be compared (missing, empty, repeated id).
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.lib import foi_dataset  # noqa: E402


def _rows_by_id(folder):
    rows = foi_dataset.load_parts(folder) if Path(folder).is_dir() else []
    if not rows:
        raise ValueError(f"{folder}: no rows found")
    by_id = {}
    for row in rows:
        if row["row_id"] in by_id:
            raise ValueError(f"{folder}: duplicate row_id {row['row_id']}")
        by_id[row["row_id"]] = row
    return by_id


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("old", help="folder of <public_body_id>.ndjson files to compare against")
    parser.add_argument("new", help="folder of <public_body_id>.ndjson files to check")
    args = parser.parse_args(argv)
    try:
        old, new = _rows_by_id(args.old), _rows_by_id(args.new)
    except (ValueError, KeyError) as error:
        print(f"Cannot compare: {error}", file=sys.stderr)
        return 2

    added = [row_id for row_id in new if row_id not in old]
    removed = [row_id for row_id in old if row_id not in new]
    changed = [row_id for row_id in old if row_id in new and old[row_id] != new[row_id]]

    for label, row_ids in (("changed", changed), ("removed", removed)):
        for row_id in row_ids:
            print(f"{label}: {row_id} ({old[row_id]['public_body_id']}{foi_dataset.SUFFIX})")
    old_bodies = {row["public_body_id"] for row in old.values()}
    for body, count in sorted(Counter(new[i]["public_body_id"] for i in added).items()):
        note = "" if body in old_bodies else " (new file)"
        print(f"{body}{foi_dataset.SUFFIX}: {count} added{note}")
    print(f"{len(old)} rows before: {len(added)} added, {len(changed)} changed, {len(removed)} removed")
    return 1 if changed or removed else 0


if __name__ == "__main__":
    sys.exit(main())
