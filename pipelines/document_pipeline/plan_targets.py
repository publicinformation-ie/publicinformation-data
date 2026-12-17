"""Strict loaders for the curated Plan targets and terminology inputs.

`plan_targets.yml` holds the curated metric-key aliases, the confirmed target
table declarations, target cell overrides and glossary overrides.
`term_aliases.yml` holds the curated cross-edition term and metric wording
aliases. Both files are hand-authored source of truth next to documents.yml;
a malformed entry is process-fatal and names the offending entry.
"""
from __future__ import annotations

import datetime
import re
from pathlib import Path

import yaml

DOCUMENTS_PATH = Path(__file__).parent / "documents.yml"
PLAN_TARGETS_PATH = Path(__file__).parent / "plan_targets.yml"
TERM_ALIASES_PATH = Path(__file__).parent / "term_aliases.yml"

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
KEY_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

_PLAN_TARGETS_KEYS = {
    "reviewed_on", "metric_aliases", "target_tables", "target_overrides",
    "glossary_overrides",
}
_METRIC_ALIAS_REQUIRED = {"raw", "metric_key", "reason"}
_METRIC_ALIAS_ALLOWED = _METRIC_ALIAS_REQUIRED | {"sector", "doc"}
_TARGET_TABLE_REQUIRED = {"doc", "section", "source_table"}
_TARGET_TABLE_ALLOWED = _TARGET_TABLE_REQUIRED | {"source_pages"}
_TARGET_OVERRIDE_REQUIRED = {
    "doc", "source_table", "source_cell", "source_page", "evidence", "reviewed_on",
}
_TARGET_OVERRIDE_ALLOWED = _TARGET_OVERRIDE_REQUIRED | {
    "value", "unit", "metric", "year", "baseline_year", "baseline_value",
}
_TARGET_OVERRIDE_CORRECTIONS = {
    "value", "unit", "metric", "year", "baseline_year", "baseline_value",
}
_GLOSSARY_OVERRIDE_REQUIRED = {"doc", "term", "definition", "source_page", "evidence"}
_GLOSSARY_OVERRIDE_ALLOWED = _GLOSSARY_OVERRIDE_REQUIRED | {"reviewed_on"}

_TERM_ALIASES_KEYS = {"reviewed_on", "aliases"}
_ALIAS_REQUIRED = {"key", "kind", "terms"}
_ALIAS_ALLOWED = _ALIAS_REQUIRED | {"metric_key"}
_TERM_REQUIRED = {"doc_slug", "term"}
_TERM_ALLOWED = _TERM_REQUIRED | {"note"}

VALID_ALIAS_KINDS = ("term", "metric")
PLAN_SERIES_POLICY_ID = "climate-action-plan"


class InvalidPlanTargets(ValueError):
    """plan_targets.yml breaks its schema."""


class InvalidTermAliases(ValueError):
    """term_aliases.yml breaks its schema."""


def _iso_date(value, where: str, exc=ValueError) -> str:
    """Validate a YYYY-MM-DD date (YAML may give date or string)."""
    if isinstance(value, datetime.datetime):
        raise exc(f"{where} has reviewed_on {value!r}; must be an ISO date YYYY-MM-DD")
    if isinstance(value, datetime.date):
        text = value.isoformat()
    elif isinstance(value, str) and DATE_RE.match(value):
        text = value
    else:
        raise exc(f"{where} has reviewed_on {value!r}; must be an ISO date YYYY-MM-DD")
    try:
        datetime.date.fromisoformat(text)
    except ValueError as err:
        raise exc(f"{where} has reviewed_on {value!r}; must be an ISO date YYYY-MM-DD") from err
    return text


def _is_positive_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _non_empty_str(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _default_document_slugs() -> set:
    from documents import load_documents
    return {d["doc_slug"] for d in load_documents()}


def default_plan_edition_slugs(documents=None) -> set:
    """The curated Climate Action Plan edition slugs (the series' Plan docs)."""
    if documents is None:
        from documents import load_documents
        documents = load_documents()
    return {
        d["doc_slug"] for d in documents
        if d.get("policy_id") == PLAN_SERIES_POLICY_ID
        and d.get("policy_role") == "primary"
        and d.get("role") == "plan"
    }


def _load_yaml_mapping(path: Path, exc) -> dict:
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as err:
        raise exc(f"{path}: unreadable: {err}") from err
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise exc(f"{path}: top level must be a mapping")
    return raw


def _list_field(raw: dict, key: str, path: Path, exc) -> list:
    value = raw.get(key, [])
    if value is None:
        value = []
    if not isinstance(value, list):
        raise exc(f"{path}: `{key}` must be a list")
    return value


def _validate_doc(value, where: str, document_slugs: set, exc) -> str:
    if not _non_empty_str(value):
        raise exc(f"{where} has doc {value!r}; must be a non-empty document slug")
    slug = value.strip()
    if slug not in document_slugs:
        raise exc(f"{where} names document {slug!r}, which is not in documents.yml")
    return slug


def load_plan_targets(path=PLAN_TARGETS_PATH, document_slugs=None) -> dict:
    """Parse and validate `plan_targets.yml`. Raises InvalidPlanTargets.

    Returns normalized lists in file order. `document_slugs` defaults to the
    slugs in the committed documents.yml so a missing document is always fatal.
    """
    path = Path(path)
    if document_slugs is None:
        document_slugs = _default_document_slugs()
    document_slugs = set(document_slugs)
    raw = _load_yaml_mapping(path, InvalidPlanTargets)
    unknown = sorted(set(raw) - _PLAN_TARGETS_KEYS)
    if unknown:
        raise InvalidPlanTargets(
            f"{path}: unknown top-level key(s) {unknown}; allowed: {sorted(_PLAN_TARGETS_KEYS)}")
    reviewed_on = None
    if "reviewed_on" in raw and raw["reviewed_on"] is not None:
        reviewed_on = _iso_date(raw["reviewed_on"], f"{path}", InvalidPlanTargets)

    metric_aliases = []
    for index, item in enumerate(_list_field(raw, "metric_aliases", path, InvalidPlanTargets)):
        where = f"{path}: metric_aliases[{index}]"
        if not isinstance(item, dict):
            raise InvalidPlanTargets(f"{where} must be a mapping")
        unknown = sorted(set(item) - _METRIC_ALIAS_ALLOWED)
        missing = sorted(_METRIC_ALIAS_REQUIRED - set(item))
        if unknown or missing:
            raise InvalidPlanTargets(
                f"{where} has unknown key(s) {unknown} and missing key(s) {missing}; "
                f"allowed: {sorted(_METRIC_ALIAS_ALLOWED)}")
        if not _non_empty_str(item["raw"]):
            raise InvalidPlanTargets(f"{where} has raw {item['raw']!r}; must be a non-empty string")
        if not _non_empty_str(item["metric_key"]) or not KEY_RE.match(item["metric_key"].strip()):
            raise InvalidPlanTargets(
                f"{where} has metric_key {item['metric_key']!r}; must be a lowercase kebab identifier")
        if not _non_empty_str(item["reason"]):
            raise InvalidPlanTargets(f"{where} has reason {item['reason']!r}; must be non-empty")
        sector = item.get("sector")
        if sector is not None and not _non_empty_str(sector):
            raise InvalidPlanTargets(f"{where} has sector {sector!r}; must be a non-empty string or null")
        doc = item.get("doc")
        if doc is not None and not isinstance(doc, str):
            raise InvalidPlanTargets(f"{where} has doc {doc!r}; must be a document slug or null")
        doc = doc.strip() if isinstance(doc, str) else None
        if doc == "":
            doc = None
        if doc is not None and doc not in document_slugs:
            raise InvalidPlanTargets(f"{where} names document {doc!r}, which is not in documents.yml")
        metric_aliases.append({
            "raw": item["raw"].strip(),
            "metric_key": item["metric_key"].strip(),
            "reason": item["reason"].strip(),
            "sector": sector.strip() if isinstance(sector, str) else None,
            "doc": doc,
        })

    target_tables = []
    for index, item in enumerate(_list_field(raw, "target_tables", path, InvalidPlanTargets)):
        where = f"{path}: target_tables[{index}]"
        if not isinstance(item, dict):
            raise InvalidPlanTargets(f"{where} must be a mapping")
        unknown = sorted(set(item) - _TARGET_TABLE_ALLOWED)
        missing = sorted(_TARGET_TABLE_REQUIRED - set(item))
        if unknown or missing:
            raise InvalidPlanTargets(
                f"{where} has unknown key(s) {unknown} and missing key(s) {missing}; "
                f"allowed: {sorted(_TARGET_TABLE_ALLOWED)}")
        doc = _validate_doc(item["doc"], where, document_slugs, InvalidPlanTargets)
        section = item["section"]
        if not _non_empty_str(section):
            raise InvalidPlanTargets(f"{where} has section {section!r}; must be a non-empty string")
        source_table = item["source_table"]
        if not _non_empty_str(source_table):
            raise InvalidPlanTargets(
                f"{where} has source_table {source_table!r}; must be a non-empty string")
        pages = item.get("source_pages")
        if pages is not None:
            if (not isinstance(pages, list) or not pages
                    or any(not _is_positive_int(p) for p in pages)
                    or len(set(pages)) != len(pages)):
                raise InvalidPlanTargets(
                    f"{where} has source_pages {pages!r}; must be a non-empty list of "
                    "unique positive integers")
            pages = list(pages)
        target_tables.append({
            "doc": doc, "section": section.strip(),
            "source_table": source_table.strip(), "source_pages": pages,
        })

    target_overrides = []
    for index, item in enumerate(_list_field(raw, "target_overrides", path, InvalidPlanTargets)):
        where = f"{path}: target_overrides[{index}]"
        if not isinstance(item, dict):
            raise InvalidPlanTargets(f"{where} must be a mapping")
        unknown = sorted(set(item) - _TARGET_OVERRIDE_ALLOWED)
        missing = sorted(_TARGET_OVERRIDE_REQUIRED - set(item))
        if unknown or missing:
            raise InvalidPlanTargets(
                f"{where} has unknown key(s) {unknown} and missing key(s) {missing}; "
                f"allowed: {sorted(_TARGET_OVERRIDE_ALLOWED)}")
        if not _TARGET_OVERRIDE_CORRECTIONS & set(item):
            raise InvalidPlanTargets(
                f"{where} has no correction field; at least one of "
                f"{sorted(_TARGET_OVERRIDE_CORRECTIONS)} is required")
        doc = _validate_doc(item["doc"], where, document_slugs, InvalidPlanTargets)
        for key in ("source_table", "source_cell", "evidence"):
            if not _non_empty_str(item[key]):
                raise InvalidPlanTargets(f"{where} has {key} {item[key]!r}; must be non-empty")
        if not _is_positive_int(item["source_page"]):
            raise InvalidPlanTargets(
                f"{where} has source_page {item['source_page']!r}; must be a positive integer")
        reviewed_on_override = _iso_date(item["reviewed_on"], where, InvalidPlanTargets)
        out = {
            "doc": doc, "source_table": item["source_table"].strip(),
            "source_cell": item["source_cell"].strip(),
            "source_page": item["source_page"], "evidence": item["evidence"].strip(),
            "reviewed_on": reviewed_on_override,
        }
        for key in ("value", "unit", "metric", "year", "baseline_year", "baseline_value"):
            if key not in item:
                continue
            value = item[key]
            if key == "value" or key == "baseline_value":
                if value is not None and not _is_number(value):
                    raise InvalidPlanTargets(f"{where} has {key} {value!r}; must be a number or null")
            elif key in ("year", "baseline_year"):
                if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
                    raise InvalidPlanTargets(f"{where} has {key} {value!r}; must be an integer or null")
            elif value is not None and not isinstance(value, str):
                raise InvalidPlanTargets(f"{where} has {key} {value!r}; must be a string or null")
            out[key] = value
        target_overrides.append(out)

    glossary_overrides = []
    for index, item in enumerate(_list_field(raw, "glossary_overrides", path, InvalidPlanTargets)):
        where = f"{path}: glossary_overrides[{index}]"
        if not isinstance(item, dict):
            raise InvalidPlanTargets(f"{where} must be a mapping")
        unknown = sorted(set(item) - _GLOSSARY_OVERRIDE_ALLOWED)
        missing = sorted(_GLOSSARY_OVERRIDE_REQUIRED - set(item))
        if unknown or missing:
            raise InvalidPlanTargets(
                f"{where} has unknown key(s) {unknown} and missing key(s) {missing}; "
                f"allowed: {sorted(_GLOSSARY_OVERRIDE_ALLOWED)}")
        doc = _validate_doc(item["doc"], where, document_slugs, InvalidPlanTargets)
        for key in ("term", "definition", "evidence"):
            if not _non_empty_str(item[key]):
                raise InvalidPlanTargets(f"{where} has {key} {item[key]!r}; must be non-empty")
        if not _is_positive_int(item["source_page"]):
            raise InvalidPlanTargets(
                f"{where} has source_page {item['source_page']!r}; must be a positive integer")
        out = {
            "doc": doc, "term": item["term"].strip(),
            "definition": item["definition"].strip(),
            "source_page": item["source_page"], "evidence": item["evidence"].strip(),
        }
        if "reviewed_on" in item and item["reviewed_on"] is not None:
            out["reviewed_on"] = _iso_date(item["reviewed_on"], where, InvalidPlanTargets)
        glossary_overrides.append(out)

    return {
        "reviewed_on": reviewed_on,
        "metric_aliases": metric_aliases,
        "target_tables": target_tables,
        "target_overrides": target_overrides,
        "glossary_overrides": glossary_overrides,
    }


def load_term_aliases(path=TERM_ALIASES_PATH, *, edition_slugs=None,
                      known_metric_keys=None) -> dict:
    """Parse and validate `term_aliases.yml`. Raises InvalidTermAliases."""
    path = Path(path)
    if edition_slugs is None:
        edition_slugs = default_plan_edition_slugs()
    edition_slugs = set(edition_slugs)
    raw = _load_yaml_mapping(path, InvalidTermAliases)
    unknown = sorted(set(raw) - _TERM_ALIASES_KEYS)
    if unknown:
        raise InvalidTermAliases(
            f"{path}: unknown top-level key(s) {unknown}; allowed: {sorted(_TERM_ALIASES_KEYS)}")
    if "reviewed_on" not in raw:
        raise InvalidTermAliases(f"{path}: missing reviewed_on")
    reviewed_on = _iso_date(raw["reviewed_on"], f"{path}", InvalidTermAliases)
    aliases = []
    seen = set()
    for index, item in enumerate(_list_field(raw, "aliases", path, InvalidTermAliases)):
        where = f"{path}: aliases[{index}]"
        if not isinstance(item, dict):
            raise InvalidTermAliases(f"{where} must be a mapping")
        unknown = sorted(set(item) - _ALIAS_ALLOWED)
        missing = sorted(_ALIAS_REQUIRED - set(item))
        if unknown or missing:
            raise InvalidTermAliases(
                f"{where} has unknown key(s) {unknown} and missing key(s) {missing}; "
                f"allowed: {sorted(_ALIAS_ALLOWED)}")
        key = item["key"]
        if not _non_empty_str(key) or not KEY_RE.match(key.strip()):
            raise InvalidTermAliases(f"{where} has key {key!r}; must be a non-empty lowercase kebab identifier")
        key = key.strip()
        if key in seen:
            raise InvalidTermAliases(f"{where} repeats alias key {key!r}")
        seen.add(key)
        kind = item["kind"]
        if kind not in VALID_ALIAS_KINDS:
            raise InvalidTermAliases(
                f"{where} ({key}) has kind {kind!r}; must be one of {VALID_ALIAS_KINDS}")
        metric_key = item.get("metric_key")
        if kind == "metric":
            if (not _non_empty_str(metric_key)
                    or not KEY_RE.match(str(metric_key).strip())):
                raise InvalidTermAliases(
                    f"{where} ({key}) is a metric alias and needs a non-empty kebab metric_key")
            metric_key = str(metric_key).strip()
            if known_metric_keys is not None and metric_key not in set(known_metric_keys):
                raise InvalidTermAliases(
                    f"{where} ({key}) has metric_key {metric_key!r}, which is not in any "
                    "edition's targets.json or the metric_aliases keys")
        else:
            if metric_key is not None:
                raise InvalidTermAliases(
                    f"{where} ({key}) is a term alias; metric_key must be null")
            metric_key = None
        terms = item["terms"]
        if not isinstance(terms, list) or not terms:
            raise InvalidTermAliases(f"{where} ({key}) has terms {terms!r}; must be a non-empty list")
        normalised_terms = []
        for term_index, term in enumerate(terms):
            term_where = f"{where} ({key}) terms[{term_index}]"
            if not isinstance(term, dict):
                raise InvalidTermAliases(f"{term_where} must be a mapping")
            unknown = sorted(set(term) - _TERM_ALLOWED)
            missing = sorted(_TERM_REQUIRED - set(term))
            if unknown or missing:
                raise InvalidTermAliases(
                    f"{term_where} has unknown key(s) {unknown} and missing key(s) {missing}; "
                    f"allowed: {sorted(_TERM_ALLOWED)}")
            doc_slug = term["doc_slug"]
            if not _non_empty_str(doc_slug):
                raise InvalidTermAliases(f"{term_where} has doc_slug {doc_slug!r}; must be non-empty")
            doc_slug = doc_slug.strip()
            if doc_slug not in edition_slugs:
                raise InvalidTermAliases(
                    f"{term_where} ({key}) names doc_slug {doc_slug!r}, which is not a "
                    "mapped Plan edition of the series")
            if not _non_empty_str(term["term"]):
                raise InvalidTermAliases(f"{term_where} ({key}) has empty term")
            note = term.get("note", "")
            if note is None:
                note = ""
            if not isinstance(note, str):
                raise InvalidTermAliases(f"{term_where} ({key}) has note {note!r}; must be a string")
            normalised_terms.append({
                "doc_slug": doc_slug, "term": term["term"].strip(), "note": note.strip(),
            })
        aliases.append({
            "key": key, "kind": kind, "metric_key": metric_key,
            "terms": normalised_terms,
        })
    return {"reviewed_on": reviewed_on, "aliases": aliases}
