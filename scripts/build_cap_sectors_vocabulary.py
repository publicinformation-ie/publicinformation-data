#!/usr/bin/env python3
"""Publish the `cap-sectors` vocabulary from the curated sector file.

The source of truth is `pipelines/actions_pipeline/cap_sectors.yml`. This script
writes `public/vocabularies/cap-sectors.csv` and its CSVW descriptor from it, so
the published terms cannot drift from the codes the pipeline writes into the
`sector` column of `actions.csv`.

Usage:
    uv run python scripts/build_cap_sectors_vocabulary.py          # write
    uv run python scripts/build_cap_sectors_vocabulary.py --check  # exit 1 on drift
"""
import argparse
import csv
import io
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "pipelines" / "actions_pipeline"))

from cap_sectors import load_sectors  # noqa: E402

SCHEME_URI = "https://data.publicinformation.ie/ns/cap-sector"
VOCAB_DIR = REPO_ROOT / "public" / "vocabularies"
CSV_PATH = VOCAB_DIR / "cap-sectors.csv"
CSVW_PATH = VOCAB_DIR / "cap-sectors.csv-metadata.json"
FIELDS = ["uri", "notation", "name", "description", "reference_prefixes"]

CSVW = {
    "@context": "http://www.w3.org/ns/csvw",
    "url": "cap-sectors.csv",
    "tableSchema": {
        "columns": [
            {"name": "uri", "titles": "URI", "datatype": "uri",
             "description": "Persistent URI for this sector term"},
            {"name": "notation", "titles": "Notation", "datatype": "string",
             "description": "Short code for the sector, as published in the `sector` column of actions.csv"},
            {"name": "name", "titles": "Name", "datatype": "string",
             "description": "Sector name as the Climate Action Plan prints it"},
            {"name": "description", "titles": "Description", "datatype": "string",
             "description": "What the term covers and which action references it labels"},
            {"name": "reference_prefixes", "titles": "Reference prefixes",
             "datatype": "string", "separator": ";",
             "description": "Two-letter prefixes of the action references that carry this sector (`TR` for `TR/25/1`), separated by `;`"},
        ],
        "primaryKey": "uri",
        "aboutUrl": "{uri}",
    },
}


def build_rows() -> list:
    rows = []
    for sector in load_sectors():
        prefixes = ";".join(sector["prefixes"])
        rows.append({
            "uri": f"{SCHEME_URI}#{sector['code']}",
            "notation": sector["code"],
            "name": sector["name"],
            "description": (f"The {sector['name']} sector of the Climate Action Plan. "
                            f"Labels every action whose reference starts with {prefixes}."
                            if len(sector["prefixes"]) == 1 else
                            f"The {sector['name']} sector of the Climate Action Plan. "
                            f"Labels every action whose reference starts with one of "
                            f"{', '.join(sector['prefixes'])}."),
            "reference_prefixes": prefixes,
        })
    return rows


def render_csv() -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(build_rows())
    return buffer.getvalue()


def render_csvw() -> str:
    return json.dumps(CSVW, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="Exit 1 when the published files differ from the source")
    args = parser.parse_args()
    wanted = {CSV_PATH: render_csv(), CSVW_PATH: render_csvw()}
    if args.check:
        stale = [p.name for p, text in wanted.items()
                 if not p.is_file() or p.read_text(encoding="utf-8") != text]
        if stale:
            print(f"Out of date: {', '.join(stale)}. Run scripts/build_cap_sectors_vocabulary.py.",
                  file=sys.stderr)
            return 1
        print("cap-sectors vocabulary is up to date")
        return 0
    for path, text in wanted.items():
        path.write_text(text, encoding="utf-8")
    print(f"Wrote {len(build_rows())} sector term(s) to {CSV_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
