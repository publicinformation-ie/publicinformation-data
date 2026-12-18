#!/usr/bin/env python3
"""Transform the lobbying.ie pipeline's resolved records to JSON-LD and CSV
for the lobbying-ie-links dataset.
Usage: python scripts/transform_lobbying_links.py
"""
import json
import os
import shutil
from pathlib import Path

from src.lib.body_refs import BASE_URI, slugify
from src.lib.dataset_publish import render_csv, render_jsonld, stamp_if_changed
from src.lib.public_links import absolutize_readme

PUBLIC_DIR = Path(__file__).resolve().parents[1] / "public"

APPLY_OVERRIDES_OUTPUT_PATH = "pipelines/lobbying_pipeline/steps/apply_overrides/output.json"
FIND_PUBLIC_BODIES_PATH = "pipelines/foi_pipeline/steps/find_public_bodies/output.json"
OUTPUT_DIR = "public/v1.0.0/lobbying-ie-links"
LATEST_DIR = "public/latest/lobbying-ie-links"
JSONLD_OUTPUT_PATH = f"{OUTPUT_DIR}/lobbying-ie-links.jsonld"
CSV_OUTPUT_PATH = f"{OUTPUT_DIR}/lobbying-ie-links.csv"
TTL_PATH = "public/catalog/dataset-lobbying-ie-links.ttl"


def build_body_slug_lookup(public_bodies):
    """Map public_body_id -> slug, using the same slugify() as public-bodies.

    Reusing slugify() here (rather than re-deriving it) is what guarantees
    the public_body URI below matches an @id already published in the
    public-bodies dataset.
    """
    return {b["public_body_id"]: slugify(b["name"]) for b in public_bodies}


def build_record(lil_record, body_slug_lookup):
    """Build one lobbying.ie link record.

    Raises for an unresolvable public_body_id rather than guessing or
    dropping the relationship silently — apply_overrides already drops
    every record without a non-null public_body_id, so a KeyError here
    means it doesn't resolve against the current public-bodies data.
    """
    body_id = lil_record["public_body_id"]
    try:
        slug = body_slug_lookup[body_id]
    except KeyError:
        raise ValueError(f"Unknown public_body_id in apply_overrides output: {body_id!r}")
    return {
        "@id": f"{BASE_URI}/lobbying-ie-links/{lil_record['lobbyingie_id']}",
        "@type": "lil:LobbyingIeLink",
        "public_body": f"{BASE_URI}/body/{slug}",
        "lobbyingie_id": lil_record["lobbyingie_id"],
        "lobbyingie_url": lil_record["lobbyingie_url"],
        "lobbyingie_returns_count": lil_record["lobbyingie_returns_count"],
    }


def transform_to_jsonld(records):
    """Wrap records in a single top-level @context + @graph document."""
    return {
        "@context": {
            "@vocab": "https://schema.org/",
            "lil": f"{BASE_URI}/ns/lil#",
            "dct": "http://purl.org/dc/terms/",
            "public_body": {"@id": "lil:publicBody", "@type": "@id"},
        },
        "@graph": records,
    }


def transform_to_csv_rows(records):
    """Flatten records into CSV rows."""
    fieldnames = ["id", "public_body", "lobbyingie_id", "lobbyingie_url", "lobbyingie_returns_count"]
    rows = []
    for r in records:
        rows.append({
            "id": r["@id"],
            "public_body": r["public_body"],
            "lobbyingie_id": r["lobbyingie_id"],
            "lobbyingie_url": r["lobbyingie_url"],
            "lobbyingie_returns_count": r["lobbyingie_returns_count"],
        })
    return fieldnames, rows


def copy_to_latest():
    """Copy the versioned output directory to latest/ as a build-time snapshot.

    Not a symlink: Static hosts and various git checkout paths don't
    reliably serve/preserve symlinks. Data links in the copied README are
    made absolute so they resolve on GitHub, where the data files are LFS
    pointers.
    """
    shutil.copytree(OUTPUT_DIR, LATEST_DIR, dirs_exist_ok=True)
    absolutize_readme(Path(LATEST_DIR) / "README.md", PUBLIC_DIR)


def publish(
    jsonld_data, fieldnames, rows,
    jsonld_path=Path(JSONLD_OUTPUT_PATH), csv_path=Path(CSV_OUTPUT_PATH), ttl_path=Path(TTL_PATH),
):
    """Write jsonld/csv and stamp dct:modified only if content changed. Returns True if written."""
    generated = {
        jsonld_path: render_jsonld(jsonld_data),
        csv_path: render_csv(fieldnames, rows),
    }
    return stamp_if_changed(ttl_path, [jsonld_path, csv_path], generated)


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    with open(APPLY_OVERRIDES_OUTPUT_PATH) as f:
        lil_records = json.load(f)["results"]
    with open(FIND_PUBLIC_BODIES_PATH) as f:
        public_bodies = json.load(f)["public_bodies"]

    body_slug_lookup = build_body_slug_lookup(public_bodies)
    records = [build_record(r, body_slug_lookup) for r in lil_records]

    jsonld_data = transform_to_jsonld(records)
    fieldnames, rows = transform_to_csv_rows(records)
    changed = publish(jsonld_data, fieldnames, rows)
    if changed:
        copy_to_latest()
        print(f"Transformed {len(records)} lobbying.ie links to JSON-LD and CSV (content changed, dct:modified updated)")
    else:
        print(f"Transformed {len(records)} lobbying.ie links to JSON-LD and CSV (no content change, dct:modified untouched)")


if __name__ == "__main__":
    main()
    from scripts.build_status import refresh_status

    refresh_status()
