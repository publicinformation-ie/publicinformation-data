#!/usr/bin/env python3
import argparse
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from lib.cli_utils import add_common_args, filter_by_public_body
from lib.file_utils import read_json, write_json, write_status

STEP_NAME = "export_motions"
HELD_BACK_PATH = Path(__file__).parent / "held_back.json"


def load_held_back(path=HELD_BACK_PATH):
    """Return (bodies {id: info}, file_urls {url: info}) withheld from publication.

    A missing file means no filtering."""
    path = Path(path)
    if not path.exists():
        return {}, {}
    raw = read_json(path)
    bodies = {int(k): v for k, v in raw.get("bodies", {}).items()}
    return bodies, dict(raw.get("file_urls", {}))


def drop_held_back(motions, held_back):
    """Drop records by body id or exact source_file_url.

    Return (kept, dropped_counts) where keys are ("body", id) or ("file_url", url)."""
    bodies, file_urls = held_back
    kept, dropped = [], defaultdict(int)
    for m in motions:
        if m["public_body_id"] in bodies:
            dropped[("body", m["public_body_id"])] += 1
        elif m.get("source_file_url") in file_urls:
            dropped[("file_url", m["source_file_url"])] += 1
        else:
            kept.append(m)
    return kept, dict(dropped)


def group_by_authority(motions):
    grouped = defaultdict(list)
    for m in motions:
        grouped[m["public_body_slug"]].append(m)
    return dict(grouped)


def write_per_authority(grouped, out_dir):
    """Write one public/motions/<slug>.json per authority."""
    written = {}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for slug, motions in sorted(grouped.items()):
        authority = motions[0]
        payload = {
            "public_body_slug": slug,
            "public_body_name": authority["public_body_name"],
            "public_body_id": authority["public_body_id"],
            "motions": motions,
        }
        write_json(out_dir / f"{slug}.json", payload)
        written[slug] = payload
    return written


def remove_held_back_files(out_dir, held_back):
    """Delete the per-authority files whose motions are now all held back.

    A file that is only absent from the input is left alone."""
    for path in sorted(Path(out_dir).glob("*.json")):
        motions = read_json(path).get("motions")
        if motions and not drop_held_back(motions, held_back)[0]:
            path.unlink()
            print(f"Removed held back file {path}", file=sys.stderr)


def build_index(grouped):
    return {"authorities": sorted(grouped.keys())}


def main():
    parser = argparse.ArgumentParser(
        description="Export canonical motions grouped by authority under public/motions/"
    )
    add_common_args(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output)

    try:
        input_data = read_json(args.input)
    except Exception as e:
        print(f"Fatal: could not read input: {e}", file=sys.stderr)
        sys.exit(1)
    input_data = filter_by_public_body(input_data, args.public_body)

    motions = input_data.get("results", [])
    held_back = load_held_back()
    motions, dropped = drop_held_back(motions, held_back)
    bodies, file_urls = held_back
    for (kind, key), n in sorted(dropped.items(), key=str):
        info = bodies[key] if kind == "body" else file_urls[key]
        label = info.get("name", key) if kind == "body" else key
        print(f"Held back {kind} {label}: {n} records ({info.get('reason', '')})",
              file=sys.stderr)
    grouped = group_by_authority(motions)

    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "total_motions": len(motions),
            "authorities": sorted(grouped.keys()),
        },
        "results": motions,
    })
    write_status(step_dir, len(motions))

    # Write public output (reviewed before merging to main, which publishes).
    repo_root = step_dir.parent.parent.parent.parent
    public_motions = repo_root / "public" / "motions"
    written = write_per_authority(grouped, public_motions)
    remove_held_back_files(public_motions, held_back)
    write_json(public_motions / "index.json", build_index(grouped))

    print(f"Wrote {len(motions)} motions across {len(written)} authorities to "
          f"{public_motions}")
    print("Note: review public/motions/ before merging to main (merging is what publishes)",
          file=sys.stderr)


if __name__ == "__main__":
    main()
