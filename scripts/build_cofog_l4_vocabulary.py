#!/usr/bin/env python3
"""Build the COFOG 1999 level 4 extension vocabulary from its grouping table.

Usage:
    uv run python scripts/build_cofog_l4_vocabulary.py
    uv run python scripts/build_cofog_l4_vocabulary.py --check

An extension publishes project-defined terms beneath COFOG 1999 classes. The
first extension is ``cofog-1999-x-transport``; its terms are the transport level 4
groupings, read from ``reference/cofog-l4/transport_groupings.csv``,
so the vocabulary never holds a second hand-edited copy of the labels, anchors
or statuses.

Writes ``public/vocabularies/cofog-1999-x-<subject>.{json,csv,csv-metadata.json,ttl}``
and the resolver page ``public/ns/cofog-1999-x-<subject>/index.html``. The DCAT
record is hand-written; its ``dct:modified`` is restamped through
``src/lib/dataset_publish.stamp_if_changed`` only when a distribution changes.

Validation is fail closed: every anchor must exist in the published COFOG 1999
vocabulary and be a class, every notation must be a four-segment code or the
reserved ``x-none``, and notations must be unique. Every output is built in
memory before anything is written, so an invalid table changes no file.

With --check the script builds the same bytes and compares them with the
committed files, exiting non-zero and naming any file that differs. It never
writes.
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.lib.cofog_l4 import (  # noqa: E402
    EXTENSION_PREFIX,
    TRANSPORT_SUBJECT,
    check_subject,
    extension_namespace,
    term_uri,
)
from src.lib.dataset_publish import stamp_if_changed  # noqa: E402

SUBJECT = TRANSPORT_SUBJECT
NAME = f"{EXTENSION_PREFIX}{SUBJECT}"
VERSION = "0.1.0"

MASTER = REPO / "reference" / "cofog-l4" / "transport_groupings.csv"
COFOG = REPO / "public" / "vocabularies" / "cofog-1999.json"
OUT_DIR = REPO / "public" / "vocabularies"
NS_DIR = REPO / "public" / "ns" / NAME
CATALOG = REPO / "public" / "catalog" / f"dataset-{NAME}.ttl"

BASE = "https://data.publicinformation.ie"
NAMESPACE = extension_namespace(SUBJECT)
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
TITLE = "COFOG 1999 level 4 extension: transport"
ACTIVITY_NAMESPACE = f"{BASE}/ns/transport-activity"
COFOG_NAMESPACE = f"{BASE}/ns/cofog"
COFOG_DATASET = f"{BASE}/dataset/cofog-1999"
RACI_README = f"{BASE}/latest/transport-raci/README.md"

GROUPING_FIELDS: list[str] = [
    "grouping_id", "name", "cofog_class", "cofog_status", "status", "l4_code",
]

NO_ANCHOR = "x-none"
PLACEMENTS = {"confirmed", "candidate", ""}
STATUSES = {"active", "retired"}

CSV_FIELDS = ["uri", "notation", "name", "description"]
CSV_COLUMNS = [
    {"name": "uri", "titles": "URI", "datatype": "uri",
     "description": "Persistent URI for this term"},
    {"name": "notation", "titles": "Notation", "datatype": "string",
     "description": "Four-segment level 4 notation, or x-none when unanchored"},
    {"name": "name", "titles": "Name", "datatype": "string",
     "description": "Human-readable name"},
    {"name": "description", "titles": "Description", "datatype": "string",
     "description": "The COFOG anchor, placement status and definition source"},
]

PROVENANCE = (
    "Project-defined level 4 terms compiled by PublicInformation.ie. These are "
    "not official COFOG terms; the official classes they extend are published "
    "in the COFOG 1999 vocabulary."
)


def load_groupings(path: Path = MASTER) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != GROUPING_FIELDS:
            raise ValueError(
                f"{path.name} header is {reader.fieldnames!r}, expected "
                f"{GROUPING_FIELDS!r}")
        return list(reader)


def load_cofog(path: Path = COFOG) -> dict[str, dict[str, str]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {concept["code"]: concept for concept in payload["concepts"]}


def validate(
    groupings: list[dict[str, str]],
    cofog: dict[str, dict[str, str]],
) -> list[dict[str, str]]:
    """Validate the master rows and return them sorted by notation."""
    check_subject(SUBJECT)
    seen: dict[str, str] = {}
    for grouping in groupings:
        key = grouping["grouping_id"]
        if not grouping["name"].strip():
            raise ValueError(f"grouping {key!r} has no name")
        if grouping["status"] not in STATUSES:
            raise ValueError(
                f"grouping {key!r} has unknown status {grouping['status']!r}")
        if grouping["cofog_status"] not in PLACEMENTS:
            raise ValueError(
                f"grouping {key!r} has unknown placement "
                f"{grouping['cofog_status']!r}")
        code = grouping.get("l4_code", "")
        if not code:
            raise ValueError(f"grouping {key!r} has no level 4 code")
        if code in seen:
            raise ValueError(
                f"grouping {key!r} and {seen[code]!r} both use the notation "
                f"{code!r}")
        seen[code] = key
        anchor = grouping["cofog_class"]
        if anchor:
            concept = cofog.get(anchor)
            if concept is None:
                raise ValueError(
                    f"grouping {key!r} anchor {anchor!r} is not in the "
                    "published COFOG vocabulary")
            if concept["level"] != "class":
                raise ValueError(
                    f"grouping {key!r} anchor {anchor!r} is a "
                    f"{concept['level']}, not a class")
            if not grouping["cofog_status"]:
                raise ValueError(
                    f"grouping {key!r} has an anchor but no placement status")
            if not code.startswith(f"{anchor}.") or code.count(".") != 3:
                raise ValueError(
                    f"grouping {key!r} notation {code!r} is not "
                    f"<anchor>.<n> for anchor {anchor!r}")
        else:
            if grouping["cofog_status"]:
                raise ValueError(
                    f"grouping {key!r} has a placement but no anchor")
            if code != NO_ANCHOR:
                raise ValueError(
                    f"grouping {key!r} has no anchor and must carry "
                    f"{NO_ANCHOR!r}, not {code!r}")
    return sorted(groupings, key=lambda grouping: grouping["l4_code"])


def _description(grouping: dict[str, str],
                 cofog: dict[str, dict[str, str]]) -> str:
    source = "defined by PublicInformation.ie"
    anchor = grouping["cofog_class"]
    if anchor:
        text = (f"Level 4 extension of COFOG 1999 class {anchor} "
                f"({cofog[anchor]['label']}), {source}.")
    else:
        text = f"Level 4 extension of COFOG 1999 with no anchor, {source}."
    if grouping["cofog_status"] == "candidate":
        text += " Placement is a candidate."
    if grouping["status"] == "retired":
        text += " Retired."
    return text


def concept_fields(grouping: dict[str, str],
                   cofog: dict[str, dict[str, str]]) -> dict[str, Any]:
    anchor = grouping["cofog_class"]
    return {
        "uri": term_uri(SUBJECT, grouping["l4_code"]),
        "notation": grouping["l4_code"],
        "name": grouping["name"],
        "description": _description(grouping, cofog),
        "grouping_id": grouping["grouping_id"],
        "anchor": anchor,
        "anchor_level": cofog[anchor]["level"] if anchor else None,
        "placement": grouping["cofog_status"] or "none",
        "status": grouping["status"],
        "exact_match": f"{ACTIVITY_NAMESPACE}#{grouping['grouping_id']}",
    }


def build(groupings: list[dict[str, str]],
          cofog: dict[str, dict[str, str]]) -> dict[Path, bytes]:
    rows = validate(groupings, cofog)
    concepts = [concept_fields(grouping, cofog) for grouping in rows]

    scheme = {
        "title": TITLE,
        "version": VERSION,
        "namespace": f"{NAMESPACE}#",
        "license": LICENSE,
        "subject": SUBJECT,
        "extends": COFOG_DATASET,
        "source": str(MASTER.relative_to(REPO)),
        "definition": PROVENANCE,
    }
    payload = {"scheme": scheme, "concepts": concepts}
    json_bytes = (json.dumps(payload, indent=2, ensure_ascii=False)
                  + "\n").encode("utf-8")

    csv_bytes = _build_csv(concepts)
    metadata_bytes = (json.dumps({
        "@context": "http://www.w3.org/ns/csvw",
        "url": f"{NAME}.csv",
        "tableSchema": {"columns": CSV_COLUMNS, "primaryKey": "uri",
                        "aboutUrl": "{uri}"},
    }, indent=2) + "\n").encode("utf-8")

    ttl_bytes = _build_turtle(concepts).encode("utf-8")
    html_bytes = _build_resolver(concepts).encode("utf-8")

    return {
        OUT_DIR / f"{NAME}.json": json_bytes,
        OUT_DIR / f"{NAME}.csv": csv_bytes,
        OUT_DIR / f"{NAME}.csv-metadata.json": metadata_bytes,
        OUT_DIR / f"{NAME}.ttl": ttl_bytes,
        NS_DIR / "index.html": html_bytes,
    }


def _build_csv(concepts: list[dict[str, Any]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS)
    writer.writeheader()
    for concept in concepts:
        writer.writerow({
            "uri": concept["uri"],
            "notation": concept["notation"],
            "name": concept["name"],
            "description": concept["description"],
        })
    return buffer.getvalue().encode("utf-8")


def _turtle_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _build_turtle(concepts: list[dict[str, Any]]) -> str:
    scheme_ref = f"<{NAMESPACE}>"
    lines = [
        "@prefix dct: <http://purl.org/dc/terms/> .",
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .",
        "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .",
        "",
        f"{scheme_ref}",
        "    a skos:ConceptScheme ;",
        f'    dct:title "{_turtle_string(TITLE)}"@en ;',
        f"    dct:license <{LICENSE}> ;",
        f"    dct:relation <{COFOG_DATASET}> ;",
        f"    dct:description \"{_turtle_string(PROVENANCE)}\"@en ;",
        f'    owl:versionInfo "{VERSION}" .',
        "",
    ]
    for concept in concepts:
        lines.append(f"<{concept['uri']}>")
        lines.append("    a skos:Concept ;")
        lines.append(f'    skos:notation "{concept["notation"]}" ;')
        lines.append(
            f"    skos:prefLabel \"{_turtle_string(concept['name'])}\"@en ;")
        lines.append(
            f"    skos:exactMatch <{concept['exact_match']}> ;")
        if concept["placement"] == "confirmed":
            lines.append(
                f"    skos:broader <{COFOG_NAMESPACE}#{concept['anchor']}> ;")
        elif concept["placement"] == "candidate":
            lines.append(
                f"    skos:related <{COFOG_NAMESPACE}#{concept['anchor']}> ;")
        lines.append(f"    skos:inScheme {scheme_ref} .")
        lines.append("")
    return "\n".join(lines)


def _build_resolver(concepts: list[dict[str, Any]]) -> str:
    rows = "\n".join(
        "  <tr>"
        f'<td><a href="{html.escape(concept["uri"])}">'
        f'{html.escape(concept["notation"])}</a></td>'
        f'<td>{html.escape(concept["name"])}</td>'
        f'<td>{html.escape(concept["anchor"] or "none")}</td>'
        f'<td>{html.escape(concept["placement"])}</td>'
        "</tr>"
        for concept in concepts)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{html.escape(TITLE)} — PublicInformation.ie</title>
<link rel="alternate" type="application/json" title="{html.escape(TITLE)} (JSON)" href="../../vocabularies/{NAME}.json">
<link rel="alternate" type="text/csv" title="{html.escape(TITLE)} (CSV)" href="../../vocabularies/{NAME}.csv">
<link rel="describedby" type="application/ld+json" title="{html.escape(TITLE)} (CSVW metadata)" href="../../vocabularies/{NAME}.csv-metadata.json">
<link rel="alternate" type="text/turtle" title="{html.escape(TITLE)} (Turtle)" href="../../vocabularies/{NAME}.ttl">
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
         max-width: 64rem; margin: 2rem auto; padding: 0 1rem; color: #1a1a1a; line-height: 1.6; }}
  h1 {{ font-size: 1.6rem; }}
  p.lead {{ font-size: 1.05rem; color: #333; }}
  a {{ color: #0645ad; text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  table {{ border-collapse: collapse; margin: 1rem 0; width: 100%; }}
  th, td {{ text-align: left; padding: 0.4rem 0.6rem; border-bottom: 1px solid #ddd;
           font-size: 0.95em; vertical-align: top; }}
  th {{ color: #555; font-weight: 600; }}
  code {{ background: #f2f2f2; padding: 0.1em 0.35em; border-radius: 3px; }}
</style>
</head>
<body>
<h1>{html.escape(TITLE)}</h1>
<p class="lead">{len(concepts)} project-defined level 4 terms compiled by
PublicInformation.ie. They are <strong>not</strong> official COFOG terms: they
extend the classes published in the
<a href="../../vocabularies/cofog-1999.md">COFOG 1999 vocabulary</a> and carry
the groupings of the
<a href="../../latest/transport-raci/README.md">transport RACI dataset</a>.
Every term has the URI
<code>{html.escape(NAMESPACE)}#&lt;notation&gt;</code>.</p>

<h2>Downloads</h2>
<table>
  <tr><th>Format</th><th>File</th><th>Use it for</th></tr>
  <tr><td>JSON</td><td><a href="../../vocabularies/{NAME}.json">{NAME}.json</a></td>
      <td>The scheme and every term with its anchor, placement status and match.</td></tr>
  <tr><td>CSV</td><td><a href="../../vocabularies/{NAME}.csv">{NAME}.csv</a></td>
      <td>Spreadsheets and joins, one row per term; CSVW metadata in
      <a href="../../vocabularies/{NAME}.csv-metadata.json">{NAME}.csv-metadata.json</a>.</td></tr>
  <tr><td>Turtle</td><td><a href="../../vocabularies/{NAME}.ttl">{NAME}.ttl</a></td>
      <td>SKOS for linked-data tools.</td></tr>
</table>

<h2>Terms</h2>
<table>
  <tr><th>Notation</th><th>Name</th><th>COFOG anchor</th><th>Placement</th></tr>
{rows}
</table>

<h2>Versioning</h2>
<p>Version {html.escape(VERSION)}. The notation of a term never changes and is
never reused. A future COFOG revision gets a new vocabulary; these terms keep
their URIs.</p>
</body>
</html>
"""


def check(outputs: dict[Path, bytes]) -> list[Path]:
    return [path for path, data in outputs.items()
            if not path.exists() or path.read_bytes() != data]


def write(outputs: dict[Path, bytes]) -> bool:
    for path in outputs:
        path.parent.mkdir(parents=True, exist_ok=True)
    if CATALOG.exists():
        return stamp_if_changed(CATALOG, list(outputs), outputs)
    for path, data in outputs.items():
        path.write_bytes(data)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="compare the committed files with what this "
                             "script would write, without writing")
    args = parser.parse_args(argv)

    outputs = build(load_groupings(), load_cofog())
    if args.check:
        differing = check(outputs)
        if differing:
            for path in differing:
                print(f"differing: {path}", file=sys.stderr)
            return 1
        print(f"{NAME}: all distributions match")
        return 0

    if write(outputs):
        print(f"Wrote {NAME} to {OUT_DIR} and {NS_DIR}")
    else:
        print(f"{NAME}: unchanged, nothing written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
