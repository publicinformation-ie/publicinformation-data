"""Map logged `error_type` names to the category published in status.json.

Only error types reviewed for the actions pipeline are mapped. Everything
else, including unknown types, fails closed as a fault.
"""

from __future__ import annotations

CATEGORIES: tuple[str, ...] = ("fault", "finding", "review")

ERROR_CATEGORIES: dict[str, str] = {
    "DeadlineDivergedAtFirstReport": "finding",
    "OutOfEditionReference": "finding",
    "DueDateDisagreement": "finding",
    "RelationshipCandidate": "review",
    "JoinedRowTextMismatch": "review",
    "ActionTextMismatch": "review",
}


def category_for(error_type: str) -> str:
    return ERROR_CATEGORIES.get(error_type, "fault")
