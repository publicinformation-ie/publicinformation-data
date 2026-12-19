"""Loader for action_text_reviews.yml — reviewed text-mismatch dispositions.

The actions pipeline logs two non-blocking text-difference errors
(`JoinedRowTextMismatch` and `ActionTextMismatch`). Once a person has reviewed
a difference, its accepted disposition is recorded in this hand-authored file
so the same difference is not logged again.

An entry is keyed to the error type, the action, the source document and BOTH
exact texts. If either text changes, the entry no longer matches and the
mismatch is logged again; a new report is a different source document and is
logged too. The recorded entries are validated strictly, like
`action_relationships.yml`: malformed, duplicate, unknown-action or stale
entries (an entry whose error type/action/source no longer raises any
mismatch) are process-fatal.
"""
import datetime
import re
from pathlib import Path

import yaml

TEXT_REVIEWS_PATH = Path(__file__).parent / "action_text_reviews.yml"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

MISMATCH_TYPES = ("JoinedRowTextMismatch", "ActionTextMismatch")
DISPOSITIONS = ("source_error", "wording_change", "wrong_pairing", "unsure")
FIELDS = (
    "error_type", "action_id", "source_slug",
    "source_text", "plan_text",
    "disposition", "reason", "reviewed_on",
)


class InvalidTextReviewFile(ValueError):
    """A malformed, duplicate or stale curated text-review file. Process-fatal."""


def _iso_date(value, where: str) -> str:
    if isinstance(value, datetime.datetime):
        raise InvalidTextReviewFile(
            f"{where} has reviewed_on {value!r}; must be an ISO date YYYY-MM-DD")
    if isinstance(value, datetime.date):
        text = value.isoformat()
    elif isinstance(value, str) and DATE_RE.match(value):
        text = value
    else:
        raise InvalidTextReviewFile(
            f"{where} has reviewed_on {value!r}; must be an ISO date YYYY-MM-DD")
    try:
        datetime.date.fromisoformat(text)
    except ValueError as err:
        raise InvalidTextReviewFile(
            f"{where} has reviewed_on {value!r}; must be an ISO date YYYY-MM-DD") from err
    return text


def mismatch_key(error: dict):
    """`(error_type, action_id, source_slug, source_text, plan_text)` or None.

    The context field names differ per error type: a joined row has
    `joined_text`/`anchor_text` and `source_slug`; an annex observation has
    `annex_text`/`plan_text` and `report_slug`.
    """
    if not isinstance(error, dict):
        return None
    error_type = error.get("error_type")
    context = error.get("context") or {}
    if error_type == "JoinedRowTextMismatch":
        return (error_type, context.get("action_id"), context.get("source_slug"),
                context.get("joined_text"), context.get("anchor_text"))
    if error_type == "ActionTextMismatch":
        return (error_type, context.get("action_id"), context.get("report_slug"),
                context.get("annex_text"), context.get("plan_text"))
    return None


def entry_key(entry: dict) -> tuple:
    return (entry["error_type"], entry["action_id"], entry["source_slug"],
            entry["source_text"], entry["plan_text"])


def entry_identity(entry: dict) -> tuple:
    return (entry["error_type"], entry["action_id"], entry["source_slug"])


def _read_raw(path):
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise InvalidTextReviewFile(f"{path} is not valid YAML: {e}") from e
    if not isinstance(raw, dict):
        raise InvalidTextReviewFile(f"{path} must be a mapping")
    return raw


def load_text_reviews(path, known_action_ids, *, current_identities=None) -> list:
    """Load and strictly validate the curated text-review dispositions.

    `known_action_ids` is checked when not None. `current_identities` is the
    set of `(error_type, action_id, source_slug)` triples that currently raise
    a mismatch in the whole corpus; when supplied, every entry must match one
    or it is stale and fatal. Partial/scoped callers that cannot see the whole
    corpus pass None to skip the staleness check.
    """
    if path is None:
        return []
    path = Path(path)
    if not path.exists():
        return []
    raw = _read_raw(path)
    allowed = {"text_reviews"}
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise InvalidTextReviewFile(
            f"{path} has unknown top-level key(s) {unknown}; allowed: {sorted(allowed)}")
    entries = raw.get("text_reviews")
    if entries is None:
        entries = []
    if not isinstance(entries, list):
        raise InvalidTextReviewFile(f"{path} 'text_reviews' must be a list")

    known = None if known_action_ids is None else set(known_action_ids)
    current = None if current_identities is None else set(current_identities)
    out = []
    seen_identities = {}
    allowed_fields = set(FIELDS)
    for index, entry in enumerate(entries):
        where = f"{path} text_reviews[{index}]"
        if not isinstance(entry, dict):
            raise InvalidTextReviewFile(f"{where} is not a mapping")
        unknown_fields = sorted(set(entry) - allowed_fields)
        missing_fields = sorted(allowed_fields - set(entry))
        if unknown_fields or missing_fields:
            raise InvalidTextReviewFile(
                f"{where} has unknown key(s) {unknown_fields} and missing key(s) "
                f"{missing_fields}; allowed: {list(FIELDS)}")
        for field in ("error_type", "action_id", "source_slug", "source_text",
                      "plan_text", "disposition", "reason"):
            value = entry[field]
            if not isinstance(value, str) or not value.strip():
                raise InvalidTextReviewFile(
                    f"{where} has {field} {value!r}; must be a non-empty string")
        error_type = entry["error_type"]
        if error_type not in MISMATCH_TYPES:
            raise InvalidTextReviewFile(
                f"{where} has error_type {error_type!r}; must be one of "
                f"{list(MISMATCH_TYPES)}")
        action_id = entry["action_id"].strip()
        if known is not None and action_id not in known:
            raise InvalidTextReviewFile(
                f"{where} has action_id {action_id!r}, which resolves to no action")
        source_slug = entry["source_slug"].strip()
        disposition = entry["disposition"]
        if disposition not in DISPOSITIONS:
            raise InvalidTextReviewFile(
                f"{where} has disposition {disposition!r}; must be one of "
                f"{list(DISPOSITIONS)}")
        reviewed_on = _iso_date(entry["reviewed_on"], where)
        item = {
            "error_type": error_type,
            "action_id": action_id,
            "source_slug": source_slug,
            "source_text": entry["source_text"],
            "plan_text": entry["plan_text"],
            "disposition": disposition,
            "reason": entry["reason"].strip(),
            "reviewed_on": reviewed_on,
        }
        identity = entry_identity(item)
        if identity in seen_identities:
            raise InvalidTextReviewFile(
                f"{where} repeats review for {identity!r} "
                f"(first at text_reviews[{seen_identities[identity]}])")
        seen_identities[identity] = index
        if current is not None and identity not in current:
            raise InvalidTextReviewFile(
                f"{where} is stale: no current {error_type} for action "
                f"{action_id!r} in source {source_slug!r} matches this entry")
        out.append(item)
    return out


def filter_text_mismatches(errors: list, reviews: list) -> list:
    """Drop mismatch errors covered exactly by a reviewed disposition."""
    keys = {entry_key(review) for review in reviews or []}
    if not keys:
        return list(errors)
    kept = []
    for error in errors:
        if mismatch_key(error) in keys:
            continue
        kept.append(error)
    return kept
