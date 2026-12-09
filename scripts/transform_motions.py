#!/usr/bin/env python3
"""Publish the Motions dataset from minutes_pipeline's canonical output.

Reads pipelines/minutes_pipeline/steps/export_motions/output.json (the flat,
deterministic source of every canonical motion record) and the authoritative
Public Bodies data, then writes JSON-LD + CSV to public/v2.0.0/motions/ (with
the committed CSVW metadata and README alongside), and mirrors the directory
to public/latest/motions/ only when the payload content actually changes. The
per-authority public/motions/<slug>.json files are rewritten from the same
records on every run.

The public_body URI on every record is resolved through the same permanent
slug machinery as the public-bodies dataset (body_refs.build_body_slug_lookup
with slug_seed.json), never the motion's own public_body_slug — an
unresolvable public_body_id aborts publication rather than emitting a motion
with a missing or invented body link.
Usage: uv run python scripts/transform_motions.py
"""
import json
import os
import shutil
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.lib.body_refs import BASE_URI, build_body_slug_lookup, body_uri
from src.lib.dataset_publish import render_csv, render_jsonld, stamp_if_changed

EXPORT_MOTIONS_PATH = "pipelines/minutes_pipeline/steps/export_motions/output.json"
FIND_PUBLIC_BODIES_PATH = "pipelines/foi_pipeline/steps/find_public_bodies/output.json"
SLUG_SEED_PATH = "pipelines/foi_pipeline/steps/db_upload/slug_seed.json"
OUTPUT_DIR = "public/v2.0.0/motions"
LATEST_DIR = "public/latest/motions"
JSONLD_OUTPUT_PATH = f"{OUTPUT_DIR}/motions.jsonld"
CSV_OUTPUT_PATH = f"{OUTPUT_DIR}/motions.csv"
TTL_PATH = "public/catalog/dataset-motions.ttl"

CSV_FIELDNAMES = [
    "id", "public_body", "public_body_id", "motion_id", "municipal_district",
    "meeting_date", "meeting_type", "source_file_url", "motion_text",
    "proposer", "seconder", "status",
]

# Retained verbatim from export_motions output; municipal_district, proposer
# and seconder may be null (a full-council meeting has no district; a proposer
# or seconder is sometimes not recorded).
MOTION_FIELDS = [
    "motion_id", "public_body_id", "municipal_district", "meeting_date",
    "meeting_type", "source_file_url", "motion_text", "proposer", "seconder",
    "status",
]


def build_record(motion, body_slug_lookup):
    """Build one motion record.

    Resolves public_body_id through the authoritative permanent slug lookup
    (never the motion's own public_body_slug) and raises on an unresolvable
    id rather than guessing or dropping the link silently.
    """
    body_id = motion["public_body_id"]
    try:
        slug = body_slug_lookup[body_id]
    except KeyError:
        raise ValueError(
            f"Unknown public_body_id in export_motions output: {body_id!r}")
    record = {
        "@id": f"{BASE_URI}/motion/{motion['motion_id']}",
        "@type": "mot:Motion",
        "public_body": body_uri(slug),
    }
    for field in MOTION_FIELDS:
        value = motion.get(field)
        if value is not None:
            record[field] = value
    return record


def check_unique_ids(records):
    """Abort rather than publish two motions under one identifier."""
    counts = Counter(r["@id"] for r in records)
    repeated = sorted(i for i, n in counts.items() if n > 1)
    if repeated:
        raise ValueError(
            f"{len(repeated)} motion @id(s) used more than once, e.g. {repeated[0]}")


def transform_to_jsonld(records):
    """Wrap records in a single top-level @context + @graph document."""
    return {
        "@context": {
            "@vocab": "https://schema.org/",
            "mot": f"{BASE_URI}/ns/motions#",
            "dct": "http://purl.org/dc/terms/",
            "public_body": {"@id": "mot:publicBody", "@type": "@id"},
        },
        "@graph": records,
    }


def transform_to_csv_rows(records):
    """Flatten records into CSV rows, @id -> id, null fields as empty cells."""
    fieldnames = CSV_FIELDNAMES
    rows = []
    for r in records:
        row = {field: r.get(field, "") for field in MOTION_FIELDS}
        row["id"] = r["@id"]
        row["public_body"] = r["public_body"]
        rows.append(row)
    return fieldnames, rows


SPLIT_DIR = "public/motions"


def build_split_payloads(motions):
    """Group canonical motions into the per-authority files, keyed by slug.

    Same records and order as the combined dataset, in the shape
    {public_body_slug, public_body_name, public_body_id, motions}.
    """
    grouped = {}
    for m in motions:
        grouped.setdefault(m["public_body_slug"], []).append(m)
    return {
        slug: {
            "public_body_slug": slug,
            "public_body_name": ms[0]["public_body_name"],
            "public_body_id": ms[0]["public_body_id"],
            "motions": ms,
        }
        for slug, ms in sorted(grouped.items())
    }


def write_split_files(motions, out_dir=SPLIT_DIR):
    """Rewrite public/motions/<slug>.json for every authority in `motions`.

    Authorities absent from `motions` and index.json are left untouched.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for slug, payload in build_split_payloads(motions).items():
        (out / f"{slug}.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False))


def copy_to_latest():
    """Copy the versioned output directory to latest/ as a build-time snapshot.

    Not a symlink: Static hosts and various git checkout paths don't
    reliably serve/preserve symlinks. This also sweeps the committed
    csv-metadata.json and README.md into latest/ alongside the payloads.
    """
    shutil.copytree(OUTPUT_DIR, LATEST_DIR, dirs_exist_ok=True)


def publish(
    jsonld_data, fieldnames, rows,
    jsonld_path=Path(JSONLD_OUTPUT_PATH), csv_path=Path(CSV_OUTPUT_PATH),
    ttl_path=Path(TTL_PATH),
):
    """Write jsonld/csv and stamp dct:modified only if content changed. Returns True if written."""
    generated = {
        jsonld_path: render_jsonld(jsonld_data),
        csv_path: render_csv(fieldnames, rows),
    }
    return stamp_if_changed(ttl_path, [jsonld_path, csv_path], generated)


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    with open(EXPORT_MOTIONS_PATH) as f:
        motions = json.load(f)["results"]
    with open(FIND_PUBLIC_BODIES_PATH) as f:
        public_bodies = json.load(f)["public_bodies"]
    with open(SLUG_SEED_PATH) as f:
        raw_slug_seed = json.load(f)
    slug_seed = {int(k): v for k, v in raw_slug_seed.items()}
    body_slug_lookup = build_body_slug_lookup(public_bodies, slug_seed)

    records = [build_record(m, body_slug_lookup) for m in motions]
    check_unique_ids(records)

    jsonld_data = transform_to_jsonld(records)
    fieldnames, rows = transform_to_csv_rows(records)
    changed = publish(jsonld_data, fieldnames, rows)
    write_split_files(motions)  # same release, same records as the combined files
    if changed:
        copy_to_latest()
        print(f"Transformed {len(records)} motions to JSON-LD and CSV (content changed, dct:modified updated)")
    else:
        print(f"Transformed {len(records)} motions to JSON-LD and CSV (no content change, dct:modified untouched)")


if __name__ == "__main__":
    main()
    from scripts.build_status import refresh_status

    refresh_status()
