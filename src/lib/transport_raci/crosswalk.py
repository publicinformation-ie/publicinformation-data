"""The stage anchor tables that sit beside the transport RACI master.

They have their own loader, so the shared ``Master`` loader and the handoff
migration never read them. Loading fails closed on a missing table or a wrong
header; :func:`validate_crosswalk` collects every rule failure, and a caller
that sees errors must write nothing.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field, fields
from datetime import date
from pathlib import Path

from .model import LEAK_REF, MASTER_DIR
from .validate import ValidationError

PLACEMENT_STATUSES = ("confirmed", "candidate", "none")
# Their term against ours.
COMPARISONS = ("same", "wider", "narrower", "overlaps", "none")


@dataclass(frozen=True)
class ManagementFunction:
    function_id: str
    name: str
    definition: str
    sort_order: int


@dataclass(frozen=True)
class StageFunction:
    stage_id: str
    function_id: str
    status: str
    reason: str
    source_ref: str


@dataclass(frozen=True)
class Framework:
    framework_id: str
    name: str
    edition: str
    publisher: str
    url: str
    scope_note: str
    checked_on: str


@dataclass(frozen=True)
class ExternalTerm:
    framework_id: str
    term_id: str
    label: str
    kind: str
    source_ref: str
    sort_order: int


@dataclass(frozen=True)
class CrosswalkLink:
    framework_id: str
    term_id: str
    stage_id: str
    comparison: str
    note: str


@dataclass(frozen=True)
class Crosswalk:
    functions: list[ManagementFunction] = field(default_factory=list)
    placements: list[StageFunction] = field(default_factory=list)
    frameworks: list[Framework] = field(default_factory=list)
    terms: list[ExternalTerm] = field(default_factory=list)
    links: list[CrosswalkLink] = field(default_factory=list)

    def placement_by_stage(self) -> dict[str, StageFunction]:
        return {placement.stage_id: placement for placement in self.placements}

    def terms_for(self, framework_id: str) -> list[ExternalTerm]:
        return sorted(
            (term for term in self.terms if term.framework_id == framework_id),
            key=lambda term: term.sort_order)

    def links_for(self, framework_id: str, term_id: str) -> list[CrosswalkLink]:
        return [link for link in self.links
                if (link.framework_id, link.term_id) == (framework_id, term_id)]


def _read(root: Path, name: str, record: type) -> list[dict[str, str]]:
    path = root / f"{name}.csv"
    if not path.exists():
        raise ValueError(f"crosswalk table {name!r} is missing: {path}")
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        expected = [item.name for item in fields(record)]
        if reader.fieldnames != expected:
            raise ValueError(
                f"{path.name}: expected header {expected!r}, found {reader.fieldnames!r}")
        rows = []
        for line_number, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(
                    f"{path.name} line {line_number}: more cells than header columns")
            rows.append({key: (value or "").strip() for key, value in row.items()})
        return rows


def _integer(value: str, *, table: str, key: str) -> int:
    try:
        return int(value)
    except ValueError:
        raise ValueError(
            f"{table}: sort_order for {key!r} must be an integer, found {value!r}"
        ) from None


def load_crosswalk(directory: Path | str | None = None) -> Crosswalk:
    """Read the tables into typed records, without validating them."""
    root = Path(directory) if directory is not None else MASTER_DIR
    functions = [
        ManagementFunction(
            row["function_id"], row["name"], row["definition"],
            _integer(row["sort_order"], table="management_functions",
                     key=row["function_id"]))
        for row in _read(root, "management_functions", ManagementFunction)
    ]
    placements = [
        StageFunction(**row)
        for row in _read(root, "stage_functions", StageFunction)
    ]
    frameworks = [
        Framework(**row)
        for row in _read(root, "crosswalk_frameworks", Framework)
    ]
    terms = [
        ExternalTerm(
            row["framework_id"], row["term_id"], row["label"], row["kind"],
            row["source_ref"],
            _integer(row["sort_order"], table="crosswalk_terms",
                     key=f"{row['framework_id']}|{row['term_id']}"))
        for row in _read(root, "crosswalk_terms", ExternalTerm)
    ]
    links = [
        CrosswalkLink(**row)
        for row in _read(root, "crosswalk_links", CrosswalkLink)
    ]
    return Crosswalk(functions=functions, placements=placements,
                     frameworks=frameworks, terms=terms, links=links)


def validate_crosswalk(
        crosswalk: Crosswalk, stage_ids: set[str]) -> list[ValidationError]:
    errors: list[ValidationError] = []

    def add(table: str, key: str, message: str) -> None:
        errors.append(ValidationError(table, key, message))

    def public(table: str, key: str, name: str, text: str) -> None:
        if LEAK_REF.search(text):
            add(table, key, f"{name} carries an internal reference")

    function_ids: set[str] = set()
    for function in crosswalk.functions:
        key = function.function_id
        if not key or key in function_ids:
            add("management_functions", key, "function_id is blank or duplicate")
        function_ids.add(key)
        for name in ("name", "definition"):
            text = getattr(function, name)
            if not text:
                add("management_functions", key, f"{name} is required")
            public("management_functions", key, name, text)

    placed: set[str] = set()
    for placement in crosswalk.placements:
        key = placement.stage_id

        def bad(message: str) -> None:
            add("stage_functions", key, message)

        if key not in stage_ids:
            bad("unknown stage")
        if key in placed:
            bad("stage is placed more than once")
        placed.add(key)
        if placement.status not in PLACEMENT_STATUSES:
            bad(f"unknown status {placement.status!r}")
        if placement.function_id and placement.function_id not in function_ids:
            bad(f"unknown function {placement.function_id!r}")
        if placement.status in ("confirmed", "candidate"):
            if not placement.function_id:
                bad("a placed stage needs a function")
            if not placement.source_ref:
                bad("a placed stage needs a source_ref")
        if placement.status == "none":
            if placement.function_id or placement.source_ref:
                bad("status none takes no function and no source_ref")
        if placement.status in ("candidate", "none") and not placement.reason:
            bad(f"status {placement.status} needs a reason")
        public("stage_functions", key, "reason", placement.reason)
    for stage_id in sorted(stage_ids - placed):
        add("stage_functions", stage_id, "stage has no placement")

    framework_ids: set[str] = set()
    for framework in crosswalk.frameworks:
        key = framework.framework_id
        table = "crosswalk_frameworks"
        if not key or key in framework_ids:
            add(table, key, "framework_id is blank or duplicate")
        framework_ids.add(key)
        if not crosswalk.terms_for(key):
            add(table, key, "framework has no terms")
        for name in ("name", "edition", "publisher", "scope_note"):
            if not getattr(framework, name):
                add(table, key, f"{name} is required")
        for name in ("name", "edition", "scope_note"):
            public(table, key, name, getattr(framework, name))
        if not framework.url.startswith("https://"):
            add(table, key, "url must start with https://")
        try:
            date.fromisoformat(framework.checked_on)
        except ValueError:
            add(table, key, "checked_on must be a YYYY-MM-DD date")

    term_keys: set[tuple[str, str]] = set()
    for term in crosswalk.terms:
        key = f"{term.framework_id}|{term.term_id}"
        table = "crosswalk_terms"
        if term.framework_id not in framework_ids:
            add(table, key, "unknown framework")
        if not term.term_id or (term.framework_id, term.term_id) in term_keys:
            add(table, key, "term_id is blank or duplicate")
        term_keys.add((term.framework_id, term.term_id))
        for name in ("label", "kind", "source_ref"):
            if not getattr(term, name):
                add(table, key, f"{name} is required")
        public(table, key, "label", term.label)

    link_keys: set[tuple[str, str, str]] = set()
    for link in crosswalk.links:
        key = f"{link.framework_id}|{link.term_id}|{link.stage_id}"
        table = "crosswalk_links"
        if (link.framework_id, link.term_id) not in term_keys:
            add(table, key, "unknown term")
        if (link.framework_id, link.term_id, link.stage_id) in link_keys:
            add(table, key, "duplicate link")
        link_keys.add((link.framework_id, link.term_id, link.stage_id))
        if link.comparison not in COMPARISONS:
            add(table, key, f"unknown comparison {link.comparison!r}")
        if link.comparison == "none":
            if link.stage_id:
                add(table, key, "a none line takes no stage")
            if not link.note:
                add(table, key, "a none line needs a note")
        elif link.stage_id not in stage_ids:
            add(table, key, "unknown stage")
        public(table, key, "note", link.note)

    for framework_id, term_id in sorted(term_keys):
        key = f"{framework_id}|{term_id}"
        comparisons = [
            link.comparison
            for link in crosswalk.links_for(framework_id, term_id)]
        if not comparisons:
            add("crosswalk_terms", key, "term has no crosswalk line")
        elif "none" in comparisons and len(comparisons) > 1:
            add("crosswalk_terms", key, "none sits alongside another line")
    return errors
