"""Shared constants and record builders for the public-body-actions dataset.

Used by `scripts/transform_public_body_actions.py` and by the document
pipeline's `build_series_files` step so the derived `action-register.json`
carries the same dataset version and is built from the same published record
shapes as the dataset itself.
"""
from __future__ import annotations

DATASET_VERSION = "3.4.0"
OUTPUT_DIR = f"public/v{DATASET_VERSION}/public-body-actions"
LATEST_DIR = "public/latest/public-body-actions"
TTL_PATH = "public/catalog/dataset-public-body-actions.ttl"

ACTIONS_CSV = "actions.csv"
OBSERVATIONS_CSV = "action-status-observations.csv"
RELATIONSHIPS_CSV = "action-relationships.csv"
MILESTONES_CSV = "action-milestones.csv"
JSONLD = "public-body-actions.jsonld"

ACTION_FIELDS = [
    "action_id", "public_body_id", "plan_slug", "plan_title", "source_url",
    "action_number", "action_text", "original_deadline_raw",
    "original_deadline_start", "original_deadline_end",
    "original_deadline_precision", "original_deadline_confidence",
    "original_timeline_raw", "lead", "support", "output", "source_page",
    "source_ref", "action_text_clean", "original_deadline_label",
    "original_deadline_milestones", "action_reference_printed", "action_flags",
    "in_annex", "in_annex_source", "chapter_slug", "section_slug", "sector",
    "recurring",
]
# Booleans render as `true` / `false` in CSV, and as empty when unknown.
BOOLEAN_FIELDS = {"in_annex", "recurring"}
# Fields holding a list. CSV renders them `;`-joined (declared as a list in the
# CSVW); JSON-LD keeps them as arrays.
LIST_FIELDS = {"action_flags"}
LIST_SEPARATOR = ";"
STATED_FIELDS = [
    "stated_deadline_start", "stated_deadline_end",
    "stated_deadline_precision", "stated_deadline_quote",
]
OBSERVATION_FIELDS = [
    "action_id", "report_slug", "report_title", "as_of", "status",
    "reported_deadline_raw", "reported_deadline_start", "reported_deadline_end",
    "reported_deadline_precision", "progress_text", "asi", "source_page",
    "source_ref", "progress_text_clean",
    *STATED_FIELDS,
]
RELATIONSHIP_FIELDS = [
    "from_action_id", "to_action_id", "to_plan_hint", "to_action_number",
    "relationship", "family", "method", "asserted_in", "evidence",
]
MILESTONE_FIELDS = [
    "milestone_id", "action_id", "ordinal", "due_label", "due_start",
    "due_end", "due_precision", "milestone_text",
]


def _cell(value):
    """None renders as an empty CSV cell, never the string "None"."""
    return "" if value is None else value


def _rows(records, fields):
    rows = []
    for record in records:
        row = {}
        for field in fields:
            value = record.get(field)
            if field in LIST_FIELDS:
                value = LIST_SEPARATOR.join(value or [])
            elif field in BOOLEAN_FIELDS and value is not None:
                value = "true" if value else "false"
            row[field] = _cell(value)
        rows.append(row)
    return rows


def build_action_rows(actions):
    return _rows(actions, ACTION_FIELDS)


def build_observation_rows(observations):
    return _rows(observations, OBSERVATION_FIELDS)


def build_relationship_rows(relationships):
    return _rows(relationships, RELATIONSHIP_FIELDS)


def build_milestone_rows(milestones):
    return _rows(milestones, MILESTONE_FIELDS)


def attach_placement(actions: list, action_files: dict) -> list:
    """Copies of `actions` with `chapter_slug` and `section_slug` from the own
    rows of the `actions.json` files. An own row is a row whose `action_id`
    belongs to the file's own document. A joined row, which shows another
    document's action under a Plan, never places that action. An action with no
    own row has null slugs."""
    placed = {}
    for doc_slug, content in action_files.items():
        for row in content.get("actions", []):
            if row["action_id"].split("#")[0] == doc_slug:
                placed[row["action_id"]] = (row.get("chapter_slug"), row.get("section_slug"))
    result = []
    for action in actions:
        chapter, section = placed.get(action["action_id"], (None, None))
        result.append({**action, "chapter_slug": chapter, "section_slug": section})
    return result


def due_object(action: dict):
    precision = action.get("original_deadline_precision")
    if not precision:
        return None
    return {"start": action.get("original_deadline_start"),
            "end": action.get("original_deadline_end"), "precision": precision}
