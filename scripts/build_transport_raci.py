#!/usr/bin/env python3
"""Build the transport RACI vocabularies and dataset.

Usage:
    uv run python scripts/build_transport_raci.py
    uv run python scripts/build_transport_raci.py --check

One generator writes every published output from the committed master under
``reference/transport-raci/``:

    public/vocabularies/transport-stage.{json,csv,csv-metadata.json,ttl,md}
    public/vocabularies/transport-activity.{json,csv,csv-metadata.json,ttl,md}
    public/vocabularies/transport-raci-party.{json,csv,csv-metadata.json,ttl,md}
    public/vocabularies/raci-evidence-level.{json,csv,csv-metadata.json,ttl,md}
    public/ns/<vocabulary>/index.html
    public/vocabularies/management-function.{json,csv,csv-metadata.json,ttl,md}
    public/latest/transport-raci/ and public/v<VERSION>/transport-raci/,
        including stage-crosswalk.{csv,csv-metadata.json,json,md}
    public/catalog/dataset-transport-raci.ttl

Validation is fail closed: the generator validates the master, checks the leak
rules and builds everything in memory before writing. Writes go through
``stamp_if_changed``. ``--check`` compares the committed files with the built
bytes, names every differing file and exits non-zero.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any, Callable

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.lib.dataset_publish import stamp_if_changed  # noqa: E402
from src.lib.cofog_l4 import TRANSPORT_SUBJECT, term_uri  # noqa: E402
from src.lib.public_links import absolutize_data_links  # noqa: E402
from src.lib.transport_raci import (  # noqa: E402
    ASSESSED,
    NOT_ASSESSED,
    generate_rows,
    load_master,
    validate,
)
from src.lib.transport_raci.crosswalk import (  # noqa: E402
    Crosswalk,
    load_crosswalk,
    validate_crosswalk,
)
from src.lib.transport_raci.crosswalk_publish import (  # noqa: E402
    CROSSWALK_FIELDS,
    crosswalk_json,
    crosswalk_markdown,
    crosswalk_rows,
)
from src.lib.transport_raci.validate import (  # noqa: E402
    ACTIVITY_STATUSES,
    COFOG_PATH,
    COFOG_STATUSES,
    ROLES,
)
from src.lib.transport_raci.model import (  # noqa: E402
    INTERNAL_REF,
    LEAK_REF,
    MASTER_DIR,
    AssignmentRole,
    Grouping,
    Master,
    Party,
)

VERSION = "0.17.0"
BASE = "https://data.publicinformation.ie"
NS = f"{BASE}/ns"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
DATASET_ID = f"{BASE}/dataset/transport-raci"
VOCAB_DIR = REPO / "public" / "vocabularies"
NS_DIR = REPO / "public" / "ns"
LATEST_DIR = REPO / "public" / "latest" / "transport-raci"
VERSION_DIR = REPO / "public" / f"v{VERSION}" / "transport-raci"
CATALOG = REPO / "public" / "catalog" / "dataset-transport-raci.ttl"
MASTER = MASTER_DIR
MEATH_URI = f"{BASE}/body/meath-county-council"
# The contact published in every DCAT record (see dataset-public-body-actions.ttl).
CONTACT_EMAIL = "dave@publicinformation.ie"
PUBLIC_BODIES_DATASET = f"{BASE}/dataset/public-bodies"
COFOG_DATASET = f"{BASE}/dataset/cofog-1999"


def l4_uri(grouping: Grouping) -> str:
    """The level 4 extension term for a grouping.

    The extension vocabulary is generated from the same master, so this URI is
    computed from the pattern module rather than read from its published files.
    """
    return term_uri(TRANSPORT_SUBJECT, grouping.l4_code)
MEATH_SCOPE = (
    "The assignments have been analysed for Meath County Council only. They "
    "may differ for other councils. Meath is in the Greater Dublin Area.")

# Both patterns are defined once in the model; see INTERNAL_REF there.
LEAK = LEAK_REF
NOTE_LEAK = INTERNAL_REF
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

CSV_FIELDS = ["uri", "notation", "name", "description"]
CSV_COLUMNS = [
    {"name": "uri", "titles": "URI", "datatype": "uri",
     "description": "Persistent URI for this term"},
    {"name": "notation", "titles": "Notation", "datatype": "string",
     "description": "Short notation used in the dataset"},
    {"name": "name", "titles": "Name", "datatype": "string",
     "description": "Human-readable name"},
    {"name": "description", "titles": "Description", "datatype": "string",
     "description": "Meaning of the term"},
]

VOCABULARIES = {
    "transport-stage": "Transport lifecycle stages",
    "transport-activity": "Transport activities and L4 groupings",
    "transport-raci-party": "Transport RACI parties",
    "raci-evidence-level": "RACI evidence levels",
    "management-function": "Management functions",
}

FUNCTION_SOURCE = "https://doi.org/10.4324/9781315620947"
SCHEME_NOTES = {
    "transport-stage": (
        "Not every term is a step in a sequence. Some are project steps. "
        "Others, such as enforcement, are continuing functions."),
    "management-function": (
        "These seven functions come from a published framework, not an "
        "official standard: Ferrazzi and Rohdewohld, Emerging Practices in "
        "Intergovernmental Functional Assignment (2017), Table 4.1, adapted "
        f"there from GTZ (2009), {FUNCTION_SOURCE}. The definitions are "
        "written by PublicInformation.ie."),
}

TABLE_DOCS = {
    "assignments": "One line per assessed activity × stage assignment.",
    "assignment-roles": "One line per role (R, A, C or I) and party, with the evidence for that role.",
    "assignment-sources": "The source IDs cited by each assignment.",
    "variants": "The variant labels used on assignments.",
    "sources": "Citations and URLs for every source cited.",
    "boundary-rules": "The boundary rules used to allocate decisions to stages.",
    "rows": "Every activity × stage row with its coverage state.",
    "raci-wide": "A generated reading view, one line per assignment.",
    "stage-crosswalk": (
        "One line per link between a term in an outside framework and a "
        "lifecycle stage, including terms with no equivalent."),
}

NO_LOCAL_AUTHORITY_ROLE_DOC = (
    "Derived. false: a council organ holds a role. true: the "
    "line has an Accountable party and no council organ holds "
    "any role. unknown (null): it is not established who is "
    "Accountable on the line; it does not mean the council has "
    "no role.")
ROLE_EVIDENCE_DOC = (
    "Evidence for this role. It is the evidence of the assignment line "
    "unless a ruling set a different evidence for this role.")


GROUPING_ID_DOC = "ID of the primary grouping of the transport activity."
L4_CODE_DOC = (
    "Level 4 notation of the primary grouping: a four-segment code such as "
    "04.5.1.1 in the cofog-1999-x-transport vocabulary. The reserved value "
    "x-none means the grouping has no COFOG anchor; it is not a COFOG code.")
L4_LABEL_DOC = (
    "Name of the level 4 term of the primary grouping, from the "
    "cofog-1999-x-transport vocabulary.")
COFOG_CODE_DOC = ("COFOG 1999 class of the primary grouping, as in the "
                  "cofog-1999 vocabulary. Empty when the grouping has no "
                  "COFOG class.")
COFOG_LABEL_DOC = ("Label of the COFOG 1999 class, from the cofog-1999 "
                   "vocabulary. Empty when the grouping has no COFOG class.")


def _doc(description: str, datatype: str = "string", required: bool = False,
         **extra: Any) -> dict[str, Any]:
    return {"description": description, "datatype": datatype,
            "required": required, **extra}


COLUMN_DOCS: dict[str, dict[str, dict[str, Any]]] = {
    "assignments": {
        "assignment_id": _doc(
            "Identifier of the assessed line: the activity ID and stage ID "
            "joined by a full stop, with a variant suffix where there is one.",
            required=True),
        "activity": _doc(
            "URI of the transport activity in the transport-activity "
            "vocabulary.", "uri", True),
        "stage": _doc(
            "URI of the lifecycle stage in the transport-stage vocabulary.",
            "uri", True),
        "variant": _doc(
            "ID of the variant this line records, as listed in variants.csv. "
            "Empty when the line is not a variant."),
        "applies_to": _doc(
            "URI of the public body the line was assessed for.", "uri", True),
        "evidence": _doc(
            "URI of the evidence level of the line, in the "
            "raci-evidence-level vocabulary.", "uri", True),
        "public_note": _doc(
            "Short public note on the line. Empty when there is none."),
    },
    "assignment-roles": {
        "assignment_id": _doc(
            "ID of the assessed line this role belongs to, as in "
            "assignments.csv.", required=True),
        "role": _doc(
            "RACI role: R (Responsible), A (Accountable), C (Consulted) "
            "or I (Informed).", required=True),
        "party": _doc(
            "URI of the party holding the role, in the transport-raci-party "
            "vocabulary.", "uri", True),
        "qualifier": _doc(
            "Optional wording that narrows the role. Empty when there is "
            "none."),
        "evidence": _doc(ROLE_EVIDENCE_DOC, "uri", True),
    },
    "assignment-sources": {
        "assignment_id": _doc(
            "ID of the assessed line, as in assignments.csv.", required=True),
        "source_id": _doc(
            "ID of a source cited by the line, as in sources.csv.",
            required=True),
    },
    "variants": {
        "variant_id": _doc(
            "Identifier of the variant, used in assignments.csv.",
            required=True),
        "label": _doc("Plain label of the variant.", required=True),
        "description": _doc("Description of the variant.", required=True),
    },
    "sources": {
        "source_id": _doc("Identifier of the source.", required=True),
        "citation": _doc("Citation of the source.", required=True),
        "urls": _doc(
            "One or more URLs for the source, separated by a semicolon.",
            required=True, separator=";"),
    },
    "boundary-rules": {
        "rule_id": _doc("Identifier of the boundary rule.", required=True),
        "rule": _doc(
            "Text of the rule used to allocate decisions to stages.",
            required=True),
    },
    "rows": {
        "row_id": _doc(
            "Identifier of the row: the activity ID and stage ID joined by "
            "a full stop.", required=True),
        "activity": _doc(
            "URI of the transport activity in the transport-activity "
            "vocabulary.", "uri", True),
        "stage": _doc(
            "URI of the lifecycle stage in the transport-stage vocabulary.",
            "uri", True),
        "grouping_id": _doc(GROUPING_ID_DOC, required=True),
        "cofog_code": _doc(COFOG_CODE_DOC),
        "cofog_label": _doc(COFOG_LABEL_DOC),
        "l4_code": _doc(L4_CODE_DOC, required=True),
        "l4_label": _doc(L4_LABEL_DOC, required=True),
        "coverage": _doc(
            "Whether the row has been assessed: Assessed or Not assessed.",
            required=True),
        "assessed_lines": _doc(
            "Number of assessed lines on the row. Zero where the row is not "
            "assessed.", "integer", True),
    },
    "raci-wide": {
        "assignment_id": _doc(
            "ID of the assessed line, as in assignments.csv.", required=True),
        "row_id": _doc(
            "ID of the activity × stage row, as in rows.csv.", required=True),
        "activity_id": _doc("ID of the transport activity.", required=True),
        "activity": _doc("Plain name of the transport activity.",
                         required=True),
        "grouping_id": _doc(GROUPING_ID_DOC, required=True),
        "cofog_code": _doc(COFOG_CODE_DOC),
        "cofog_label": _doc(COFOG_LABEL_DOC),
        "l4_code": _doc(L4_CODE_DOC, required=True),
        "l4_label": _doc(L4_LABEL_DOC, required=True),
        "stage_id": _doc("ID of the lifecycle stage.", required=True),
        "stage": _doc("Plain name of the lifecycle stage.", required=True),
        "variant": _doc(
            "Label of the variant the line records. Empty when the line is "
            "not a variant."),
        "evidence": _doc(
            "Plain-language label of the evidence level of the line.",
            required=True),
        "jurisdiction": _doc(
            "Name of the public body the line was assessed for.",
            required=True),
        "R": _doc("Parties that are Responsible, separated by a semicolon. "
                  "Empty when none is published."),
        "A": _doc("Parties that are Accountable, separated by a semicolon. "
                  "Empty when none is published."),
        "C": _doc("Parties that are Consulted, separated by a semicolon. "
                  "Empty when none is published."),
        "I": _doc("Parties that are Informed, separated by a semicolon. "
                  "Empty when none is published."),
        "sources": _doc(
            "IDs of the sources cited by the line, separated by a semicolon, "
            "as in sources.csv. Empty when none is cited.", separator=";"),
        "public_note": _doc(
            "Short public note on the line. Empty when there is none."),
        "no_local_authority_role": _doc(
            NO_LOCAL_AUTHORITY_ROLE_DOC, "boolean", null="unknown"),
    },
    "stage-crosswalk": {
        "crosswalk_id": _doc(
            "Identifier of the line: the framework ID and term ID joined by a "
            "full stop, then a tilde and the stage ID, or none.",
            required=True),
        "framework_id": _doc("ID of the outside framework.", required=True),
        "framework": _doc("Name of the outside framework.", required=True),
        "edition": _doc("Edition of the framework that was checked.",
                        required=True),
        "term_id": _doc("ID of the term within its framework.", required=True),
        "term": _doc(
            "The term, following the framework's wording. Some are shortened; "
            "source_ref gives the full text.", required=True),
        "term_kind": _doc(
            "What sort of term it is in its framework, for example stage, "
            "gateway or status.", required=True),
        "comparison": _doc(
            "Their term against ours: same, wider, narrower, overlaps or "
            "none.", required=True),
        "stage_id": _doc(
            "ID of the matching lifecycle stage. Empty when there is no "
            "equivalent."),
        "stage": _doc(
            "Plain name of the matching stage. Empty when there is no "
            "equivalent."),
        "stage_uri": _doc(
            "URI of the matching stage in the transport-stage vocabulary. "
            "Empty when there is no equivalent.", "uri"),
        "source_ref": _doc("Where the term appears in the framework.",
                           required=True),
        "note": _doc("Note on the link. Empty when there is none."),
    },
}

FOREIGN_KEYS = {
    "assignments": [("variant", "variants.csv", "variant_id")],
    "assignment-roles": [("assignment_id", "assignments.csv", "assignment_id")],
    "assignment-sources": [
        ("assignment_id", "assignments.csv", "assignment_id"),
        ("source_id", "sources.csv", "source_id")],
    "raci-wide": [
        ("assignment_id", "assignments.csv", "assignment_id"),
        ("row_id", "rows.csv", "row_id")],
}

DATASET_TABLES = [
    "assignments", "assignment-roles", "assignment-sources", "variants",
    "sources", "boundary-rules", "rows", "raci-wide", "stage-crosswalk",
]


# ---------------------------------------------------------------------------
# Small serialisation helpers


def csv_bytes(header: list[str], rows: list[list[object]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def json_bytes(payload: Any) -> bytes:
    return (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def metadata_bytes(name: str, fields: list[str], primary_key: list[str],
                   uri_fields: set[str], table: str | None = None) -> bytes:
    """CSVW metadata. With ``table`` it is documented from TABLE_DOCS and
    COLUMN_DOCS, and a column with no entry is an error."""
    docs = COLUMN_DOCS.get(table, {}) if table else {}
    if table and table not in TABLE_DOCS:
        raise ValueError(f"table {table!r} has no TABLE_DOCS entry")
    columns: list[dict[str, Any]] = []
    for field in fields:
        column: dict[str, Any] = {
            "name": field,
            "titles": field.replace("_", " ").title(),
        }
        if table:
            if field not in docs:
                raise ValueError(
                    f"column {table}.{field} has no COLUMN_DOCS entry")
            doc = docs[field]
            column["datatype"] = doc["datatype"]
            column["dc:description"] = doc["description"]
            if doc.get("required"):
                column["required"] = True
            if "null" in doc:
                column["null"] = doc["null"]
            if "separator" in doc:
                column["separator"] = doc["separator"]
        else:
            column["datatype"] = "uri" if field in uri_fields else "string"
        columns.append(column)
    payload: dict[str, Any] = {
        "@context": "http://www.w3.org/ns/csvw",
        "url": name,
    }
    if table:
        payload["dc:description"] = TABLE_DOCS[table]
    payload["tableSchema"] = {
        "columns": columns,
        "primaryKey": primary_key if len(primary_key) > 1
        else primary_key[0],
    }
    if table and table in FOREIGN_KEYS:
        payload["tableSchema"]["foreignKeys"] = [
            {"columnReference": column,
             "reference": {"resource": resource,
                           "columnReference": target}}
            for column, resource, target in FOREIGN_KEYS[table]]
    if primary_key == ["uri"]:
        payload["tableSchema"]["aboutUrl"] = "{uri}"
    return json_bytes(payload)


def turtle_string(value: str) -> str:
    value = CONTROL_CHARS.sub(" ", value)
    return (value.replace("\\", "\\\\").replace('"', '\\"')
            .replace("\r", " ").replace("\n", " "))


def terms_for(
        master: Master, crosswalk: Crosswalk) -> dict[str, list[dict[str, Any]]]:
    """The five vocabularies as concept dicts."""
    groupings = master.groupings
    grouping_links: dict[str, list] = {}
    for link in master.activity_groupings:
        grouping_links.setdefault(link.activity_id, []).append(link)
    cofog_rows: dict[str, list] = {}
    for row in master.activity_cofog:
        cofog_rows.setdefault(row.activity_id, []).append(row)

    placements = crosswalk.placement_by_stage()
    stage_terms = []
    for stage in master.stages:
        placement = placements[stage.stage_id]
        function = placement.function_id or None
        stage_terms.append({
            "uri": f"{NS}/transport-stage#{stage.stage_id}",
            "notation": stage.stage_id,
            "name": stage.public_name,
            "description": stage.public_definition,
            "sort_order": stage.sort_order,
            "function": function,
            "function_uri": (
                f"{NS}/management-function#{function}" if function else None),
            "function_status": placement.status,
            "function_reason": placement.reason,
        })

    function_terms = [
        {
            "uri": f"{NS}/management-function#{item.function_id}",
            "notation": item.function_id,
            "name": item.name,
            "description": item.definition,
            "sort_order": item.sort_order,
        }
        for item in sorted(crosswalk.functions, key=lambda f: f.sort_order)
    ]

    grouping_terms = [
        {
            "uri": f"{NS}/transport-activity#{grouping.grouping_id}",
            "notation": grouping.grouping_id,
            "name": grouping.name,
            "description": (
                f"{grouping.name}. COFOG class {grouping.cofog_class} "
                f"({grouping.cofog_status})."
                if grouping.cofog_class else
                f"{grouping.name}. A cross-cutting grouping with no single "
                "COFOG class."),
            "kind": "grouping",
            "status": grouping.status,
            "cofog_class": grouping.cofog_class,
            "cofog_status": grouping.cofog_status,
            "l4_uri": l4_uri(grouping),
        }
        for grouping in groupings
    ]

    activity_terms = []
    for activity in master.activities:
        links = grouping_links.get(activity.activity_id, [])
        primary = next((link.grouping_id for link in links if link.is_primary), "")
        others = [link.grouping_id for link in links
                  if not link.is_primary and link.grouping_id != primary]
        described = activity.public_definition
        if activity.status != "active":
            described = f"{activity.status.capitalize()} activity. {described}"
        activity_terms.append({
            "uri": f"{NS}/transport-activity#{activity.activity_id}",
            "notation": activity.activity_id,
            "name": activity.public_name,
            "description": described,
            "kind": "activity",
            "status": activity.status,
            "primary_grouping": primary,
            "other_groupings": others,
            "cofog": [
                {"code": row.cofog_code, "status": row.status}
                for row in cofog_rows.get(activity.activity_id, [])
            ],
            "stages": [
                link.stage_id for link in master.activity_stages
                if link.activity_id == activity.activity_id
            ],
        })

    party_terms = [
        {
            "uri": f"{NS}/transport-raci-party#{party.party_id}",
            "notation": party.party_id,
            "name": party.public_name,
            "description": party.public_description or party.public_name,
            "kind": party.kind,
            "plain_label": party.plain_label,
            "public_body_uri": party.public_body_uri,
            "parent_party_id": party.parent_party_id,
        }
        for party in master.parties
    ]

    evidence_terms = [
        {
            "uri": f"{NS}/raci-evidence-level#{level.evidence_id}",
            "notation": level.evidence_id,
            "name": level.label,
            "description": level.definition,
            "plain_label": level.plain_label,
            "coverage_state": False,
        }
        for level in master.evidence_levels
    ]
    evidence_terms.append({
        "uri": f"{NS}/raci-evidence-level#not-assessed",
        "notation": "not-assessed",
        "name": "Not assessed",
        "description": (
            "A generated coverage state: the activity x stage row has no "
            "assessment. It is never stored on an assignment."),
        "plain_label": "Not yet assessed",
        "coverage_state": True,
    })

    return {
        "transport-stage": stage_terms,
        "transport-activity": grouping_terms + activity_terms,
        "transport-raci-party": party_terms,
        "raci-evidence-level": evidence_terms,
        "management-function": function_terms,
    }


# ---------------------------------------------------------------------------
# Vocabularies


def build_vocabularies(
        master: Master, crosswalk: Crosswalk) -> dict[Path, bytes]:
    outputs: dict[Path, bytes] = {}
    terms = terms_for(master, crosswalk)
    function_names = {item.function_id: item.name
                      for item in crosswalk.functions}
    for name, concepts in terms.items():
        title = VOCABULARIES[name]
        namespace = f"{NS}/{name}"
        payload = {
            "scheme": {
                "title": title,
                "version": VERSION,
                "namespace": f"{namespace}#",
                "license": LICENSE,
                "source": "reference/transport-raci",
            },
            "concepts": concepts,
        }
        outputs[VOCAB_DIR / f"{name}.json"] = json_bytes(payload)
        outputs[VOCAB_DIR / f"{name}.csv"] = csv_bytes(
            CSV_FIELDS,
            [[concept["uri"], concept["notation"], concept["name"],
              concept["description"]] for concept in concepts],
        )
        outputs[VOCAB_DIR / f"{name}.csv-metadata.json"] = metadata_bytes(
            f"{name}.csv", CSV_FIELDS, ["uri"], {"uri"})
        outputs[VOCAB_DIR / f"{name}.ttl"] = build_turtle(
            name, title, concepts).encode("utf-8")
        outputs[VOCAB_DIR / f"{name}.md"] = vocabulary_readme(
            name, title, namespace, concepts, function_names).encode("utf-8")
        outputs[NS_DIR / name / "index.html"] = resolver_page(
            name, title, namespace, concepts, function_names).encode("utf-8")
    return outputs


def build_turtle(name: str, title: str, concepts: list[dict[str, Any]]) -> str:
    scheme = f"{NS}/{name}"
    top = [concept for concept in concepts
           if concept.get("kind") != "activity"]
    lines = [
        "@prefix dct: <http://purl.org/dc/terms/> .",
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .",
        "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .",
        "",
        f"<{scheme}>",
        "    a skos:ConceptScheme ;",
        f'    dct:title "{turtle_string(title)}"@en ;',
        f"    dct:license <{LICENSE}> ;",
        f'    owl:versionInfo "{VERSION}" ;',
        *([f'    skos:note "{turtle_string(SCHEME_NOTES[name])}"@en ;']
          if name in SCHEME_NOTES else []),
        *([f"    dct:source <{FUNCTION_SOURCE}> ;"]
          if name == "management-function" else []),
        "    skos:hasTopConcept "
        + ", ".join(f"<{concept['uri']}>" for concept in top) + " .",
        "",
    ]
    for concept in concepts:
        predicates = [
            f'    skos:notation "{turtle_string(concept["notation"])}"',
            f'    skos:prefLabel "{turtle_string(concept["name"])}"@en',
            f'    skos:definition "{turtle_string(concept["description"])}"@en',
        ]
        if name == "transport-stage":
            status = concept["function_status"]
            if concept["function_uri"]:
                predicate = ("skos:broader" if status == "confirmed"
                             else "skos:related")
                predicates.append(
                    f'    {predicate} <{concept["function_uri"]}>')
            scope = f"Function placement: {status}. {concept['function_reason']}"
            predicates.append(
                f'    skos:scopeNote "{turtle_string(scope.rstrip())}"@en')
        elif name == "transport-activity":
            kind = concept["kind"]
            if kind == "grouping":
                code = concept.get("cofog_class")
                if code:
                    predicate = ("skos:broader" if concept["cofog_status"]
                                 == "confirmed" else "skos:related")
                    predicates.append(
                        f'    {predicate} <{NS}/cofog#{code}>')
                predicates.append(
                    f'    skos:note "Status: {concept["status"]}"@en')
                predicates.append(
                    f'    skos:exactMatch <{concept["l4_uri"]}>')
            else:
                primary = concept.get("primary_grouping")
                if primary:
                    predicates.append(
                        f'    skos:broader <{NS}/transport-activity#{primary}>')
                for other in concept.get("other_groupings", []):
                    predicates.append(
                        f'    skos:related <{NS}/transport-activity#{other}>')
                # Activity-level COFOG placements (where they differ from the
                # grouping's, or are uncertain). The activity stays narrower
                # than its grouping, so both are related, not broader.
                for item in concept.get("cofog", []):
                    predicates.append(
                        f'    skos:related <{NS}/cofog#{item["code"]}>')
                    predicates.append(
                        f'    skos:scopeNote "COFOG {item["code"]}: '
                        f'{item["status"]}"@en')
                predicates.append(
                    f'    skos:note "Status: {concept["status"]}"@en')
                stages = concept.get("stages", [])
                predicates.append(
                    '    skos:note "Stages: '
                    + (", ".join(stages) if stages else "none") + '"@en')
        elif name == "transport-raci-party":
            if concept.get("public_body_uri"):
                predicates.append(
                    f'    skos:exactMatch <{concept["public_body_uri"]}>')
            predicates.append(
                f'    skos:altLabel "{turtle_string(concept["plain_label"])}"@en')
            predicates.append(
                f'    skos:scopeNote "Kind: {concept["kind"]}"@en')
        elif name == "raci-evidence-level":
            predicates.append(
                f'    skos:altLabel "{turtle_string(concept["plain_label"])}"@en')
            if concept["coverage_state"]:
                predicates.append(
                    '    skos:note "Generated coverage state; never stored '
                    'on an assignment."@en')
        predicates.append(f"    skos:inScheme <{scheme}>")
        lines.append(f"<{concept['uri']}>")
        lines.append("    a skos:Concept ;")
        lines.append(" ;\n".join(predicates) + " .")
        lines.append("")
    return "\n".join(lines)


def table_header(name: str) -> list[str]:
    extra = (["Function", "Placement", "Reason"]
             if name == "transport-stage" else [])
    return ["Notation", "Name", *extra]


def placement_cells(name: str, concept: dict[str, Any],
                    function_names: dict[str, str]) -> list[str]:
    """The function cells of one stage row; empty for other vocabularies."""
    if name != "transport-stage":
        return []
    function = concept["function"]
    return [function_names[function] if function else "none",
            concept["function_status"], concept["function_reason"]]


def vocabulary_readme(name: str, title: str, namespace: str,
                      concepts: list[dict[str, Any]],
                      function_names: dict[str, str]) -> str:
    return "\n".join([
        f"# {title}",
        "",
        f"This vocabulary holds {len(concepts)} terms. It is generated from the "
        "transport RACI master and is not edited by hand.",
        "",
        f"- Namespace: `{namespace}#`",
        f"- JSON: [{name}.json]({name}.json)",
        f"- CSV: [{name}.csv]({name}.csv) "
        f"(CSVW metadata: [{name}.csv-metadata.json]({name}.csv-metadata.json))",
        f"- SKOS Turtle: [{name}.ttl]({name}.ttl)",
        f"- Resolver page: [/ns/{name}/]({BASE}/ns/{name})",
        "",
        "A term URI has the form "
        f"`{namespace}#<notation>`, for example "
        f"`{concepts[0]['uri']}`.",
        "",
        *([SCHEME_NOTES[name], ""] if name in SCHEME_NOTES else []),
        *(["Know these steps by other names? See the "
           "[stage crosswalk](../latest/transport-raci/stage-crosswalk.md).", ""]
          if name == "transport-stage" else []),
        "| " + " | ".join(table_header(name)) + " |",
        "|" + "---|" * len(table_header(name)),
        *["| " + " | ".join(
            [f"`{concept['notation']}`", concept["name"],
             *placement_cells(name, concept, function_names)]) + " |"
          for concept in concepts],
        "",
    ])


def resolver_page(name: str, title: str, namespace: str,
                  concepts: list[dict[str, Any]],
                  function_names: dict[str, str]) -> str:
    rows = "\n".join(
        f'  <tr><td><a href="{concept["uri"]}">'
        f'{concept["notation"]}</a></td><td>{html_escape(concept["name"])}</td>'
        + "".join(f"<td>{html_escape(cell)}</td>"
                  for cell in placement_cells(name, concept, function_names))
        + "</tr>"
        for concept in concepts)
    header = "".join(f"<th>{title_}</th>" for title_ in table_header(name))
    note = (f"<p>{html_escape(SCHEME_NOTES[name])}</p>\n"
            if name in SCHEME_NOTES else "")
    if name == "transport-stage":
        note += ('<p>Know these steps by other names? See the <a href='
                 '"../../latest/transport-raci/stage-crosswalk.md">stage '
                 "crosswalk</a>.</p>\n")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{html_escape(title)} — PublicInformation.ie</title>
<link rel="alternate" type="application/json" title="{html_escape(title)} (JSON)" href="../../vocabularies/{name}.json">
<link rel="alternate" type="text/csv" title="{html_escape(title)} (CSV)" href="../../vocabularies/{name}.csv">
<link rel="describedby" type="application/ld+json" title="{html_escape(title)} (CSVW metadata)" href="../../vocabularies/{name}.csv-metadata.json">
<link rel="alternate" type="text/turtle" title="{html_escape(title)} (Turtle)" href="../../vocabularies/{name}.ttl">
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
         max-width: 64rem; margin: 2rem auto; padding: 0 1rem; color: #1a1a1a; line-height: 1.6; }}
  h1 {{ font-size: 1.6rem; }}
  p.lead {{ font-size: 1.05rem; color: #333; }}
  a {{ color: #0645ad; text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  table {{ border-collapse: collapse; margin: 1rem 0; width: 100%; }}
  th, td {{ text-align: left; padding: 0.4rem 0.6rem; border-bottom: 1px solid #ddd; font-size: 0.95em; vertical-align: top; }}
  th {{ color: #555; font-weight: 600; }}
  code {{ background: #f2f2f2; padding: 0.1em 0.35em; border-radius: 3px; }}
</style>
</head>
<body>
<h1>{html_escape(title)}</h1>
<p class="lead">{len(concepts)} terms published by PublicInformation.ie as part
of the <a href="../../latest/transport-raci/README.md">transport RACI dataset</a>.
This page is a resolver: every term has the URI
<code>{namespace}#&lt;notation&gt;</code>.</p>

<h2>Downloads</h2>
<table>
  <tr><th>Format</th><th>File</th><th>Use it for</th></tr>
  <tr><td>JSON</td><td><a href="../../vocabularies/{name}.json">{name}.json</a></td>
      <td>The scheme and every term with its structured fields.</td></tr>
  <tr><td>CSV</td><td><a href="../../vocabularies/{name}.csv">{name}.csv</a></td>
      <td>Spreadsheets and joins, one row per term; CSVW metadata in
      <a href="../../vocabularies/{name}.csv-metadata.json">{name}.csv-metadata.json</a>.</td></tr>
  <tr><td>Turtle</td><td><a href="../../vocabularies/{name}.ttl">{name}.ttl</a></td>
      <td>SKOS for linked-data tools.</td></tr>
</table>

<h2>Terms</h2>
{note}<table>
  <tr>{header}</tr>
{rows}
</table>
</body>
</html>
"""


def html_escape(value: str) -> str:
    return (value.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


# ---------------------------------------------------------------------------
# Dataset tables


COUNCIL_ORGANS = frozenset({"LA-M", "LA-CE"})
COUNCIL_PLACEHOLDER = "the council"
FLAG_NULL = "unknown"


def derived_flag(master: Master, assignment_id: str) -> bool | None:
    """The derived ``no_local_authority_role`` value of one assignment.

    ``False``: a council organ (LA-M or LA-CE) holds a role. ``True``: the line
    has an Accountable party and no council organ holds any role. ``None``
    (unknown): the line has no Accountable party, so it is not established
    who is Accountable, and the data cannot say that the council has no role.
    """
    lines = [role for role in master.assignment_roles
             if role.assignment_id == assignment_id]
    if any(line.party_id in COUNCIL_ORGANS for line in lines):
        return False
    if any(line.role == "A" for line in lines):
        return True
    return None


def flag_cell(value: bool | None) -> str:
    """The CSV cell for a derived flag; CSVW maps ``unknown`` to null."""
    if value is None:
        return FLAG_NULL
    return "true" if value else "false"


def role_evidence_id(line: AssignmentRole, assignment_evidence: str) -> str:
    """A role's evidence: its own where a ruling set one, else its line's."""
    return line.evidence_id or assignment_evidence


def party_label(party: Party | None, party_id: str, council: str) -> str:
    """A party's plain label, naming the assignment's council for an organ."""
    if party is None:
        return party_id
    if party.kind != "organ":
        return party.plain_label
    if COUNCIL_PLACEHOLDER not in party.plain_label:
        raise ValueError(
            f"organ party {party.party_id!r} plain label does not name "
            f"{COUNCIL_PLACEHOLDER!r}")
    return party.plain_label.replace(COUNCIL_PLACEHOLDER, council)


def load_cofog_labels(path: Path = COFOG_PATH) -> dict[str, str]:
    """COFOG code to label, read from the published vocabulary at build time.

    The master stores COFOG codes only; labels are joined here so the
    generated CSVs can carry them without the master copying COFOG.
    """
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return {concept["code"]: concept["label"] for concept in payload["concepts"]}


def dataset_tables(
        master: Master, crosswalk: Crosswalk
) -> dict[str, tuple[list[str], list[list[object]]]]:
    groupings = {grouping.grouping_id: grouping
                 for grouping in master.groupings}
    variants = {variant.variant_id: variant for variant in master.variants}
    evidence = master.evidence_by_id()
    parties = master.parties_by_id()
    jurisdictions = {jurisdiction.public_body_uri: jurisdiction
                     for jurisdiction in master.jurisdictions}
    sources = master.sources_by_id()
    cofog_labels = load_cofog_labels()
    primary_grouping = {link.activity_id: groupings[link.grouping_id]
                        for link in master.activity_groupings
                        if link.is_primary}

    def classification_cells(activity_id: str) -> list[str]:
        grouping = primary_grouping[activity_id]
        code = grouping.cofog_class
        return [grouping.grouping_id, code, cofog_labels[code] if code else "",
                grouping.l4_code, grouping.name]

    roles_by_assignment: dict[str, list] = {}
    for role in master.assignment_roles:
        roles_by_assignment.setdefault(role.assignment_id, []).append(role)
    source_links: dict[str, list[str]] = {}
    for link in master.assignment_sources:
        source_links.setdefault(link.assignment_id, []).append(link.source_id)

    tables: dict[str, tuple[list[str], list[list[object]]]] = {}

    tables["assignments"] = (
        ["assignment_id", "activity", "stage", "variant", "applies_to",
         "evidence", "public_note"],
        [[assignment.assignment_id,
          f"{NS}/transport-activity#{assignment.activity_id}",
          f"{NS}/transport-stage#{assignment.stage_id}",
          assignment.variant_id,
          assignment.applies_to,
          f"{NS}/raci-evidence-level#{assignment.evidence_id}",
          assignment.public_note]
         for assignment in master.assignments],
    )

    role_rows = []
    for assignment in master.assignments:
        for line in roles_by_assignment.get(assignment.assignment_id, []):
            role_rows.append([
                line.assignment_id, line.role,
                f"{NS}/transport-raci-party#{line.party_id}", line.qualifier,
                f"{NS}/raci-evidence-level#"
                f"{role_evidence_id(line, assignment.evidence_id)}"])
    tables["assignment-roles"] = (
        ["assignment_id", "role", "party", "qualifier", "evidence"], role_rows)

    tables["assignment-sources"] = (
        ["assignment_id", "source_id"],
        [[link.assignment_id, link.source_id]
         for link in master.assignment_sources],
    )

    tables["variants"] = (
        ["variant_id", "label", "description"],
        [[variant.variant_id, variant.label, variant.description]
         for variant in master.variants],
    )

    tables["sources"] = (
        ["source_id", "citation", "urls"],
        [[source.source_id, source.citation, source.urls]
         for source in master.sources],
    )

    tables["boundary-rules"] = (
        ["rule_id", "rule"],
        [[rule.rule_id, rule.rule] for rule in master.boundary_rules],
    )

    rows = generate_rows(master)
    tables["rows"] = (
        ["row_id", "activity", "grouping_id", "cofog_code", "cofog_label",
         "l4_code", "l4_label", "stage", "coverage", "assessed_lines"],
        [[row.row_id, f"{NS}/transport-activity#{row.activity_id}",
          *classification_cells(row.activity_id),
          f"{NS}/transport-stage#{row.stage_id}", row.coverage.capitalize(),
          row.assessed_lines]
         for row in rows],
    )

    wide_rows = []
    for assignment in master.assignments:
        lines = roles_by_assignment.get(assignment.assignment_id, [])
        grouped = {
            role: [line for line in lines if line.role == role]
            for role in ("R", "A", "C", "I")
        }
        readable = {}
        for role, role_lines in grouped.items():
            labels = []
            for line in role_lines:
                label = party_label(parties.get(line.party_id), line.party_id,
                                    jurisdictions[assignment.applies_to].name)
                if line.qualifier:
                    label = f"{label} ({line.qualifier})"
                own = role_evidence_id(line, assignment.evidence_id)
                if own != assignment.evidence_id:
                    label = f"{label} ({evidence[own].plain_label})"
                labels.append(label)
            readable[role] = "; ".join(labels)
        activity = next(
            item for item in master.activities
            if item.activity_id == assignment.activity_id)
        stage = next(
            item for item in master.stages
            if item.stage_id == assignment.stage_id)
        variant = variants.get(assignment.variant_id)
        level = evidence[assignment.evidence_id]
        jurisdiction = jurisdictions[assignment.applies_to]
        cited = source_links.get(assignment.assignment_id, [])
        wide_rows.append([
            f"{assignment.activity_id}.{assignment.stage_id}",
            assignment.assignment_id,
            assignment.activity_id, activity.public_name,
            *classification_cells(assignment.activity_id),
            assignment.stage_id, stage.public_name,
            variant.label if variant else "",
            level.plain_label,
            jurisdiction.name,
            readable["R"], readable["A"], readable["C"], readable["I"],
            "; ".join(cited),
            assignment.public_note,
            flag_cell(derived_flag(master, assignment.assignment_id)),
        ])
    tables["raci-wide"] = (
        ["row_id", "assignment_id", "activity_id", "activity", "grouping_id",
         "cofog_code", "cofog_label", "l4_code", "l4_label", "stage_id", "stage",
         "variant", "evidence", "jurisdiction", "R", "A", "C", "I",
         "sources", "public_note", "no_local_authority_role"],
        wide_rows,
    )
    tables["stage-crosswalk"] = (
        CROSSWALK_FIELDS, crosswalk_rows(crosswalk, master.stages))

    return tables


def build_dataset_tables(
        master: Master, crosswalk: Crosswalk) -> dict[str, bytes]:
    outputs: dict[str, bytes] = {}
    for name, (fields, rows) in dataset_tables(master, crosswalk).items():
        outputs[f"{name}.csv"] = csv_bytes(fields, rows)
        key = {
            "assignment-roles": ["assignment_id", "role", "party"],
            "assignment-sources": ["assignment_id", "source_id"],
        }.get(name, [fields[0]])
        outputs[f"{name}.csv-metadata.json"] = metadata_bytes(
            f"{name}.csv", fields, key, set(), table=name)
    outputs["transport-raci.json"] = json_bytes(nested_json(master))
    outputs["stage-crosswalk.json"] = json_bytes(
        crosswalk_json(crosswalk, master.stages, VERSION))
    outputs["stage-crosswalk.md"] = crosswalk_markdown(
        crosswalk, master.stages).encode("utf-8")
    return outputs


def nested_json(master: Master) -> dict[str, Any]:
    roles_by_assignment: dict[str, list] = {}
    for role in master.assignment_roles:
        roles_by_assignment.setdefault(role.assignment_id, []).append(role)
    sources_by_assignment: dict[str, list[str]] = {}
    for link in master.assignment_sources:
        sources_by_assignment.setdefault(link.assignment_id, []).append(
            link.source_id)
    parties = master.parties_by_id()
    evidence = master.evidence_by_id()
    variants = {variant.variant_id: variant for variant in master.variants}
    stages = {stage.stage_id: stage for stage in master.stages}
    jurisdictions = {jurisdiction.public_body_uri: jurisdiction
                     for jurisdiction in master.jurisdictions}
    rows = generate_rows(master)
    row_by_key = {(row.activity_id, row.stage_id): row for row in rows}
    assignments_by_key: dict[tuple[str, str], list] = {}
    for assignment in master.assignments:
        assignments_by_key.setdefault(
            (assignment.activity_id, assignment.stage_id), []).append(assignment)
    cofog_rows: dict[str, list] = {}
    for row in master.activity_cofog:
        cofog_rows.setdefault(row.activity_id, []).append(row)
    grouping_by_id = {grouping.grouping_id: grouping
                      for grouping in master.groupings}
    links_by_activity: dict[str, list] = {}
    for link in master.activity_groupings:
        links_by_activity.setdefault(link.activity_id, []).append(link)

    activities = []
    for activity in master.activities:
        activity_stages = []
        for link in master.activity_stages:
            if link.activity_id != activity.activity_id:
                continue
            row = row_by_key[(activity.activity_id, link.stage_id)]
            published = []
            for assignment in assignments_by_key.get(
                    (activity.activity_id, link.stage_id), []):
                level = evidence[assignment.evidence_id]
                variant = variants.get(assignment.variant_id)
                published.append({
                    "assignment_id": assignment.assignment_id,
                    "variant_id": assignment.variant_id,
                    "variant_label": variant.label if variant else "",
                    "evidence_id": assignment.evidence_id,
                    "evidence_label": level.label,
                    "evidence_plain_label": level.plain_label,
                    "sources": sources_by_assignment.get(
                        assignment.assignment_id, []),
                    "public_note": assignment.public_note,
                    "no_local_authority_role": derived_flag(
                        master, assignment.assignment_id),
                    "roles": [
                        {
                            "role": line.role,
                            "party_id": line.party_id,
                            "party_uri": (
                                f"{NS}/transport-raci-party#{line.party_id}"),
                            "plain_label": party_label(
                                parties.get(line.party_id), line.party_id,
                                jurisdictions[assignment.applies_to].name),
                            "qualifier": line.qualifier,
                            "evidence_id": role_evidence_id(
                                line, assignment.evidence_id),
                            "evidence_label": evidence[role_evidence_id(
                                line, assignment.evidence_id)].label,
                            "evidence_plain_label": evidence[
                                role_evidence_id(
                                    line, assignment.evidence_id)].plain_label,
                            "evidence_differs_from_line": (
                                role_evidence_id(
                                    line, assignment.evidence_id)
                                != assignment.evidence_id),
                        }
                        for line in roles_by_assignment.get(
                            assignment.assignment_id, [])
                    ],
                })
            activity_stages.append({
                "stage_id": link.stage_id,
                "stage_name": stages[link.stage_id].public_name,
                "row_id": row.row_id,
                "coverage": row.coverage,
                "assessed_lines": row.assessed_lines,
                "assignments": published,
            })
        links = links_by_activity.get(activity.activity_id, [])
        cofog_status: dict[str, str] = {}
        for link in links:
            grouping = grouping_by_id[link.grouping_id]
            if grouping.cofog_class:
                cofog_status[grouping.cofog_class] = grouping.cofog_status
        for row in cofog_rows.get(activity.activity_id, []):
            cofog_status[row.cofog_code] = row.status
        cofog = [
            {"code": code, "status": status,
             "uri": f"{NS}/cofog#{code}"}
            for code, status in cofog_status.items()
        ]
        activities.append({
            "activity_id": activity.activity_id,
            "name": activity.public_name,
            "definition": activity.public_definition,
            "status": activity.status,
            "groupings": [
                {"grouping_id": link.grouping_id,
                 "name": grouping_by_id[link.grouping_id].name,
                 "primary": link.is_primary,
                 "l4_code": grouping_by_id[link.grouping_id].l4_code,
                 "l4_uri": term_uri(TRANSPORT_SUBJECT,
                                    grouping_by_id[link.grouping_id].l4_code)}
                for link in links
            ],
            "cofog": cofog,
            "coverage": {
                "rows": len(activity_stages),
                "assessed": sum(1 for stage in activity_stages
                                if stage["coverage"] == "assessed"),
                "not_assessed": sum(1 for stage in activity_stages
                                    if stage["coverage"] != "assessed"),
                "assessed_lines": sum(stage["assessed_lines"]
                                      for stage in activity_stages),
            },
            "stages": activity_stages,
        })
    return {
        "dataset": "transport-raci",
        "version": VERSION,
        "scope": MEATH_SCOPE,
        "activities": activities,
    }


SCHEMA_PATH = REPO / "public" / "schemas" / "transport-raci.schema.json"
SCHEMA_ID = f"{BASE}/schemas/transport-raci.schema.json"


def json_schema(master: Master) -> dict[str, Any]:
    """JSON Schema (draft 2020-12) for transport-raci.json.

    Closed sets come from the master data and the validation module; open ID
    sets get patterns so a new party or source is not a schema change.
    """
    def text(description: str, **extra: Any) -> dict[str, Any]:
        return {"type": "string", "description": description, **extra}

    def uri(description: str, prefix: str | None = None) -> dict[str, Any]:
        out = text(description, format="uri")
        if prefix:
            out["pattern"] = f"^{re.escape(prefix)}"
        return out

    def obj(description: str, props: dict[str, Any]) -> dict[str, Any]:
        return {"type": "object", "description": description,
                "properties": props, "required": list(props),
                "additionalProperties": False}

    def ref(name: str) -> dict[str, Any]:
        return {"$ref": f"#/$defs/{name}"}

    activity_id = r"[A-Z]{1,2}-[0-9]+[a-z]?"
    stage_id = r"S[0-9]+[A-Za-z]*"
    row_id = f"{activity_id}\\.{stage_id}"
    evidence_ids = [level.evidence_id for level in master.evidence_levels]
    roles = list(ROLES)
    coverage = [ASSESSED, NOT_ASSESSED]
    activity_docs = COLUMN_DOCS["assignments"]
    role_docs = COLUMN_DOCS["assignment-roles"]
    row_docs = COLUMN_DOCS["rows"]

    defs = {
        "evidenceId": text(
            "ID of an evidence level, as in the raci-evidence-level "
            "vocabulary.", enum=evidence_ids),
        "role": obj(
            "One party holding one RACI role on an assessed line.", {
                "role": text(role_docs["role"]["description"], enum=roles),
                "party_id": text(
                    "ID of the party, as in the transport-raci-party "
                    "vocabulary.", pattern=r"^[A-Za-z]+(-[A-Za-z]+)*$"),
                "party_uri": uri(role_docs["party"]["description"],
                                 f"{NS}/transport-raci-party#"),
                "plain_label": text(
                    "Plain-language name of the party. Council organs name "
                    "the council the line was assessed for."),
                "qualifier": text(role_docs["qualifier"]["description"]),
                "evidence_id": ref("evidenceId"),
                "evidence_label": text("Label of the evidence level of the "
                                       "role."),
                "evidence_plain_label": text(
                    "Plain-language label of the evidence level of the "
                    "role."),
                "evidence_differs_from_line": {
                    "type": "boolean",
                    "description": (
                        "True when the evidence of the role differs from the "
                        "evidence of its assessed line.")},
            }),
        "assignment": obj(
            "One assessed line: the roles for an activity at a stage, "
            "optionally for a variant.", {
                "assignment_id": text(
                    activity_docs["assignment_id"]["description"],
                    pattern=f"^{row_id}(~[a-z0-9]+(-[a-z0-9]+)*)?$"),
                "variant_id": text(
                    "ID of the variant this line records, as in "
                    "variants.csv. Empty when the line is not a variant.",
                    pattern=r"^([a-z0-9]+(-[a-z0-9]+)*)?$"),
                "variant_label": text(
                    "Label of the variant. Empty when the line is not a "
                    "variant."),
                "evidence_id": ref("evidenceId"),
                "evidence_label": text("Label of the evidence level of the "
                                       "line."),
                "evidence_plain_label": text(
                    "Plain-language label of the evidence level of the "
                    "line."),
                "sources": {
                    "type": "array",
                    "description": ("IDs of the sources cited by the line, "
                                    "as in sources.csv."),
                    "items": text(
                        "ID of a source.",
                        pattern=r"^[A-Za-z0-9]+(-[A-Za-z0-9]+)*$")},
                "public_note": text(activity_docs["public_note"]["description"]),
                "no_local_authority_role": {
                    "type": ["boolean", "null"],
                    "description": NO_LOCAL_AUTHORITY_ROLE_DOC},
                "roles": {
                    "type": "array",
                    "description": (
                        "The roles published for the line. Empty when the "
                        "roles are not yet published."),
                    "items": ref("role")},
            }),
        "stage": obj(
            "One lifecycle stage of an activity, with its coverage state "
            "and assessed lines.", {
                "stage_id": text(
                    "ID of the lifecycle stage.", pattern=f"^{stage_id}$"),
                "stage_name": text("Plain name of the lifecycle stage."),
                "row_id": text(row_docs["row_id"]["description"],
                               pattern=f"^{row_id}$"),
                "coverage": text(row_docs["coverage"]["description"],
                                 enum=coverage),
                "assessed_lines": {
                    "type": "integer", "minimum": 0,
                    "description": row_docs["assessed_lines"]["description"]},
                "assignments": {
                    "type": "array",
                    "description": "The assessed lines on the row.",
                    "items": ref("assignment")},
            }),
        "grouping": obj(
            "A grouping the activity belongs to.", {
                "grouping_id": text("ID of the grouping.",
                                    pattern=r"^[A-Z]{1,2}[0-9]+$"),
                "name": text("Name of the grouping."),
                "primary": {
                    "type": "boolean",
                    "description": ("True when this is the primary grouping "
                                    "of the activity.")},
                "l4_code": text(
                    "Level 4 notation of the grouping in the "
                    "cofog-1999-x-transport vocabulary, or x-none when the "
                    "grouping has no COFOG anchor.",
                    pattern=r"^([0-9]{2}(\.[0-9]+){3}|x-none)$"),
                "l4_uri": uri(
                    "URI of the grouping's level 4 term in the "
                    "cofog-1999-x-transport vocabulary.",
                    f"{NS}/cofog-1999-x-transport#"),
            }),
        "cofog": obj(
            "A COFOG class linked to the activity.", {
                "code": text("COFOG code of the class.",
                             pattern=r"^[0-9]{2}(\.[0-9](\.[0-9])?)?$"),
                "status": text(
                    "Whether the link to the class is confirmed or a "
                    "candidate.", enum=sorted(COFOG_STATUSES)),
                "uri": uri("URI of the class in the COFOG vocabulary.",
                           f"{NS}/cofog#"),
            }),
        "coverage": obj(
            "Counts of the activity's rows and assessed lines.", {
                "rows": {"type": "integer", "minimum": 0,
                         "description": "Number of rows for the activity."},
                "assessed": {"type": "integer", "minimum": 0,
                             "description": "Number of rows assessed."},
                "not_assessed": {"type": "integer", "minimum": 0,
                                 "description": "Number of rows not assessed."},
                "assessed_lines": {
                    "type": "integer", "minimum": 0,
                    "description": "Number of assessed lines on the activity."},
            }),
        "activity": obj(
            "A transport activity with its definition, groupings, COFOG "
            "links, coverage counts and stages.", {
                "activity_id": text("ID of the transport activity.",
                                    pattern=f"^{activity_id}$"),
                "name": text("Plain name of the activity."),
                "definition": text("Plain definition of the activity."),
                "status": text("Status of the activity in the model.",
                               enum=sorted(ACTIVITY_STATUSES)),
                "groupings": {"type": "array",
                              "description": "Groupings the activity belongs to.",
                              "items": ref("grouping")},
                "cofog": {"type": "array",
                          "description": "COFOG classes linked to the activity.",
                          "items": ref("cofog")},
                "coverage": ref("coverage"),
                "stages": {"type": "array",
                           "description": "The lifecycle stages of the activity.",
                           "items": ref("stage")},
            }),
    }
    envelope = obj(
        "Transport RACI: who is Responsible, Accountable, Consulted and "
        "Informed for local transport activities, nested by activity, "
        "stage and assignment.", {
            "dataset": {"const": "transport-raci",
                        "description": "Identifier of the dataset."},
            "version": text("Version of the dataset.",
                            pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$"),
            "scope": text("Statement of the council the assignments were "
                          "analysed for."),
            "activities": {"type": "array",
                           "description": "The transport activities.",
                           "items": ref("activity")},
        })
    return {"$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": SCHEMA_ID, "title": "Transport RACI", **envelope,
            "$defs": defs}


# ---------------------------------------------------------------------------
# Documentation


def load_unresolved() -> list[dict[str, str]]:
    path = MASTER / "migration_errors.json"
    if not path.exists():
        return []
    errors = json.loads(path.read_text(encoding="utf-8"))
    result = []
    for error in errors:
        if error["column"] not in {"R", "A", "C", "I"}:
            continue
        row_id, variant, column, token = error["error_key"].split("|", 3)
        result.append({
            "row_id": row_id, "variant": variant, "role": column,
            "token": token,
        })
    return result


def load_other_review_items() -> list[str]:
    """Review items that are not roles: variant pairs and ambiguous groupings."""
    path = MASTER / "migration_errors.json"
    if not path.exists():
        return []
    lines = []
    for error in json.loads(path.read_text(encoding="utf-8")):
        if error["column"] == "Variant":
            lines.append(
                f"- Variant labels that may be the same: {error['value']} "
                "(not merged).")
        elif error["column"] == "Grouping":
            lines.append(
                f"- `{error['row_id']}`: the register's grouping "
                f"`{error['value']}` is ambiguous; the first clean grouping "
                "is used.")
    return lines


def review_decision_lines(master: Master) -> list[str]:
    """One README line per reviewed ambiguity that was left as it is."""
    lines = []
    for item in master.review_decisions:
        row_id, _, column, value = item.error_key.split("|", 3)
        if column == "Variant":
            what = f"Variant labels `{value}`"
        elif column == "Grouping":
            what = f"`{row_id}`, the register's grouping `{value}`"
        else:
            what = f"`{row_id}`, {column} `{value}`"
        lines.append(f"- {what}: {item.decision}. {item.rationale}")
    return lines


def correction_lines(master: Master) -> list[str]:
    """One README line per correction to the source analysis."""
    evidence = master.evidence_by_id()
    lines = []
    for item in master.corrections:
        if item.table == "assignment_roles":
            assignment_id, _, party_id = item.key.partition("|")
            what = (f"assignment `{assignment_id}`, party `{party_id}`: role "
                    f"changed from {item.original} to {item.corrected}")
        else:
            singular = {"activities": "activity", "stages": "stage",
                        "parties": "party", "sources": "source",
                        "assignments": "assignment"}.get(item.table, item.table)
            what = f"{singular} `{item.key}`, {item.field}"
        basis = ""
        if item.evidence_id:
            basis = (f" Evidence: {evidence[item.evidence_id].plain_label}; "
                     f"sources {item.source_ids.replace(';', ',')}.")
        lines.append(f"- {what}. {item.rationale}{basis}")
    return lines


def build_readme(master: Master, tables: dict[str, bytes]) -> str:
    rows = generate_rows(master)
    assessed_rows = sum(1 for row in rows if row.coverage == "assessed")
    unresolved = load_unresolved()
    unresolved_lines = []
    for item in unresolved:
        variant = "" if item["variant"] == "-" else f" ({item['variant']})"
        unresolved_lines.append(
            f"- `{item['row_id']}`{variant}, role {item['role']}: role not yet "
            f"published: awaiting review (recorded value `{item['token']}`).")
    other_items = load_other_review_items() or ["- None."]
    decisions = review_decision_lines(master) or ["- None."]
    own_evidence = sum(1 for line in master.assignment_roles
                       if line.evidence_id)
    corrections = correction_lines(master)
    evidence_rows = "\n".join(
        f"| `{level.evidence_id}` | {level.plain_label} |"
        for level in master.evidence_levels)
    return f"""# Transport RACI

Who is Responsible, Accountable, Consulted and Informed for local transport
activities and lifecycle stages, as compiled by PublicInformation.ie.

**This is analysis, not official data.** It is not a statement of any body's
legal duties and it is not legal advice. Every line carries its evidence so you
can check or challenge it.

## Scope

{MEATH_SCOPE}

The activity and stage vocabulary is generic to Irish local authorities; only
the assignments are analysed for Meath.

## How to read a line

Each row is one activity × stage. A line names the parties for each role:

- **R** does the work.
- **A** owns the decision; there is at most one.
- **C** must be asked.
- **I** is told afterwards.

A row is `assessed` when at least one line exists for it, and `not assessed`
otherwise. "Not assessed" is a gap, not a finding that nobody is responsible.

Each assessed line carries a derived `no_local_authority_role` value. It is a
boolean with a null: in `transport-raci.json` it is `true`, `false` or `null`;
in `raci-wide.csv` the cell reads `true`, `false` or `unknown`, and the CSVW
metadata declares the column as boolean with `unknown` as its null value.

- `false`: the council's elected members or its Chief Executive and executive
  hold a role on the line.
- `true`: the line has an Accountable party and no council organ holds any
  role. That is a finding.
- `unknown` (`null` in JSON): the line has no Accountable party (for example
  an unverified line). Unknown means it is not established who is
  Accountable — not that the council has no role.

"The council" in a party label means the council named in the line's
`jurisdiction` column; for this version that is Meath County Council.

## Coming from another framework?

If you know a term such as "Approval Gate 2" or "Gateway 5B", the
[stage crosswalk](stage-crosswalk.md) gives our word for it, or says that we
have none. It compares types of work and does not say who is Accountable.

## Evidence levels

| Evidence | Plain meaning |
|---|---|
{evidence_rows}

Evidence is recorded per line. Where a ruling gives a role its own evidence, the
role carries that instead. This happens when the role rests on different
sources from the rest of the line, for example a Garda consultation role that is
stated in official guidance on a line that is otherwise assumed by default.
`assignment-roles.csv` and `transport-raci.json` give the evidence of every
role. In `raci-wide.csv` a role whose evidence differs from its line's is
marked after its name, for example "An Garda Síochána (stated in official
guidance or observed practice)".

## Coverage

- {len(rows)} activity × stage rows.
- {assessed_rows} rows assessed; {len(rows) - assessed_rows} not assessed.
- {len(master.assignments)} assessed lines.
- {len(unresolved)} roles awaiting review.
- {own_evidence} roles with evidence of their own.

## Classification columns

Every row and every wide-view line names its classification three ways, from
coarsest to finest:

- `grouping_id` — the transport RACI grouping, for example `RT1`. It joins to
  the [transport-activity](../../vocabularies/transport-activity.md)
  vocabulary.
- `cofog_code` and `cofog_label` — the official COFOG 1999 class the grouping
  hangs from, for example `04.5.1` "Road transport".
- `l4_code` and `l4_label` — the project-defined level 4 term, for example
  `04.5.1.1` "Road network infrastructure", published in the
  [cofog-1999-x-transport](../../vocabularies/cofog-1999-x-transport.md)
  vocabulary. `x-none` means the grouping has no COFOG anchor; it is not a
  COFOG code.

The level 4 terms are analysis compiled by PublicInformation.ie, not official
COFOG. The official class above them is unchanged.

## Files

- [assignments.csv](assignments.csv) — one line per assessed assignment.
- [assignment-roles.csv](assignment-roles.csv) — one line per role, with the
  party URI and the evidence for that role.
- [assignment-sources.csv](assignment-sources.csv) — the sources for each line.
- [rows.csv](rows.csv) — every activity × stage row with its grouping, COFOG class and level 4 term, and its coverage state.
- [raci-wide.csv](raci-wide.csv) — a generated reading view, one line per
  assignment with its grouping, COFOG class and level 4 term, readable party
  names and evidence. It is never edited.
- [transport-raci.json](transport-raci.json) — the same data nested by
  activity → stage → assignments, for programs and LLMs.
- [sources.csv](sources.csv), [variants.csv](variants.csv) and
  [boundary-rules.csv](boundary-rules.csv) — the cited sources, the variant
  labels and the boundary rules.
- [transport-raci.schema.json](../../schemas/transport-raci.schema.json) — the
  JSON Schema for `transport-raci.json`.
- [METHODOLOGY.md](METHODOLOGY.md) — how the model was built and what it means.
- [stage-crosswalk.md](stage-crosswalk.md), with
  [stage-crosswalk.csv](stage-crosswalk.csv) and
  [stage-crosswalk.json](stage-crosswalk.json) — terms from other frameworks
  matched to our lifecycle stages.

## Roles awaiting review

These roles are recorded in the working model but are not published yet. They
are listed here so the gap is visible.

{chr(10).join(unresolved_lines)}

## Other items awaiting review

{chr(10).join(other_items)}

## Decisions on the source material

These ambiguities in the source were reviewed and left as they are. Each one is
recorded in `review_decisions.csv`.

{chr(10).join(decisions)}

## Corrections to the source analysis

These facts were corrected after the original analysis was compiled. Each one
is listed with its reason and its evidence.

{chr(10).join(corrections)}

## Corrections

If a line is wrong, email {CONTACT_EMAIL} with the assignment ID (for example
`RT-09.S12`), the role and, where possible, the source that contradicts it.
This is the contact point in the dataset's catalogue record. Corrections are
reviewed and appear in a later version.

Licence: [CC BY 4.0]({LICENSE}).
"""


def released_versions() -> list[str]:
    """Versions on disk under public/v*/transport-raci/ plus VERSION, newest first."""
    found = {VERSION}
    for d in (REPO / "public").glob("v*/transport-raci"):
        found.add(d.parent.name[1:])
    return sorted(found, key=lambda v: tuple(int(x) for x in v.split(".")), reverse=True)


def build_llms(master: Master) -> str:
    version_links = "\n".join(
        f"- [Version {v}]({BASE}/v{v}/transport-raci/README.md)"
        for v in released_versions()
    )
    return f"""# Transport RACI

> Who is Responsible, Accountable, Consulted and Informed for local transport
> activities and lifecycle stages. Compiled by PublicInformation.ie as
> analysis, not official data and not legal advice.

{MEATH_SCOPE}

## How to answer a question

1. If the question uses a term from another framework (for example "Approval
   Gate 2", "Gateway 5B" or a Schedule 15 item), translate it to a stage first
   with the [stage crosswalk]({BASE}/latest/transport-raci/stage-crosswalk.md),
   then look up the row. Keep every stage it lists. A match does not show who
   is Accountable.
2. Read the activity from the JSON (nested activity → stage → assignment) or
   filter `raci-wide.csv` by activity and stage.
3. Check the row's `coverage`. `Not assessed` in `rows.csv` (`not assessed`
   in the JSON) means the model has not assessed it; say so and do not invent
   a role.
4. Read the roles from `A`, `R`, `C` and `I`. A is the Accountable party.
5. State the evidence in plain words from the `evidence` column.
6. Read `no_local_authority_role` (`true` / `false` / `null` in the JSON;
   `true` / `false` / `unknown` in the CSV): `true` means no council organ
   holds a role on the assessed line; `false` means one does; unknown means it
   is not established who is Accountable — not that the council has no role.
   Do not say the council has no role.
7. Cite the row ID (for example `RT-09.S12`) and the dataset version.
8. When you need the classification, the rows and the wide view carry it three
   ways: `grouping_id` (for example `RT1`), the official COFOG class
   (`cofog_code`, `cofog_label`, for example `04.5.1`) and the project-defined
   level 4 term (`l4_code`, `l4_label`, for example `04.5.1.1`). `x-none` means
   the grouping has no COFOG anchor, not a missing value. The level 4 terms are
   published in [cofog-1999-x-transport]({BASE}/vocabularies/cofog-1999-x-transport.md).

## Files

- [README]({BASE}/latest/transport-raci/README.md)
- [Methodology]({BASE}/latest/transport-raci/METHODOLOGY.md)
- [Stage crosswalk]({BASE}/latest/transport-raci/stage-crosswalk.md)
- [Nested JSON]({BASE}/latest/transport-raci/transport-raci.json)
- [JSON Schema]({SCHEMA_ID})
- [Wide reading view]({BASE}/latest/transport-raci/raci-wide.csv)
- [Coverage rows]({BASE}/latest/transport-raci/rows.csv)
- [Assignments]({BASE}/latest/transport-raci/assignments.csv)
{version_links}
"""


# ---------------------------------------------------------------------------
# Catalogue


def build_catalogue(master: Master, modified: str) -> str:
    urls: list[str] = []
    for source in master.sources:
        for url in source.urls.split(";"):
            url = url.strip()
            if url and url not in urls:
                urls.append(url)
    distributions = []
    for name in DATASET_TABLES:
        distributions.append(f"""    dcat:distribution [
        a dcat:Distribution ;
        dct:title "{name}.csv"@en ;
        dct:description "{turtle_string(TABLE_DOCS[name])}"@en ;
        dct:format <http://publications.europa.eu/resource/authority/file-type/CSV> ;
        dcat:accessURL <{BASE}/latest/transport-raci/{name}.csv> ;
        dcat:downloadURL <{BASE}/v{VERSION}/transport-raci/{name}.csv> ;
        dct:conformsTo <http://www.w3.org/ns/csvw> ;
        dct:conformsTo <{BASE}/v{VERSION}/transport-raci/{name}.csv-metadata.json> ;
        dct:license <{LICENSE}> ;
        dcat:mediaType "text/csv" ;
    ]""")
    distributions.append(f"""    dcat:distribution [
        a dcat:Distribution ;
        dct:title "transport-raci.json"@en ;
        dct:description "The same data nested by activity, stage and assignment, for programs and LLMs."@en ;
        dct:format <http://publications.europa.eu/resource/authority/file-type/JSON> ;
        dcat:accessURL <{BASE}/latest/transport-raci/transport-raci.json> ;
        dcat:downloadURL <{BASE}/v{VERSION}/transport-raci/transport-raci.json> ;
        dct:conformsTo <{SCHEMA_ID}> ;
        dct:license <{LICENSE}> ;
        dcat:mediaType "application/json" ;
    ]""")
    distributions.append(f"""    dcat:distribution [
        a dcat:Distribution ;
        dct:title "stage-crosswalk.json"@en ;
        dct:description "The stage crosswalk nested by framework and term."@en ;
        dct:format <http://publications.europa.eu/resource/authority/file-type/JSON> ;
        dcat:accessURL <{BASE}/latest/transport-raci/stage-crosswalk.json> ;
        dcat:downloadURL <{BASE}/v{VERSION}/transport-raci/stage-crosswalk.json> ;
        dct:license <{LICENSE}> ;
        dcat:mediaType "application/json" ;
    ]""")
    derived = "\n".join(
        f"    prov:wasDerivedFrom <{url}> ;" for url in urls)
    distribution_text = " ;\n".join(distributions)
    return f"""@prefix adms: <http://www.w3.org/ns/adms#> .
@prefix dcat: <http://www.w3.org/ns/dcat#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix foaf: <http://xmlns.com/foaf/0.1/> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix vcard: <http://www.w3.org/2006/vcard/ns#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

<{DATASET_ID}>
    a dcat:Dataset ;
    dct:title "Transport RACI (Meath County Council)"@en ;
    dct:description "An analysis compiled by PublicInformation.ie of who is Responsible, Accountable, Consulted and Informed for local transport activities and lifecycle stages. This is not official data and not republished source data. Assignments have been analysed for Meath County Council only; they may differ for other councils. Meath is in the Greater Dublin Area. Not legal advice."@en ;
    dct:publisher <https://www.publicinformation.ie/> ;
    dct:creator <https://www.publicinformation.ie/> ;
    dct:issued "2026-11-28"^^xsd:date ;
    dct:modified "{modified}"^^xsd:date ;
    owl:versionInfo "{VERSION}" ;
    dct:language <http://publications.europa.eu/resource/authority/language/ENG> ;
    dct:license <{LICENSE}> ;
    dct:spatial <{MEATH_URI}> ;
    adms:status <http://purl.org/adms/status/UnderDevelopment> ;
    dct:provenance [
        a dct:ProvenanceStatement ;
        rdfs:label "Compiled from cited legislation, guidance and observed practice; see the methodology."@en ;
        dct:source <{BASE}/latest/transport-raci/METHODOLOGY.md> ;
    ] ;
    dct:relation <{PUBLIC_BODIES_DATASET}> ;
    dct:relation <{COFOG_DATASET}> ;
    dcat:keyword "transport", "RACI", "local government", "Meath", "COFOG", "open data"@en ;
    dcat:theme <http://data.europa.eu/m8g/TRANSPORT> ;
    dcat:contactPoint [
        a vcard:Organization ;
        vcard:fn "PublicInformation.ie" ;
        vcard:hasEmail <mailto:{CONTACT_EMAIL}> ;
    ] ;
{derived}
{distribution_text} .

<{DATASET_ID}>
    prov:wasGeneratedBy [
        a prov:Activity ;
        prov:wasAssociatedWith [
            a prov:Agent ;
            prov:actedOnBehalfOf <https://www.publicinformation.ie/> ;
            foaf:name "PublicInformation.ie build_transport_raci.py" ;
            foaf:homepage <https://github.com/publicinformation-ie/publicinformation-data> ;
        ] ;
    ] .
"""


# ---------------------------------------------------------------------------
# Build, check and write


def build_all(master: Master, crosswalk: Crosswalk) -> dict[Path, bytes]:
    outputs = build_vocabularies(master, crosswalk)
    tables = build_dataset_tables(master, crosswalk)
    readme_text = build_readme(master, tables)
    versioned_readme = readme_text.encode("utf-8")
    latest_readme = absolutize_data_links(
        readme_text, "latest/transport-raci").encode("utf-8")
    llms = build_llms(master).encode("utf-8")
    methodology = (LATEST_DIR / "METHODOLOGY.md").read_bytes()
    for base in (LATEST_DIR, VERSION_DIR):
        for name, data in tables.items():
            outputs[base / name] = data
        outputs[base / "README.md"] = (
            latest_readme if base == LATEST_DIR else versioned_readme)
        outputs[base / "llms.txt"] = llms
        outputs[base / "METHODOLOGY.md"] = methodology
    modified = date.today().isoformat()
    if CATALOG.exists():
        found = re.search(r'dct:modified "(\d{4}-\d{2}-\d{2})"',
                          CATALOG.read_text(encoding="utf-8"))
        if found:
            modified = found.group(1)
    outputs[SCHEMA_PATH] = json_bytes(json_schema(master))
    outputs[CATALOG] = build_catalogue(master, modified).encode("utf-8")
    return outputs


def check(master: Master, outputs: dict[Path, bytes]) -> list[Path]:
    leaks: list[str] = []
    for path, data in outputs.items():
        if path.suffix not in {".csv", ".json", ".ttl", ".md", ".html",
                               ".txt"}:
            continue
        text = data.decode("utf-8")
        for match in LEAK.finditer(text):
            leaks.append(f"{path.relative_to(REPO)}: {match.group(0)!r}")
    for assignment in master.assignments:
        if NOTE_LEAK.search(assignment.note) and not assignment.public_note:
            leaks.append(
                f"assignments[{assignment.assignment_id}]: note cites an "
                "internal reference and public_note is empty")
        if assignment.public_note and LEAK.search(assignment.public_note):
            leaks.append(
                f"assignments[{assignment.assignment_id}]: public_note "
                "contains an internal reference")
    if leaks:
        for leak in leaks:
            print(f"leak: {leak}", file=sys.stderr)
        raise SystemExit(1)
    return [path for path, data in outputs.items()
            if not path.exists() or path.read_bytes() != data]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="compare the committed files with what this "
                             "script would write, without writing")
    args = parser.parse_args(argv)

    master = load_master()
    crosswalk = load_crosswalk()
    errors = validate(master) + validate_crosswalk(
        crosswalk, {stage.stage_id for stage in master.stages})
    if errors:
        for error in errors:
            print(f"validation: {error}", file=sys.stderr)
        return 1
    outputs = build_all(master, crosswalk)

    if args.check:
        differing = check(master, outputs)
        if differing:
            for path in differing:
                print(f"differing: {path.relative_to(REPO)}", file=sys.stderr)
            return 1
        print("transport-raci: all outputs match")
        return 0

    check(master, outputs)
    for path in outputs:
        path.parent.mkdir(parents=True, exist_ok=True)
    changed = stamp_if_changed(CATALOG, list(outputs), outputs)
    if changed:
        print(f"Wrote transport RACI {VERSION} to public/")
    else:
        print("transport-raci: unchanged, nothing written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
