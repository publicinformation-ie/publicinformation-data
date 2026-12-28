"""Data-to-concept bindings: model, validation and the `bindings.json` document.

A binding links one field (and optionally one raw value) of a published dataset
to a concept or scheme in a registered vocabulary, with a match level. Source:
`reference/semantics/bindings.yml`. Mappings are never inferred from label
similarity: every `exact` or `close` binding cites evidence.
"""
from __future__ import annotations

import collections
import csv
import glob
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator

import yaml

from src.lib.motions_sources import MotionsSourcesError, body_csv_files
from src.lib.vocab_registry import Vocab, concept_ref
from src.lib.vocabulary_publish import SchemeError, fold

BINDINGS_PATH = "reference/semantics/bindings.yml"
MATCH_LEVELS = ("scheme", "exact", "close", "broad", "narrow", "unbound")
MAPPING_LEVELS = ("exact", "close", "broad", "narrow")
FULLY_BOUND = ("motions", "active-travel-allocations", "foi-disclosures")
ROW_STATE = "*"
BLANK = ""
# Datasets without a JSON Schema enum are fully bound over these fields instead.
REQUIRED_FIELDS = {"foi-disclosures": ["decision_status", "requester_type", "known_issues[].issue_type",
                                       "review_status", "date_received", "decision_date"]}
PRIMARY_FILE = {
    "motions": "motions.csv", "active-travel-allocations": "active-travel-allocations.csv",
    "foi-disclosures": "bodies/*.ndjson", "public-bodies": "public-bodies.csv", "public-body-actions": "actions.csv",
    "spc-meetings": "meetings.csv", "department-units": "units.csv", "staff-numbers": "staff-numbers.csv", "transport-raci": "rows.csv",
}


@dataclass
class Binding:
    dataset: str
    field: str
    match: str
    value: str | None = None
    target_scheme: str | None = None
    target_concept: str | None = None
    caveat: str = ""
    evidence: str = ""
    file: str | None = None

    @property
    def name(self) -> str:
        return f"{self.dataset}.{self.field}" + (f"[{self.value}]" if self.value is not None else "")


def load_source(repo: Path) -> dict[str, Any] | None:
    path = repo / BINDINGS_PATH
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None


def parse_bindings(raw: dict[str, Any]) -> list[Binding]:
    out = []
    for i, b in enumerate(raw.get("bindings") or []):
        if not isinstance(b, dict) or not b.get("dataset") or not b.get("field"):
            raise SchemeError(f"bindings.yml entry {i}: needs 'dataset' and 'field'")
        value = None if "value" not in b else ("" if b["value"] is None else str(b["value"]))
        target = b.get("target") or {}
        bd = Binding(dataset=str(b["dataset"]), field=str(b["field"]), match=str(b.get("match", "")), value=value,
                     target_scheme=target.get("scheme"), target_concept=target.get("concept"),
                     caveat=str(b.get("caveat") or "").strip(), evidence=str(b.get("evidence") or "").strip(),
                     file=b.get("file"))
        out.append(bd)
    return out


def dataset_schema(public: Path, dataset: str) -> dict[str, Any] | None:
    path = public / "schemas" / f"{dataset}.schema.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def schema_field_names(schema: Any) -> set[str]:
    names: set[str] = set()

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "properties" and isinstance(v, dict):
                    names.update(v)
                walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)

    walk(schema)
    return names


def schema_enums(schema: Any) -> list[tuple[str, list[Any]]]:
    """(field name, enum values) for every property constrained by `enum`, at any depth."""
    out: list[tuple[str, list[Any]]] = []

    def walk(o: Any, name: str | None) -> None:
        if isinstance(o, dict):
            if "enum" in o and name:
                out.append((name, list(o["enum"])))
            for k, v in o.items():
                if k == "properties" and isinstance(v, dict):
                    for pname, pv in v.items():
                        walk(pv, pname)
                elif k == "items":
                    walk(v, name)
                elif k != "enum":
                    walk(v, None)
        elif isinstance(o, list):
            for x in o:
                walk(x, None)

    walk(schema, None)
    return out


def _dataset_known(repo: Path, dataset: str) -> bool:
    return (repo / "public/catalog" / f"dataset-{dataset}.ttl").exists() or (repo / "public/schemas" / f"{dataset}.schema.json").exists()


def validate_bindings(repo: Path, bindings: list[Binding], vocabs: dict[str, Vocab]) -> None:
    """Fail closed on any structural problem; value coverage is checked separately."""
    public = repo / "public"
    seen: set[tuple[str, str, str | None]] = set()
    for b in bindings:
        if b.match not in MATCH_LEVELS:
            raise SchemeError(f"binding {b.name}: match level '{b.match}' is not one of {list(MATCH_LEVELS)}")
        key = (b.dataset, b.field, b.value)
        if key in seen:
            raise SchemeError(f"binding {b.name}: duplicate binding")
        seen.add(key)
        if not _dataset_known(repo, b.dataset):
            raise SchemeError(f"binding {b.name}: unknown dataset '{b.dataset}'")
        if b.field != ROW_STATE and "[]" not in b.field:
            columns = file_columns(repo, b)
            if columns is not None and b.field not in columns:
                raise SchemeError(f"binding {b.name}: field '{b.field}' is not a column of {data_file(repo, b).relative_to(public)}")
        if b.match == "unbound":
            if not b.caveat:
                raise SchemeError(f"binding {b.name}: an unbound binding needs a caveat saying why")
            if b.target_scheme or b.target_concept:
                raise SchemeError(f"binding {b.name}: an unbound binding has no target")
            continue
        if b.match == "scheme":
            if not b.target_scheme or b.target_concept:
                raise SchemeError(f"binding {b.name}: a scheme binding targets a scheme only")
            if b.value is not None:
                raise SchemeError(f"binding {b.name}: a scheme binding covers every value; omit 'value'")
            if b.target_scheme not in vocabs:
                raise SchemeError(f"binding {b.name}: target scheme '{b.target_scheme}' is not a registered vocabulary")
            continue
        if not b.target_concept or b.target_scheme:
            raise SchemeError(f"binding {b.name}: a {b.match} binding targets one concept")
        concept_ref(vocabs, b.target_concept)  # dangling target raises, naming the target
        if b.value is None and b.field != ROW_STATE:
            raise SchemeError(f"binding {b.name}: a {b.match} binding maps one source value; give 'value' (or use field '*')")
        if b.match in ("exact", "close") and not b.evidence:
            raise SchemeError(f"binding {b.name}: {b.match} binding needs evidence (source, code map or reviewed decision)")


def _iter_values(paths: Iterable[Path], field: str, *, skip_flagged: bool = False) -> Iterator[str]:
    """Values of `field` in a CSV or NDJSON dataset. With skip_flagged, an NDJSON row that carries a
    known_issues entry for this field is skipped: its text is documented as not mapped."""
    parts = field.replace("[]", "").split(".")
    for path in paths:
        if path.suffix == ".csv":
            with path.open(newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    yield row.get(parts[-1], "") or BLANK
        else:
            with path.open(encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    record = json.loads(line)
                    if skip_flagged and any(isinstance(k, dict) and k.get("field") == parts[-1]
                                            for k in record.get("known_issues") or []):
                        continue
                    yield from _extract(record, parts)


def _extract(node: Any, parts: list[str]) -> Iterator[str]:
    if isinstance(node, list):
        for x in node:
            yield from _extract(x, parts)
        return
    if not parts:
        yield BLANK if node in (None, "") else str(node)
        return
    if isinstance(node, dict):
        yield from _extract(node.get(parts[0]), parts[1:])
    elif node is None and parts:
        yield BLANK


def data_file(repo: Path, b: Binding) -> Path:
    rel = b.file or PRIMARY_FILE.get(b.dataset)
    if not rel:
        raise SchemeError(f"binding {b.name}: no data file known for dataset '{b.dataset}'; set 'file'")
    return repo / "public/latest" / b.dataset / rel


def data_sources(repo: Path, b: Binding) -> list[Path]:
    """Committed source files to read values from; motions reads the checked per-council CSVs."""
    if b.file is None and b.dataset == "motions":
        try:
            return body_csv_files(repo / "public/latest/motions")
        except MotionsSourcesError as exc:
            raise SchemeError(str(exc)) from exc
    return sorted(Path(name) for name in glob.glob(str(data_file(repo, b))))


def file_columns(repo: Path, b: Binding) -> set[str] | None:
    """Column names of the binding's data file (None when the file is not present)."""
    matches = data_sources(repo, b)
    if not matches:
        return None
    path = Path(matches[0])
    if path.suffix == ".csv":
        with path.open(newline="", encoding="utf-8") as fh:
            return set(next(csv.reader(fh), []))
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                return set(json.loads(line))
    return set()


def value_problems(repo: Path, bindings: list[Binding], vocabs: dict[str, Vocab]) -> list[str]:
    """For each scheme binding, published values that are neither concepts of the scheme nor
    bound to a missingness concept on the same field. Rows carrying a known_issues entry for the
    field are exempt: the pipeline kept their raw text and flagged it."""
    problems = []
    for b in bindings:
        if b.match != "scheme" or not b.target_scheme:
            continue
        vocab = vocabs[b.target_scheme]
        missing_bound = {x.value for x in bindings if x.dataset == b.dataset and x.field == b.field and x.value is not None
                         and x.target_concept and x.target_concept.startswith("missingness:")}
        counts = collections.Counter(_iter_values(data_sources(repo, b), b.field, skip_flagged=True))
        bad = {v: n for v, n in counts.items() if vocab.resolve(v) is None and v not in missing_bound}
        for v, n in sorted(bad.items(), key=lambda kv: (-kv[1], kv[0])):
            problems.append(f"{b.name}: value {v!r} ({n} rows) is not a {vocab.id} concept and has no missingness binding")
    return problems


def _norm_enum(value: Any) -> str:
    return "_".join(str(value).casefold().replace("-", " ").split())


def missingness_problems(repo: Path, bindings: list[Binding]) -> list[str]:
    """Schema enum values equal to a missingness notation that lack a missingness binding."""
    notations = {"not_recorded", "not_assessed", "not_stated", "unknown", "unmatched", "withheld", "held", "failed", "not_applicable"}
    problems = []
    for schema_path in sorted((repo / "public/schemas").glob("*.schema.json")):
        dataset = schema_path.name[: -len(".schema.json")]
        for field, values in schema_enums(json.loads(schema_path.read_text(encoding="utf-8"))):
            for v in values:
                if v is None or _norm_enum(v) not in notations:
                    continue
                ok = any(b.dataset == dataset and b.field.split(".")[-1] == field and b.value is not None
                         and _norm_enum(b.value) == _norm_enum(v) and (b.target_concept or "").startswith("missingness:")
                         for b in bindings)
                if not ok:
                    problems.append(f"{dataset}.{field}: enum value {v!r} is a missingness notation with no missingness binding")
    return problems


def completeness_problems(repo: Path, bindings: list[Binding]) -> list[str]:
    """Fully bound datasets: every schema enum field and every required FOI field has a binding."""
    problems = []
    for dataset in FULLY_BOUND:
        schema = dataset_schema(repo / "public", dataset)
        bound = {b.field for b in bindings if b.dataset == dataset}
        needed = list(REQUIRED_FIELDS.get(dataset, []))
        if schema:
            needed += [f for f, _ in schema_enums(schema)]
        for f in dict.fromkeys(needed):
            if f not in bound:
                problems.append(f"{dataset}.{f}: field has no binding (add one, or an 'unbound' binding with a caveat)")
    return problems


def build_bindings_doc(bindings: list[Binding], vocabs: dict[str, Vocab], *, reviewed_by: str | None,
                       last_verified: str) -> dict[str, Any]:
    entries = []
    for b in sorted(bindings, key=lambda x: (x.dataset, x.field, x.value or "")):
        target = None
        version = None
        if b.target_scheme:
            v = vocabs[b.target_scheme]
            target = {"kind": "scheme", "uri": v.scheme_uri, "vocabulary": v.id}
            version = v.version
        elif b.target_concept:
            v, c = concept_ref(vocabs, b.target_concept)
            target = {"kind": "concept", "uri": c.uri, "vocabulary": v.id}
            version = v.version
        entry: dict[str, Any] = {"dataset": b.dataset, "field": b.field, "source_value": b.value, "target": target,
                                 "match_level": b.match, "vocabulary_version": version, "caveat": b.caveat or None,
                                 "evidence": b.evidence or None, "reviewer": reviewed_by, "last_verified": last_verified}
        if b.match == "scheme":
            entry["data_file"] = f"latest/{b.dataset}/{b.file or PRIMARY_FILE.get(b.dataset, '')}"
        entries.append(entry)
    return {"schema_version": 1, "reviewed_by": reviewed_by, "last_verified": last_verified, "bindings": entries}
