#!/usr/bin/env python3
"""Publish the Motions dataset from minutes_pipeline's canonical output.

Reads pipelines/minutes_pipeline/steps/export_motions/output.json (the flat,
deterministic source of every canonical motion record) and the authoritative
Public Bodies data, then writes JSON-LD + CSV to public/v3.1.0/motions/ (with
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
import hashlib
import json
import os
import shutil
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.lib.body_refs import BASE_URI, build_body_slug_lookup, body_uri, slugify
from src.lib.dataset_publish import render_csv, render_jsonld, stamp_if_changed, stamp_modified
from src.lib.public_links import absolutize_readme

EXPORT_MOTIONS_PATH = "pipelines/minutes_pipeline/steps/export_motions/output.json"
FIND_PUBLIC_BODIES_PATH = "pipelines/foi_pipeline/steps/find_public_bodies/output.json"
SLUG_SEED_PATH = "pipelines/foi_pipeline/steps/db_upload/slug_seed.json"
PUBLIC_DIR = REPO_ROOT / "public"
OUTPUT_DIR = "public/v3.1.0/motions"
LATEST_DIR = "public/latest/motions"
JSONLD_OUTPUT_PATH = f"{OUTPUT_DIR}/motions.jsonld"
CSV_OUTPUT_PATH = f"{OUTPUT_DIR}/motions.csv"
TTL_PATH = "public/catalog/dataset-motions.ttl"
# Per-body and per-municipal-district CSV splits. Committed as ordinary git
# (see .gitattributes), written to latest/ only, like the FOI per-body files.
SPLIT_ROOT = Path(LATEST_DIR)
SPLIT_DIRS = ("bodies", "districts")
MANIFEST_NAME = "manifest.json"

CSV_FIELDNAMES = [
    "id", "public_body", "public_body_id", "motion_id", "municipal_district",
    "committee", "meeting_date", "meeting_type", "source_file_url", "motion_text",
    "proposer", "proposer_councillor_id", "seconder", "seconder_councillor_id",
    "status",
]

# Retained verbatim from export_motions output; municipal_district, committee,
# proposer and seconder may be null (only a district meeting has a district and
# only a committee meeting has a committee; a proposer or seconder is sometimes
# not recorded). proposer_councillor_id/seconder_councillor_id are null unless
# the occurrence is dated on/after 2024-06-07 and linked to a current-term
# councillor; they are derived from contactyourtd.ie (unofficial).
MOTION_FIELDS = [
    "motion_id", "public_body_id", "municipal_district", "committee", "meeting_date",
    "meeting_type", "source_file_url", "motion_text", "proposer",
    "proposer_councillor_id", "seconder", "seconder_councillor_id",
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

def build_split_files(rows, fieldnames=CSV_FIELDNAMES, root=SPLIT_ROOT):
    """Split CSV rows into per-body and per-municipal-district CSV payloads.

    Returns {path: bytes}, including `manifest.json`. Layout under `root`:
      bodies/<body-slug>.csv                    every motion of the body
      districts/<body-slug>/<district-slug>.csv motions with that municipal_district
    The body slug is the last segment of the row's `public_body` URI. Rows are
    ordered by (meeting_date, motion_id) so output is deterministic. Two district
    names that slugify identically within one body raise rather than merge.
    """
    root = Path(root)
    by_body, by_district, district_names = {}, {}, {}
    for row in rows:
        body = row["public_body"].rsplit("/", 1)[-1]
        by_body.setdefault(body, []).append(row)
        district = row.get("municipal_district")
        if district:
            key = (body, slugify(district))
            if district_names.setdefault(key, district) != district:
                raise ValueError(
                    f"Municipal districts {district_names[key]!r} and {district!r} "
                    f"of {body} share the slug {key[1]!r}")
            by_district.setdefault(key, []).append(row)

    def ordered(group):
        return sorted(group, key=lambda r: (r["meeting_date"], r["motion_id"]))

    generated, entries = {}, []

    def add(kind, rel, group, body, district=None):
        payload = render_csv(fieldnames, ordered(group))
        generated[root / rel] = payload
        entry = {
            "kind": kind,
            "public_body": body_uri(body),
            "path": rel,
            "url": f"{BASE_URI}/latest/motions/{rel}",
            "row_count": len(group),
            "sha256": hashlib.sha256(payload).hexdigest(),
        }
        if district:
            entry["municipal_district"] = district
        entries.append(entry)

    for body in sorted(by_body):
        add("body", f"bodies/{body}.csv", by_body[body], body)
    for (body, dslug) in sorted(by_district):
        add("municipal_district", f"districts/{body}/{dslug}.csv",
            by_district[(body, dslug)], body, district_names[(body, dslug)])

    manifest = {
        "total_motions": len(rows),
        "total_bodies": len(by_body),
        "total_municipal_districts": len(by_district),
        "files": entries,
    }
    generated[root / MANIFEST_NAME] = (
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    return generated


def stale_split_files(generated, root=SPLIT_ROOT):
    """Files under root/bodies and root/districts that the build no longer produces."""
    root = Path(root)
    stale = []
    for sub in SPLIT_DIRS:
        base = root / sub
        if base.exists():
            stale += [p for p in base.rglob("*.csv") if p not in generated]
    return sorted(stale)


def copy_to_latest():
    """Copy the versioned output directory to latest/ as a build-time snapshot.

    Not a symlink: Static hosts and various git checkout paths don't
    reliably serve/preserve symlinks. This also sweeps the committed
    csv-metadata.json and README.md into latest/ alongside the payloads.
    Data links in the copied README are made absolute so they resolve on
    GitHub, where the data files are LFS pointers.
    """
    shutil.copytree(OUTPUT_DIR, LATEST_DIR, dirs_exist_ok=True)
    absolutize_readme(Path(LATEST_DIR) / "README.md", PUBLIC_DIR)


def publish(
    jsonld_data, fieldnames, rows,
    jsonld_path=Path(JSONLD_OUTPUT_PATH), csv_path=Path(CSV_OUTPUT_PATH),
    ttl_path=Path(TTL_PATH), split_root=None,
):
    """Write jsonld/csv (and the per-body/per-district splits when `split_root`
    is given) and stamp dct:modified only if content changed. Returns True if written."""
    generated = {
        jsonld_path: render_jsonld(jsonld_data),
        csv_path: render_csv(fieldnames, rows),
    }
    stale = []
    if split_root is not None:
        splits = build_split_files(rows, fieldnames, split_root)
        generated.update(splits)
        stale = stale_split_files(splits, split_root)
        for path in splits:
            path.parent.mkdir(parents=True, exist_ok=True)
    changed = stamp_if_changed(ttl_path, list(generated), generated)
    if stale:
        for path in stale:
            path.unlink()
        if not changed:
            stamp_modified(ttl_path)
        changed = True
    return changed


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
    changed = publish(jsonld_data, fieldnames, rows, split_root=SPLIT_ROOT)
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
