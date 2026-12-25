#!/usr/bin/env python3
"""Publish the Motions dataset from minutes_pipeline's canonical output.

Reads pipelines/minutes_pipeline/steps/export_motions/output.json (the flat,
deterministic source of every canonical motion record) and the authoritative
Public Bodies data, then writes the per-body and per-municipal-district CSV
splits and manifest under public/latest/motions/. The combined CSV and JSON-LD
are built from those committed split files by scripts/build_motions_combined.py.
The committed CSVW metadata and README are mirrored to public/latest/motions/
with absolute data links in the copied README. The per-authority
public/motions/<slug>.json files are rewritten from the same records on every
run.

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
from src.lib.dataset_publish import render_csv, stamp_if_changed, stamp_modified
from src.lib.public_links import absolutize_readme

EXPORT_MOTIONS_PATH = "pipelines/minutes_pipeline/steps/export_motions/output.json"
FIND_PUBLIC_BODIES_PATH = "pipelines/foi_pipeline/steps/find_public_bodies/output.json"
SLUG_SEED_PATH = "pipelines/foi_pipeline/steps/db_upload/slug_seed.json"
PUBLIC_DIR = REPO_ROOT / "public"
OUTPUT_DIR = "public/v3.1.0/motions"
LATEST_DIR = "public/latest/motions"
TTL_PATH = "public/catalog/dataset-motions.ttl"
HELD_BACK_PATH = "pipelines/minutes_pipeline/steps/export_motions/held_back.json"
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


def check_no_empty_strings(records):
    """Abort if a motion field is an empty string: the CSV cannot tell it
    apart from an absent field."""
    for record in records:
        for field, value in record.items():
            if value == "":
                label = record.get("motion_id") or record.get("@id") or "unknown"
                raise ValueError(
                    f"Motion {label} has an empty string for {field!r}; "
                    "the CSV cannot tell it from an absent field")


def record_from_csv_row(row):
    """Rebuild one JSON-LD record from a combined CSV row.

    Keys are added in the same order as build_record; an empty cell means the
    field is absent and public_body_id is an integer.
    """
    record = {
        "@id": row["id"],
        "@type": "mot:Motion",
        "public_body": row["public_body"],
    }
    for field in MOTION_FIELDS:
        value = row[field]
        if value == "":
            continue
        record[field] = int(value) if field == "public_body_id" else value
    return record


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


def write_split_files(motions, out_dir=None):
    """Rewrite public/motions/<slug>.json for every authority in `motions`.

    Authorities absent from `motions` and index.json are left untouched.
    """
    out = Path(SPLIT_DIR if out_dir is None else out_dir)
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


def check_no_body_missing(rows, body_slug_lookup, root=SPLIT_ROOT):
    """Abort before writing if a published body is absent from the export.

    Publishing deletes the CSVs that the export does not produce. A body listed
    in held_back.json is absent on purpose."""
    held_path = Path(HELD_BACK_PATH)
    held = json.loads(held_path.read_text()).get("bodies", {}) if held_path.is_file() else {}
    present = {row["public_body"].rsplit("/", 1)[-1] for row in rows}
    present |= {body_slug_lookup.get(int(body_id)) for body_id in held}
    missing = sorted(p.stem for p in (Path(root) / "bodies").glob("*.csv") if p.stem not in present)
    if missing:
        raise ValueError(
            f"The export has no motions for published bodies: {', '.join(missing)}. "
            "Publishing would delete their files. Run the minutes pipeline from "
            "keep_published_motions without --public-body, or add a body that must "
            f"be removed to {HELD_BACK_PATH}.")


def copy_to_latest():
    """Copy the committed metadata and README into latest/.

    The combined data files are written by scripts/build_motions_combined.py,
    not copied here. Data links in the copied README are made absolute so they
    resolve on GitHub.
    """
    out = Path(OUTPUT_DIR)
    latest = Path(LATEST_DIR)
    latest.mkdir(parents=True, exist_ok=True)
    for name in ("motions.csv-metadata.json", "README.md"):
        source = out / name
        if not source.is_file():
            raise FileNotFoundError(f"missing file to mirror: {source}")
        shutil.copy2(source, latest / name)
    absolutize_readme(latest / "README.md", PUBLIC_DIR)


def publish_splits(
    fieldnames, rows, ttl_path=Path(TTL_PATH), split_root=SPLIT_ROOT,
):
    """Write the per-body/per-district CSVs and manifest, and stamp
    dct:modified only when one of those files changes or a stale one is
    removed. Returns True if anything changed.

    The combined CSV and JSON-LD are not written here: they are built only by
    scripts/build_motions_combined.py from these committed split files.
    """
    splits = build_split_files(rows, fieldnames, split_root)
    stale = stale_split_files(splits, split_root)
    for path in splits:
        path.parent.mkdir(parents=True, exist_ok=True)
    changed = stamp_if_changed(ttl_path, list(splits), splits)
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
    check_no_empty_strings(records)

    fieldnames, rows = transform_to_csv_rows(records)
    check_no_body_missing(rows, body_slug_lookup, root=Path(SPLIT_ROOT))
    changed = publish_splits(
        fieldnames, rows, ttl_path=Path(TTL_PATH), split_root=Path(SPLIT_ROOT))
    from scripts.build_motions_combined import build
    build(REPO_ROOT, output_dir=OUTPUT_DIR, latest_dir=LATEST_DIR)
    write_split_files(motions)  # same release, same records as the combined files
    copy_to_latest()
    if changed:
        print(f"Transformed {len(records)} motions to CSV splits (content changed, dct:modified updated)")
    else:
        print(f"Transformed {len(records)} motions to CSV splits (no content change, dct:modified untouched)")


if __name__ == "__main__":
    main()
    from scripts.build_status import refresh_status

    refresh_status()
