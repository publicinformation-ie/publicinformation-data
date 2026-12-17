"""Declarative metric evaluator: pure Python over a published CSV.

A formula is plain data. An aggregate is one of `count`, `count_distinct`, `sum` or `ratio`:

    {aggregate: sum, field: allocation_eur, filters: [{field: funding_stream, op: eq, value: active_travel}],
     group_by: [year]}
    {aggregate: ratio, numerator: <aggregate>, denominator: <aggregate>, group_by: [...],
     include_missing: false}

Filter operators are eq, in, not_in, gte, lte, blank and not_blank. A group-by entry is a field name or
`year(<date field>)`. For a `ratio`, a row whose value in a field used by a numerator filter is bound to a
missingness concept (`missing`: field -> set of values) is excluded from the numerator and the denominator,
unless the formula sets `include_missing: true`. A ratio over an empty denominator is None.
"""
from __future__ import annotations

import csv
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable

AGGREGATES = ("count", "count_distinct", "sum", "ratio")
OPERATORS = ("eq", "in", "not_in", "gte", "lte", "blank", "not_blank")
_YEAR = re.compile(r"^year\(([A-Za-z_][A-Za-z0-9_]*)\)$")

Row = dict[str, str]
Missing = dict[str, set[str]]


class FormulaError(Exception):
    pass


def read_rows(path: Path) -> list[Row]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _filters(node: dict[str, Any]) -> list[dict[str, Any]]:
    return list(node.get("filters") or [])


def group_field(spec: str) -> str:
    m = _YEAR.match(spec)
    return m.group(1) if m else spec


def formula_fields(formula: dict[str, Any]) -> set[str]:
    """Every dataset column the formula reads."""
    fields = {group_field(g) for g in formula.get("group_by") or []}
    nodes = [formula]
    if formula.get("aggregate") == "ratio":
        nodes += [formula.get("numerator") or {}, formula.get("denominator") or {}]
    for n in nodes:
        if n.get("field"):
            fields.add(n["field"])
        fields.update(f["field"] for f in _filters(n))
    return fields


def validate(formula: dict[str, Any]) -> None:
    agg = formula.get("aggregate")
    if agg not in AGGREGATES:
        raise FormulaError(f"aggregate {agg!r} is not one of {list(AGGREGATES)}")
    if agg == "ratio":
        for part in ("numerator", "denominator"):
            sub = formula.get(part)
            if not isinstance(sub, dict) or sub.get("aggregate") not in ("count", "count_distinct", "sum"):
                raise FormulaError(f"ratio needs a {part} that is a count, count_distinct or sum")
            validate(sub)
        if formula.get("include_missing") and not formula.get("include_missing_reason"):
            raise FormulaError("include_missing: true needs include_missing_reason")
    elif not formula.get("field"):
        raise FormulaError(f"{agg} needs a 'field'")
    for f in _filters(formula):
        if f.get("op") not in OPERATORS:
            raise FormulaError(f"filter operator {f.get('op')!r} is not one of {list(OPERATORS)}")
        if f["op"] in ("blank", "not_blank"):
            continue
        if "value" not in f:
            raise FormulaError(f"filter on {f.get('field')} needs a value")
        if f["op"] in ("in", "not_in") and not isinstance(f["value"], list):
            raise FormulaError(f"filter {f['op']} on {f.get('field')} needs a list")


def _num(text: str) -> Decimal | None:
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _compare(cell: str, value: Any, op: str) -> bool:
    a, b = _num(cell), _num(str(value))
    if a is not None and b is not None:
        return a >= b if op == "gte" else a <= b
    return (cell >= str(value)) if op == "gte" else (cell <= str(value))


def matches(row: Row, flt: dict[str, Any]) -> bool:
    cell = row.get(flt["field"], "")
    op = flt["op"]
    if op == "blank":
        return cell == ""
    if op == "not_blank":
        return cell != ""
    if op == "eq":
        return cell == str(flt["value"])
    if op == "in":
        return cell in {str(v) for v in flt["value"]}
    if op == "not_in":
        return cell not in {str(v) for v in flt["value"]}
    return cell != "" and _compare(cell, flt["value"], op)


def _select(rows: Iterable[Row], node: dict[str, Any]) -> list[Row]:
    return [r for r in rows if all(matches(r, f) for f in _filters(node))]


def _key(row: Row, group_by: list[str]) -> tuple[str, ...]:
    out = []
    for g in group_by:
        m = _YEAR.match(g)
        out.append((row.get(m.group(1), "")[:4]) if m else row.get(g, ""))
    return tuple(out)


def _number(d: Decimal) -> int | float:
    return int(d) if d == d.to_integral_value() else float(d)


def _scalar(rows: list[Row], node: dict[str, Any]) -> Decimal:
    agg, field = node["aggregate"], node["field"]
    sel = _select(rows, node)
    if agg == "count":
        return Decimal(sum(1 for r in sel if r.get(field, "") != ""))
    if agg == "count_distinct":
        return Decimal(len({r[field] for r in sel if r.get(field, "") != ""}))
    total = Decimal(0)
    for r in sel:
        n = _num(r.get(field, ""))
        if n is not None:
            total += n
    return total


def _excluded(row: Row, fields: set[str], missing: Missing) -> bool:
    return any(row.get(f, "") in missing.get(f, set()) for f in fields)


def evaluate(formula: dict[str, Any], rows: list[Row], *, missing: Missing | None = None,
             group_by: list[str] | None = None) -> Any:
    """A number (or None for an empty ratio), or {group key tuple: number} when grouped.

    `group_by` overrides the formula's own grouping.
    """
    validate(formula)
    missing = missing or {}
    groups = list(formula.get("group_by") or []) if group_by is None else list(group_by)
    buckets: dict[tuple[str, ...], list[Row]] = {}
    for r in rows:
        buckets.setdefault(_key(r, groups), []).append(r)
    if not groups:
        buckets = {(): rows}

    def one(bucket: list[Row]) -> int | float | None:
        if formula["aggregate"] != "ratio":
            return _number(_scalar(bucket, formula))
        num, den = formula["numerator"], formula["denominator"]
        if not formula.get("include_missing"):
            fields = {f["field"] for f in _filters(num)}
            bucket = [r for r in bucket if not _excluded(r, fields, missing)]
        d = _scalar(bucket, den)
        if d == 0:
            return None
        return round(float(_scalar(bucket, num) / d), 6)

    if not groups:
        return one(rows)
    return {k: one(v) for k, v in sorted(buckets.items())}
