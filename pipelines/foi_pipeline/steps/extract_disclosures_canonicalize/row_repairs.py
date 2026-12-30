"""Repairs to canonical records that keep every other record's row_id.

Merging at this stage, after ids are assigned, means only the absorbed row's id
disappears. Merging earlier would renumber every row that follows it.
"""
import re

from lib.column_map import CANONICAL_COLUMNS

# The publisher's own mark that a row carries on the request above: "X - cont".
_CONTINUED = re.compile(
    r"(?P<ref>.*\d\.?)\s*[-–]?\s*\(?(?:continued|cont[’']d|contd|cont)\.?\)?", re.IGNORECASE)


def _error(record: dict, error_type: str, message: str) -> dict:
    return {
        "error_type": error_type,
        "error_message": message,
        "context": {
            "file_url": record["file_url"],
            "public_body_id": record["public_body_id"],
            "row_id": record["row_id"],
            "foi_reference_id": record.get("foi_reference_id"),
        },
    }


def _append(target: dict, extra: dict) -> None:
    """Add a continuation's text to its request and fill fields it lacks."""
    for key in CANONICAL_COLUMNS:
        if key == "foi_reference_id" or extra.get(key) in (None, ""):
            continue
        if key == "request_description" and target.get(key):
            target[key] = f"{target[key]} {extra[key]}"
        else:
            target[key] = extra[key]
    target["known_issues"] = [*target["known_issues"], *extra["known_issues"]]


def merge_marked_continuations(records: list) -> tuple[list, list]:
    """Join "X - cont" rows of one file into the request X directly above them."""
    out, errors = [], []
    for record in records:
        match = _CONTINUED.fullmatch(str(record.get("foi_reference_id") or "").strip())
        if not match:
            out.append(record)
            continue
        previous = out[-1] if out else {}
        if str(previous.get("foi_reference_id") or "").strip() != match["ref"].strip():
            errors.append(_error(record, "OrphanContinuation",
                                 "Marked as a continuation but the row above is another request"))
            out.append(record)
            continue
        conflicts = [
            key for key in CANONICAL_COLUMNS
            if key not in ("foi_reference_id", "request_description")
            and previous.get(key) not in (None, "") and record.get(key) not in (None, "")
            and previous[key] != record[key]
        ]
        if conflicts:
            errors.append(_error(record, "ContinuationConflict",
                                 f"Continuation disagrees with its request on {conflicts}"))
            out.append(record)
            continue
        _append(previous, record)
    return out, errors


def apply_row_overrides(records: list, overrides: dict) -> tuple[list, list]:
    """Apply row_overrides.json: corrections checked by a person against the source.

    Each entry is keyed by row_id and holds file_url, reason, expect (text the
    row's description must contain) and action:

    - set: replace the values in `fields`; `known_issues` records and logs why
    - append_to: the row is a fragment of the request `target`
    - duplicate_of: the same request is published as `target`
    - exclude: the row is not a request
    - log: the row stays as it is, and `error_type` is logged for it

    An entry whose row or target is not as recorded changes nothing and is logged.
    """
    by_id = {r["row_id"]: r for r in records}
    present = {r["file_url"] for r in records}
    removed, errors = set(), []
    for row_id, entry in overrides.items():
        if entry["file_url"] not in present:
            continue
        record = by_id.get(row_id)
        action = entry["action"]
        target = by_id.get(entry.get("target"))
        mismatch = (
            record is None or record["file_url"] != entry["file_url"]
            or entry["expect"] not in str(record.get("request_description") or "")
            or (action in ("append_to", "duplicate_of") and target is None)
        )
        if mismatch:
            stub = record or {"file_url": entry["file_url"], "public_body_id": None,
                              "row_id": row_id}
            errors.append(_error(stub, "RowOverrideMismatch",
                                 "Row or target differs from row_overrides.json; not applied"))
            continue
        if action == "log":
            errors.append(_error(record, entry["error_type"], entry["reason"]))
            continue
        if action == "set":
            record.update(entry["fields"])
            record["known_issues"] = [
                i for i in record["known_issues"] if i.get("field") not in entry["fields"]]
            for issue in entry.get("known_issues", []):
                record["known_issues"].append(dict(issue))
                errors.append(_error(record, issue["issue_type"], entry["reason"]))
            continue
        if action == "append_to":
            _append(target, record)
        elif action == "duplicate_of":
            errors.append(_error(record, "DuplicateAcrossFiles",
                                 f"Same request as {entry['target']}: {entry['reason']}"))
        elif action == "exclude":
            errors.append(_error(record, "ExcludedRow", entry["reason"]))
        else:
            raise ValueError(f"row_overrides.json: {row_id}: unknown action {action!r}")
        removed.add(row_id)
    return [r for r in records if r["row_id"] not in removed], errors
