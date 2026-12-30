"""Withhold published values that were read wrongly from a disclosure log.

The list is committed in the FOI pipeline. ``logs`` withholds every description of
a log and is keyed by its URL (with or without https), so it still holds when the
log is read again and its row ids change. ``rows`` empties named fields of one
row_id. It is applied where data is published, after deduplication, which compares
these values.
"""
import json
from pathlib import Path

LIST_PATH = (Path(__file__).resolve().parents[2]
             / "pipelines/foi_pipeline/steps/export_status/withheld.json")
WITHHELD_TEXT = ("Description withheld while we correct an error in how it was read from the log. "
                 "See the source log.")
ERROR_TYPE = "ValueWithheld"


def _list() -> dict:
    return json.loads(LIST_PATH.read_text(encoding="utf-8"))


def withheld_files() -> dict:
    return _list()["logs"]


def withheld_rows() -> dict:
    return _list()["rows"]


def _address(url) -> str:
    return str(url or "").split("://", 1)[-1]


def is_withheld(file_url) -> bool:
    return _address(file_url) in {_address(u) for u in withheld_files()}


def withhold(row: dict) -> dict:
    """The row as it may be published. Ids and every unlisted field are unchanged."""
    changes: dict = {field: None for field in withheld_rows().get(row.get("row_id"), {}).get("fields", [])}
    if is_withheld(row.get("file_url")):
        changes["request_description"] = WITHHELD_TEXT
    if not changes:
        return row
    issues = [i for i in row.get("known_issues") or []
              if not (isinstance(i, dict) and i.get("field") in changes)]
    issues += [{"field": field, "issue_type": ERROR_TYPE} for field in changes]
    return {**row, **changes, "known_issues": issues}


def withheld_errors(rows: list) -> list:
    """One error per withheld log and per row with withheld fields, for errors.json."""
    errors = []
    for file_url, entry in withheld_files().items():
        count = sum(_address(r.get("file_url")) == _address(file_url) for r in rows)
        if count:
            errors.append({
                "error_type": ERROR_TYPE,
                "error_message": f"{count} descriptions withheld: {entry['reason']}",
                "context": {"file_url": file_url, "public_body_id": entry["public_body_id"],
                            "rows": count},
            })
    listed = withheld_rows()
    for row in rows:
        entry = listed.get(row.get("row_id"))
        if entry:
            errors.append({
                "error_type": ERROR_TYPE,
                "error_message": f"{', '.join(entry['fields'])} withheld: {entry['reason']}",
                "context": {"file_url": row["file_url"], "public_body_id": row.get("public_body_id"),
                            "row_id": row["row_id"]},
            })
    return errors
