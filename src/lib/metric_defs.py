"""Metric definitions: load, validate against the schema and bindings, compute worked examples."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from src.lib import metric_eval as me
from src.lib.motions_sources import MotionsSourcesError, body_csv_files
from src.lib.semantic_bindings import PRIMARY_FILE, Binding, dataset_schema, schema_field_names
from src.lib.vocab_registry import Vocab
from src.lib.vocabulary_publish import SchemeError

METRICS_DIR = "reference/semantics/metrics"
STATUS_URL = "https://data.publicinformation.ie/status.json"
REQUIRED = ("id", "title", "definition", "formula", "unit", "time_grain", "caveat", "version", "examples")


def load_sources(repo: Path) -> list[dict[str, Any]]:
    return [dict(yaml.safe_load(p.read_text(encoding="utf-8")), _file=p.name)
            for p in sorted((repo / METRICS_DIR).glob("*.yml"))]


def missing_values(bindings: list[Binding], dataset: str) -> me.Missing:
    """Values bound to a missingness concept, per field, for one dataset."""
    out: me.Missing = {}
    for b in bindings:
        if b.dataset == dataset and b.value is not None and (b.target_concept or "").startswith("missingness:"):
            out.setdefault(b.field, set()).add(b.value)
    return out


def _filters(formula: dict[str, Any]):
    nodes = [formula] + ([formula.get("numerator") or {}, formula.get("denominator") or {}] if formula.get("aggregate") == "ratio" else [])
    for n in nodes:
        yield from n.get("filters") or []


def validate_metric(repo: Path, dataset: str, m: dict[str, Any], bindings: list[Binding], vocabs: dict[str, Vocab]) -> None:
    mid = m.get("id", "?")
    for k in REQUIRED:
        if not m.get(k) and k != "examples":
            raise SchemeError(f"metric {mid}: missing '{k}'")
    if not isinstance(m.get("examples"), list) or not m["examples"]:
        raise SchemeError(f"metric {mid}: needs at least one worked example")
    try:
        me.validate(m["formula"])
    except me.FormulaError as exc:
        raise SchemeError(f"metric {mid}: {exc}") from exc
    schema = dataset_schema(repo / "public", dataset)
    if not schema:
        raise SchemeError(f"metric {mid}: dataset '{dataset}' has no JSON Schema")
    known = schema_field_names(schema)
    for field in sorted(me.formula_fields(m["formula"]) | {me.group_field(g) for g in m.get("optional_group_by") or []}):
        if field not in known:
            raise SchemeError(f"metric {mid}: field '{field}' is not in the {dataset} JSON Schema")
    for flt in _filters(m["formula"]):
        for b in bindings:
            if b.dataset == dataset and b.field == flt["field"] and b.match == "scheme" and b.target_scheme:
                values = flt.get("value", [])
                for v in values if isinstance(values, list) else [values]:
                    if vocabs[b.target_scheme].resolve(str(v)) is None:
                        raise SchemeError(f"metric {mid}: filter value {v!r} on {flt['field']} is not a {b.target_scheme} concept")


def status_entry(repo: Path, dataset: str) -> dict[str, Any]:
    for d in json.loads((repo / "public/status.json").read_text(encoding="utf-8"))["datasets"]:
        if d["id"] == dataset:
            return d
    raise SchemeError(f"dataset '{dataset}' is not in public/status.json")


def compute_example(m: dict[str, Any], rows: list[me.Row], missing: me.Missing, example: dict[str, Any]) -> dict[str, Any]:
    group_by = example.get("group_by")
    result = me.evaluate(m["formula"], rows, missing=missing, group_by=group_by)
    select = example.get("select")
    if select:
        dims = list(group_by if group_by is not None else m["formula"].get("group_by") or [])
        if set(select) != set(dims):
            raise SchemeError(f"metric {m['id']}: example select {sorted(select)} must name every group-by key {dims}")
        key = tuple(str(select[d]) for d in dims)
        if key not in result:
            raise SchemeError(f"metric {m['id']}: example group {dict(select)} has no rows")
        result = result[key]
    elif isinstance(result, dict):
        raise SchemeError(f"metric {m['id']}: a grouped example needs 'select'")
    return {"params": {k: example[k] for k in ("group_by", "select") if k in example}, "value": result}


def _read_dataset_rows(repo: Path, dataset: str) -> list[me.Row]:
    if dataset == "motions":
        try:
            files = body_csv_files(repo / "public/latest/motions")
        except MotionsSourcesError as exc:
            raise SchemeError(str(exc)) from exc
        rows: list[me.Row] = []
        for path in files:
            rows.extend(me.read_rows(path))
        return rows
    return me.read_rows(repo / "public/latest" / dataset / PRIMARY_FILE[dataset])


def build_metrics_doc(repo: Path, bindings: list[Binding], vocabs: dict[str, Vocab], *, reviewed_by: str | None) -> dict[str, Any]:
    out = []
    for src in load_sources(repo):
        dataset = src["dataset"]
        data_rel = f"latest/{dataset}/{PRIMARY_FILE[dataset]}"
        rows = _read_dataset_rows(repo, dataset)
        sha = status_entry(repo, dataset)["content_sha256"]
        missing = missing_values(bindings, dataset)
        for m in src["metrics"]:
            validate_metric(repo, dataset, m, bindings, vocabs)
            formula = m["formula"]
            excluded = sorted({v for f in {x["field"] for x in _filters(formula["numerator"])} if formula["aggregate"] == "ratio"
                               and not formula.get("include_missing") for v in missing.get(f, set())}) if formula["aggregate"] == "ratio" else []
            examples = []
            for ex in m["examples"]:
                e = compute_example(m, rows, missing, ex)
                e.update(content_sha256=sha, data_file=data_rel)
                examples.append(e)
            out.append({
                "id": m["id"], "dataset": dataset, "title": m["title"], "definition": " ".join(m["definition"].split()),
                "formula": formula, "optional_group_by": m.get("optional_group_by") or [], "unit": m["unit"],
                "time_grain": m["time_grain"], "source_columns": sorted(me.formula_fields(formula) | {me.group_field(g) for g in m.get("optional_group_by") or []}),
                "excluded_missing_values": excluded, "caveat": " ".join(m["caveat"].split()),
                "coverage": {"status_json": STATUS_URL, "dataset": dataset, "path": f"datasets[id={dataset}].coverage"},
                "version": m["version"], "reviewer": reviewed_by, "examples": examples,
            })
    return {"schema_version": 1, "reviewed_by": reviewed_by, "metrics": out}
