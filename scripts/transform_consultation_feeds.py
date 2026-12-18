#!/usr/bin/env python3
"""Publish the Consultation Feeds dataset from the hand-kept register.

Input: reference/consultation-feeds/feeds.csv (one row per council that
publishes a working consultation RSS feed), validated against the slugs
published in public/latest/public-bodies/public-bodies.csv.
Output: JSON-LD, CSV and OPML under public/v1.0.0/consultation-feeds/,
copied to public/latest/consultation-feeds/ on a content change.

Fails closed: an unknown body slug, a duplicate council or feed, an empty
field, a non-HTTPS URL, an invalid checked_on date or an unknown platform
stops the transform rather than being guessed or dropped.

Usage: uv run python scripts/transform_consultation_feeds.py
"""
import csv
import os
import shutil
import sys
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (REPO_ROOT, REPO_ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from src.lib.body_refs import BASE_URI, body_uri
from src.lib.dataset_publish import render_csv, render_jsonld, stamp_if_changed
from src.lib.public_links import absolutize_readme

REGISTER_PATH = Path("reference/consultation-feeds/feeds.csv")
PUBLIC_BODIES_CSV = Path("public/latest/public-bodies/public-bodies.csv")
OUTPUT_DIR = "public/v1.0.0/consultation-feeds"
LATEST_DIR = "public/latest/consultation-feeds"
PUBLIC_DIR = REPO_ROOT / "public"
JSONLD_OUTPUT_PATH = f"{OUTPUT_DIR}/consultation-feeds.jsonld"
CSV_OUTPUT_PATH = f"{OUTPUT_DIR}/consultation-feeds.csv"
OPML_OUTPUT_PATH = f"{OUTPUT_DIR}/consultation-feeds.opml"
TTL_PATH = "public/catalog/dataset-consultation-feeds.ttl"

REGISTER_FIELDNAMES = ["public_body_slug", "consultation_url", "feed_url", "platform", "checked_on"]
FIELDNAMES = ["id", "public_body", "consultation_url", "feed_url", "platform", "checked_on"]
PLATFORMS = {"civiq", "wordpress"}


def load_register(path=REGISTER_PATH):
    """Read the hand-kept register, failing on any malformed row."""
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != REGISTER_FIELDNAMES:
            raise ValueError(
                f"{path}: header must be {REGISTER_FIELDNAMES}, got {reader.fieldnames}"
            )
        rows = []
        for line, raw in enumerate(reader, start=2):
            row = {k: (raw.get(k) or "").strip() for k in REGISTER_FIELDNAMES}
            for field in REGISTER_FIELDNAMES:
                if not row[field]:
                    raise ValueError(f"{path}:{line}: empty {field}")
            for field in ("consultation_url", "feed_url"):
                if not row[field].startswith("https://"):
                    raise ValueError(f"{path}:{line}: {field} is not an https URL: {row[field]!r}")
            try:
                date.fromisoformat(row["checked_on"])
            except ValueError:
                raise ValueError(f"{path}:{line}: checked_on is not an ISO date: {row['checked_on']!r}")
            rows.append(row)
    if not rows:
        raise ValueError(f"{path}: no rows")
    return rows


def load_public_bodies(path=PUBLIC_BODIES_CSV):
    """Map permanent body slug -> display name from the published dataset."""
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or "slug" not in reader.fieldnames or "name" not in reader.fieldnames:
            raise ValueError(
                f"{path}: expected slug/name columns (is this a Git LFS pointer? "
                "run `git lfs pull -I public/latest/public-bodies/public-bodies.csv`)"
            )
        bodies = {}
        for row in reader:
            slug = (row.get("slug") or "").strip()
            if slug:
                bodies[slug] = (row.get("name") or "").strip()
    return bodies


def build_record(row, body_names):
    """Build one consultation-feed record from a register row.

    Raises for an unknown slug or platform and for duplicate councils/feeds
    rather than guessing or silently dropping the row.
    """
    slug = row["public_body_slug"]
    if slug not in body_names:
        raise ValueError(f"Unknown public_body_slug (not in public-bodies dataset): {slug!r}")
    if row["platform"] not in PLATFORMS:
        raise ValueError(f"{slug}: unknown platform {row['platform']!r} (expected one of {sorted(PLATFORMS)})")
    return {
        "@id": f"{BASE_URI}/consultation-feeds/{slug}",
        "@type": "cf:ConsultationFeed",
        "public_body": body_uri(slug),
        "consultation_url": row["consultation_url"],
        "feed_url": row["feed_url"],
        "platform": row["platform"],
        "checked_on": row["checked_on"],
    }


def build_records(rows, body_names):
    seen_slugs, seen_feeds = set(), set()
    records = []
    for row in rows:
        slug = row["public_body_slug"]
        if slug in seen_slugs:
            raise ValueError(f"Duplicate public_body_slug in register: {slug!r}")
        if row["feed_url"] in seen_feeds:
            raise ValueError(f"Duplicate feed_url in register: {row['feed_url']!r}")
        seen_slugs.add(slug)
        seen_feeds.add(row["feed_url"])
        records.append(build_record(row, body_names))
    return records


def transform_to_jsonld(records):
    """Wrap records in a single top-level @context + @graph document."""
    return {
        "@context": {
            "@vocab": "https://schema.org/",
            "cf": f"{BASE_URI}/ns/cf#",
            "dct": "http://purl.org/dc/terms/",
            "public_body": {"@id": "cf:publicBody", "@type": "@id"},
        },
        "@graph": records,
    }


def transform_to_csv_rows(records):
    """Flatten records into CSV rows."""
    rows = [{
        "id": r["@id"],
        "public_body": r["public_body"],
        "consultation_url": r["consultation_url"],
        "feed_url": r["feed_url"],
        "platform": r["platform"],
        "checked_on": r["checked_on"],
    } for r in records]
    return FIELDNAMES, rows


def render_opml(records, body_names):
    """Render an OPML 2.0 subscription list: one outline per feed, titled
    with the council's name so a reader importing all 26 can tell them apart."""
    opml = ET.Element("opml", {"version": "2.0"})
    head = ET.SubElement(opml, "head")
    ET.SubElement(head, "title").text = "Irish council consultation feeds"
    body = ET.SubElement(opml, "body")
    for record in records:
        slug = record["@id"].rsplit("/", 1)[-1]
        name = body_names.get(slug)
        if not name:
            raise ValueError(f"No council name for slug {slug!r} (needed for the OPML outline)")
        ET.SubElement(body, "outline", {
            "text": name,
            "title": name,
            "type": "rss",
            "xmlUrl": record["feed_url"],
            "htmlUrl": record["consultation_url"],
        })
    ET.indent(opml, space="  ")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            + ET.tostring(opml, encoding="unicode") + "\n").encode("utf-8")


def copy_to_latest():
    """Copy the versioned output directory to latest/ as a build-time snapshot.
    Not a symlink: static hosts and various git checkout paths don't reliably
    serve/preserve symlinks. Data links in the copied README are made absolute
    so they resolve on GitHub, where the data files are LFS pointers."""
    shutil.copytree(OUTPUT_DIR, LATEST_DIR, dirs_exist_ok=True)
    absolutize_readme(Path(LATEST_DIR) / "README.md", PUBLIC_DIR)


def publish(
    jsonld_data, fieldnames, rows, opml_bytes,
    jsonld_path=Path(JSONLD_OUTPUT_PATH), csv_path=Path(CSV_OUTPUT_PATH),
    opml_path=Path(OPML_OUTPUT_PATH), ttl_path=Path(TTL_PATH),
):
    """Write jsonld/csv/opml and stamp dct:modified only if content changed."""
    generated = {
        Path(jsonld_path): render_jsonld(jsonld_data),
        Path(csv_path): render_csv(fieldnames, rows),
        Path(opml_path): opml_bytes,
    }
    return stamp_if_changed(Path(ttl_path), list(generated), generated)


def main():
    os.chdir(REPO_ROOT)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    body_names = load_public_bodies()
    records = build_records(load_register(), body_names)
    jsonld_data = transform_to_jsonld(records)
    fieldnames, rows = transform_to_csv_rows(records)
    changed = publish(jsonld_data, fieldnames, rows, render_opml(records, body_names))
    if changed:
        copy_to_latest()
        print(f"Transformed {len(records)} consultation feeds to JSON-LD, CSV and OPML (content changed, dct:modified updated)")
    else:
        print(f"Transformed {len(records)} consultation feeds to JSON-LD, CSV and OPML (no content change, dct:modified untouched)")


if __name__ == "__main__":
    main()
    from scripts.build_status import refresh_status

    refresh_status()
