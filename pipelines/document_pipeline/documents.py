"""Loader for documents.yml — the curated list of source PDFs.

This is the pipeline's only hand-authored input. It is validated strictly and
loudly: a malformed entry here is the one condition in this pipeline that is
process-fatal, because every downstream step is keyed on doc_slug and a bad
slug would corrupt published URLs.
"""
import datetime
import json
import re
from pathlib import Path

import yaml

from policies import load_policies
from policy_areas import load_policy_areas

DOCUMENTS_PATH = Path(__file__).parent / "documents.yml"
CONVERTERS_PATH = Path(__file__).parent / "converters"

SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_REQUIRED = ("doc_slug", "title", "url", "policy_id", "policy_role", "doc_type")
_OPTIONAL = ("publisher", "public_body_id", "published_date", "role",
             "reports_on", "expected_action_count", "expected_status_counts",
             "status_source", "hold", "ocr_pages", "action_table_layout",
             "reference_corrections", "status_annex", "graphic_pages",
             "converter_options", "table_format", "companions", "section_titles",
             "text_alternatives", "status_glyphs", "infographic_subset",
             "action_anchor", "annex_marker_font", "expected_parts",
             "period", "reported_parts",
             "supplied_file")
_ENTRY_KEYS = set(_REQUIRED) | set(_OPTIONAL) | {"converter"}
_FILE_KEYS = {"converter_default", "documents"}

VALID_ROLES = ("plan", "report")
# Where a report's machine-readable status detail lives, when not in its PDF.
# "annex": a companion spreadsheet; extract_action_status skips the report.
VALID_STATUS_SOURCES = ("annex",)
# Formats a report's companion status workbook may be declared in.
VALID_STATUS_ANNEX_FORMATS = ("xlsx",)
# Opt-in table-reading behaviours for annexes whose layout differs from the
# default (see extract_actions). Never auto-detected: undeclared documents are
# read exactly as before.
VALID_ACTION_TABLE_LAYOUTS = ("action_number_header", "carry_header")
# Opt-in document-specific action parsers that replace extract_actions' generic
# table reading for that document (see steps/extract_actions). Never
# auto-detected.
VALID_TABLE_FORMATS = ("rss-primary-actions", "cap-further-actions")
# PDF-to-HTML converters. Chosen explicitly: `converter_default` (top level,
# required) and an optional per-document `converter` override. There is no
# automatic failover between them.
VALID_CONVERTERS = ("marker", "docling")
# Converter options the pipeline sets itself; a document may not override them.
MANAGED_CONVERTER_OPTIONS = ("output_format", "page_range")
# Options one document may set that are deliberately absent from config.json:
# adding them there would change every other document's cache key.
DOCUMENT_ONLY_CONVERTER_OPTIONS = {"marker": ("disable_ocr",)}
VALID_POLICY_ROLES = ("primary", "action-plan", "progress-report")
# What the document is, for readers. A closed list: adding a type is a minor
# bundle contract version.
VALID_DOC_TYPES = ("strategy", "plan", "progress-report", "guide")
VALID_REPORTED_UNITS = ("quarter", "year")
# Companion documents: documents a source document refers to, which the
# publisher may not have released yet (see README "companions").
VALID_COMPANION_KINDS = ("annex-of-actions", "appendix", "other")
VALID_COMPANION_STATUSES = ("pending", "published")
# Action details a companion is expected to supply. The web turns these codes
# into words; never add free text here.
VALID_COMPANION_FIELDS = ("lead", "deadline", "output", "kpi", "steps", "stakeholders")
_COMPANION_REQUIRED = ("kind", "title", "landing_url", "status", "evidence", "checked_on")
_COMPANION_OPTIONAL = ("doc_slug", "expected_fields")


class InvalidDocumentRole(ValueError):
    """A `role`/`reports_on` combination that cannot be resolved.

    Process-fatal, like every other documents.yml violation: `reports_on` is
    what joins a progress report's observations to the plan that declares the
    actions, so a bad link would silently mis-attribute every observation in
    the document rather than losing one field.
    """


def is_action_source(entry) -> bool:
    """True when the document may be an action source (extract_actions).

    A curated `action-plan` always is. A `primary` Plan is one only when it
    declares a `table_format` (an explicit opt-in, never auto-detected):
    `policy_role` keeps its meaning as the document's place in the policy."""
    role = entry.get("policy_role")
    return role == "action-plan" or (role == "primary" and bool(entry.get("table_format")))


_EDITION_YEAR_RE = re.compile(r"(?:^|-)(20\d{2})(?:-|$)")


def slug_edition_year(doc_slug: str) -> int | None:
    """The first four-digit year in a slug (`climate-action-plan-2025-annex-of-actions`
    is 2025, `climate-action-plan-2026-2027` is 2026), else None."""
    match = _EDITION_YEAR_RE.search(doc_slug or "")
    return int(match.group(1)) if match else None


def reports_on_slugs(reports_on) -> list:
    """The plan slugs a report observes, as a list.

    `reports_on` is a single slug (the historical form, kept meaning exactly
    what it did) or a non-empty list of slugs. Absent -> [].
    """
    if reports_on is None:
        return []
    if isinstance(reports_on, str):
        return [reports_on]
    return list(reports_on)


def _is_year(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 1900 <= value <= 2100


def _validate_period(value, name: str) -> dict:
    """{start_year, end_year}; start_year is null when only an end is stated."""
    if (not isinstance(value, dict) or "end_year" not in value
            or set(value) - {"start_year", "end_year"}):
        raise ValueError(f"{name} has period {value!r}; must be a mapping with end_year "
                         f"and optionally start_year")
    start, end = value.get("start_year"), value["end_year"]
    if not _is_year(end) or not (start is None or _is_year(start)):
        raise ValueError(f"{name} has period {value!r}; years must be four-digit integers")
    if start is not None and end < start:
        raise ValueError(f"{name} has a period that ends before it starts: {value!r}")
    return {"start_year": start, "end_year": end}


def _validate_reported_parts(value, name: str) -> dict:
    """{unit, covered, total}: which quarters or years of a plan a report covers."""
    if not isinstance(value, dict) or set(value) != {"unit", "covered", "total"}:
        raise ValueError(f"{name} has reported_parts {value!r}; must have exactly "
                         f"unit, covered and total")
    unit, covered, total = value["unit"], value["covered"], value["total"]
    if unit not in VALID_REPORTED_UNITS:
        raise ValueError(f"{name} has reported_parts unit {unit!r}; must be one of "
                         f"{', '.join(VALID_REPORTED_UNITS)}")
    if (not _is_page(total) or not isinstance(covered, list) or not covered
            or any(not _is_page(part) or part > total for part in covered)
            or covered != sorted(set(covered))):
        raise ValueError(f"{name} has reported_parts {value!r}; covered must be a non-empty "
                         f"ascending list of unique part numbers from 1 to total")
    return {"unit": unit, "covered": list(covered), "total": total}


def load_curated_roles(path=DOCUMENTS_PATH) -> dict:
    """doc_slug -> the `role` explicitly curated in documents.yml, or None.

    `load_documents()` uses `plan` for an omitted role (the default for a Plan
    document). Publishing `role` wants the curated value itself, so a document
    outside a series publishes null rather than an inferred default.
    """
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    entries = raw.get("documents") if isinstance(raw, dict) else None
    if not isinstance(entries, list):
        return {}
    return {entry.get("doc_slug"): entry.get("role")
            for entry in entries
            if isinstance(entry, dict) and entry.get("doc_slug")}


def converter_option_keys(converter: str) -> set:
    """The option names in `converters/<converter>/config.json`.

    Read at load time so an unknown per-document option is process-fatal here
    rather than a worker failure in the middle of a conversion run.
    """
    path = CONVERTERS_PATH / converter / "config.json"
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path} is unreadable: {exc}") from exc
    return set(config)


def _iso_date(value) -> str | None:
    """`value` as a YYYY-MM-DD string if it is a real calendar date, else None.

    YAML reads an unquoted 2026-12-17 as a date object and a quoted one as a
    string; both are accepted.
    """
    if isinstance(value, datetime.datetime):
        return None
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, str) and DATE_RE.match(value):
        try:
            return datetime.date.fromisoformat(value).isoformat()
        except ValueError:
            return None
    return None


def _is_page(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _validate_text_alternatives(items, where: str) -> list:
    """Validate one entry's `text_alternatives` and return it normalised.

    Each item is {page, caption, columns, rows, source_pages}: a curated table
    that stands in for a figure on `page`. Rows must be as long as `columns`.
    `source_pages` lists the pages the cells were read from. A page may carry
    one alternative. Whether `page` exists in the PDF is checked by
    assemble_html, which knows the page count.
    """
    name = f"{where} has text_alternatives"
    if not isinstance(items, list) or not items:
        raise ValueError(f"{name} {items!r}; must be a non-empty list")
    allowed = {"page", "caption", "columns", "rows", "source_pages"}
    required = {"page", "caption", "columns", "rows"}
    out, seen = [], set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError(f"{name} item {item!r}; must be a mapping")
        unknown = set(item) - allowed
        missing = required - set(item)
        if unknown or missing:
            raise ValueError(
                f"{name} item has unknown key(s) {sorted(unknown)} and missing key(s) "
                f"{sorted(missing)}; allowed: {sorted(allowed)}")
        page = item["page"]
        if not _is_page(page):
            raise ValueError(f"{name} page {page!r}; must be a positive integer")
        if page in seen:
            raise ValueError(f"{name} has two items for page {page}")
        seen.add(page)
        caption = item["caption"]
        if not isinstance(caption, str) or not caption.strip():
            raise ValueError(f"{name} page {page} caption {caption!r}; must be a non-empty string")
        columns = item["columns"]
        if (not isinstance(columns, list) or not columns
                or any(not isinstance(c, str) or not c.strip() for c in columns)):
            raise ValueError(
                f"{name} page {page} columns {columns!r}; must be a non-empty list of "
                f"non-empty strings")
        rows = item["rows"]
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"{name} page {page} rows {rows!r}; must be a non-empty list")
        for row in rows:
            if (not isinstance(row, list) or len(row) != len(columns)
                    or any(not isinstance(c, str) for c in row)):
                raise ValueError(
                    f"{name} page {page} row {row!r}; must be a list of {len(columns)} "
                    f"strings, one per column")
        source = item.get("source_pages", [page])
        if (not isinstance(source, list) or not source
                or any(not _is_page(p) for p in source)
                or len(set(source)) != len(source)):
            raise ValueError(
                f"{name} page {page} source_pages {source!r}; must be a non-empty list of "
                f"unique positive integers")
        out.append({"page": page, "caption": caption.strip(), "columns": list(columns),
                    "rows": [list(r) for r in rows], "source_pages": sorted(source)})
    return sorted(out, key=lambda i: i["page"])


def _validate_expected_parts(items, name: str) -> list:
    """Validate one entry's `expected_parts` and return it normalised.

    Each part is an in-document part the source says it has:
    {label, evidence, absent_from_pdf}. `absent_from_pdf` defaults false;
    true records a curator-confirmed absence from the source PDF.
    """
    if not isinstance(items, list) or not items:
        raise ValueError(f"{name} {items!r}; must be a non-empty list")
    allowed = {"label", "evidence", "absent_from_pdf"}
    required = {"label", "evidence"}
    out = []
    seen = set()
    for index, item in enumerate(items, 1):
        part = f"{name} part {index}"
        if not isinstance(item, dict):
            raise ValueError(f"{part} {item!r}; must be a mapping")
        unknown = sorted(set(item) - allowed)
        missing = sorted(required - set(item))
        if unknown or missing:
            raise ValueError(
                f"{part} has unknown key(s) {unknown} and missing key(s) {missing}; "
                f"allowed: {sorted(allowed)}")
        label = item["label"]
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"{part} label {label!r}; must be a non-empty string")
        evidence = item["evidence"]
        if not isinstance(evidence, str) or not evidence.strip():
            raise ValueError(
                f"{part} evidence {evidence!r}; must be a non-empty quote or reference")
        absent = item.get("absent_from_pdf", False)
        if not isinstance(absent, bool):
            raise ValueError(
                f"{part} absent_from_pdf {absent!r}; must be a boolean")
        label = label.strip()
        if label in seen:
            raise ValueError(f"{name} has duplicate expected part {label!r}")
        seen.add(label)
        out.append({"label": label, "evidence": evidence.strip(),
                    "absent_from_pdf": absent})
    return out


def _validate_supplied_file(value, name: str) -> dict:
    """{filename, sha256, retrieved_on}: a PDF a curator downloaded by hand.

    `filename` is a bare name in supplied_pdfs/, so a document can never point
    the pipeline at another part of the disk.
    """
    if not isinstance(value, dict) or set(value) != {"filename", "sha256", "retrieved_on"}:
        raise ValueError(f"{name} has supplied_file {value!r}; must have exactly "
                         f"filename, sha256 and retrieved_on")
    filename, sha256 = value["filename"], value["sha256"]
    retrieved_on = _iso_date(value["retrieved_on"])
    if (not isinstance(filename, str) or Path(filename).name != filename
            or not filename.lower().endswith(".pdf")):
        raise ValueError(f"{name} has supplied_file filename {filename!r}; must be a "
                         f"bare .pdf file name")
    if not isinstance(sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise ValueError(f"{name} has supplied_file sha256 {sha256!r}; must be 64 "
                         f"lower-case hex digits")
    if retrieved_on is None:
        raise ValueError(f"{name} has supplied_file retrieved_on "
                         f"{value['retrieved_on']!r}; must be an ISO date YYYY-MM-DD")
    return {"filename": filename, "sha256": sha256, "retrieved_on": retrieved_on}


def _validate_companions(companions, name: str) -> list:
    """Validate one entry's `companions` list and return it normalised.

    Each companion becomes {kind, title, landing_url, status, doc_slug,
    evidence, checked_on, expected_fields}: doc_slug None when absent,
    checked_on a YYYY-MM-DD string, expected_fields [] when absent.
    Cross-entry rules (a published companion's doc_slug exists) are checked
    by the caller once every slug is known.
    """
    if not isinstance(companions, list) or not companions:
        raise ValueError(f"{name} has companions {companions!r}; must be a non-empty list")
    normalised = []
    seen = set()
    for item in companions:
        if not isinstance(item, dict):
            raise ValueError(f"{name} has companion {item!r}; must be a mapping")
        unknown = set(item) - set(_COMPANION_REQUIRED) - set(_COMPANION_OPTIONAL)
        if unknown:
            raise ValueError(
                f"{name} has companion with unknown key(s) {sorted(unknown)}; allowed: "
                f"{list(_COMPANION_REQUIRED + _COMPANION_OPTIONAL)}")
        if item.get("kind") not in VALID_COMPANION_KINDS:
            raise ValueError(
                f"{name} has companion kind {item.get('kind')!r}; must be one of "
                f"{VALID_COMPANION_KINDS}")
        status = item.get("status")
        if status not in VALID_COMPANION_STATUSES:
            raise ValueError(
                f"{name} has companion status {status!r}; must be one of "
                f"{VALID_COMPANION_STATUSES}")
        for key in ("title", "evidence"):
            value = item.get(key)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"{name} has companion {key} {value!r}; must be a non-empty string"
                    + (" quoting the source" if key == "evidence" else ""))
        landing_url = item.get("landing_url")
        if (not isinstance(landing_url, str)
                or not landing_url.startswith(("http://", "https://"))):
            raise ValueError(
                f"{name} has companion landing_url {landing_url!r}; must be http(s)")
        checked_on = _iso_date(item.get("checked_on"))
        if checked_on is None:
            raise ValueError(
                f"{name} has companion checked_on {item.get('checked_on')!r}; must be "
                f"an ISO date YYYY-MM-DD")
        doc_slug = item.get("doc_slug")
        if status == "pending" and doc_slug is not None:
            raise ValueError(
                f"{name} has companion doc_slug {doc_slug!r} with status pending; a "
                f"pending companion has no document yet")
        if status == "published" and (not isinstance(doc_slug, str) or not doc_slug):
            raise ValueError(
                f"{name} has a published companion with no doc_slug; a published "
                f"companion must name its documents.yml entry")
        expected = item.get("expected_fields", [])
        if "expected_fields" in item and (
                not isinstance(expected, list) or not expected
                or any(f not in VALID_COMPANION_FIELDS for f in expected)
                or len(set(expected)) != len(expected)):
            raise ValueError(
                f"{name} has companion expected_fields {expected!r}; must be a non-empty "
                f"list of unique values from {VALID_COMPANION_FIELDS}")
        key = (item["kind"], landing_url)
        if key in seen:
            raise ValueError(
                f"{name} has duplicate companion {item['kind']} at {landing_url}")
        seen.add(key)
        normalised.append({
            "kind": item["kind"],
            "title": item["title"],
            "landing_url": landing_url,
            "status": status,
            "doc_slug": doc_slug,
            "evidence": item["evidence"],
            "checked_on": checked_on,
            "expected_fields": list(expected),
        })
    return normalised


def _validate_section_titles(section_titles, name: str) -> dict:
    """Validate a document's curated `section_titles`: slug -> title.

    Slugs cannot be checked against the tree here (detection has not run yet),
    so publish_bundles logs an unknown slug instead. Titles must not be
    authoring-tool artefacts (design D6); a curator uses this map to replace a
    bad derived or source title.
    """
    if not isinstance(section_titles, dict):
        raise ValueError(
            f"{name} has section_titles {section_titles!r}; must be a mapping of node slug to title")
    from steps.detect_structure.process import is_artefact_title

    for slug, title in section_titles.items():
        if not isinstance(slug, str) or not SLUG_RE.match(slug):
            raise ValueError(
                f"{name} section_titles key {slug!r} must match {SLUG_RE.pattern}")
        if not isinstance(title, str) or not title.strip():
            raise ValueError(
                f"{name} section_titles[{slug!r}] is {title!r}; must be a non-empty string")
        if is_artefact_title(title):
            raise ValueError(
                f"{name} section_titles[{slug!r}] is {title!r}, an authoring-tool artefact title")
    return dict(section_titles)


def load_documents(path=DOCUMENTS_PATH, policy_ids=None, policy_areas=None) -> list:
    """Parse and validate documents.yml. Raises ValueError on any violation.

    Each record also carries `policy_area`, taken from policy_areas.yml."""
    path = Path(path)
    if policy_ids is None:
        policy_ids = {p["policy_id"] for p in load_policies()}
    if policy_areas is None:
        policy_areas = load_policy_areas()
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise ValueError(f"{path} is not valid YAML: {e}") from e

    if not isinstance(raw, dict):
        raise ValueError(f"{path} must be a mapping with a 'documents' list")
    unknown_file_keys = sorted(set(raw) - _FILE_KEYS)
    if unknown_file_keys:
        raise ValueError(
            f"{path} has unknown top-level key(s) {unknown_file_keys}; allowed: {sorted(_FILE_KEYS)}")
    converter_default = raw.get("converter_default")
    if converter_default not in VALID_CONVERTERS:
        raise ValueError(
            f"{path} has converter_default {converter_default!r}; a top-level "
            f"converter_default is required and must be one of {VALID_CONVERTERS}")

    entries = raw.get("documents")
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"{path} must contain a non-empty 'documents' list")

    records = []
    seen = set()
    for index, entry in enumerate(entries):
        where = f"{path} entry {index}"
        if not isinstance(entry, dict):
            raise ValueError(f"{where} is not a mapping")
        unknown_entry_keys = sorted(set(entry) - _ENTRY_KEYS)
        if unknown_entry_keys:
            raise ValueError(
                f"{where} has unknown key(s) {unknown_entry_keys}; allowed: {sorted(_ENTRY_KEYS)}")

        for field in _REQUIRED:
            if not entry.get(field):
                raise ValueError(f"{where} ({entry.get('doc_slug')}) is missing "
                                 f"required field '{field}'")

        slug = entry["doc_slug"]
        if not isinstance(slug, str) or not SLUG_RE.match(slug):
            raise ValueError(
                f"{where} has doc_slug {slug!r}; must match {SLUG_RE.pattern}")
        if slug in seen:
            raise ValueError(f"{where} has duplicate doc_slug {slug!r}")
        seen.add(slug)

        url = entry["url"]
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            raise ValueError(f"{where} has url {url!r}; must be http(s)")

        supplied = None
        if "supplied_file" in entry:
            supplied = _validate_supplied_file(
                entry["supplied_file"], f"{where} ({entry.get('doc_slug')})")

        published = entry.get("published_date")
        if published is not None and not DATE_RE.match(str(published)):
            raise ValueError(
                f"{where} has published_date {published!r}; must be YYYY-MM-DD")

        body_id = entry.get("public_body_id")
        if body_id is not None and not isinstance(body_id, int):
            raise ValueError(f"{where} has non-integer public_body_id {body_id!r}")

        role = entry.get("role") or "plan"
        if role not in VALID_ROLES:
            raise InvalidDocumentRole(
                f"{where} has role {role!r}; must be one of {VALID_ROLES}")

        policy_id = entry["policy_id"]
        if policy_id not in policy_ids:
            raise ValueError(
                f"{where} has policy_id {policy_id!r}, which is not in the policy inventory")
        policy_role = entry["policy_role"]
        if policy_role not in VALID_POLICY_ROLES:
            raise ValueError(
                f"{where} has policy_role {policy_role!r}; must be one of {VALID_POLICY_ROLES}")
        named = f"{where} ({slug})"
        if policy_id not in policy_areas:
            raise ValueError(
                f"{named}: policy {policy_id!r} has no policy area; add it to policy_areas.yml")
        doc_type = entry["doc_type"]
        if doc_type not in VALID_DOC_TYPES:
            raise ValueError(
                f"{named} has doc_type {doc_type!r}; must be one of {VALID_DOC_TYPES}")
        if (doc_type == "progress-report") != (policy_role == "progress-report"):
            raise ValueError(
                f"{named} has doc_type {doc_type!r} and policy_role {policy_role!r}; a "
                f"progress report is exactly a progress-report in both")
        period = entry.get("period")
        if period is not None:
            period = _validate_period(period, named)
        parts = entry.get("reported_parts")
        if parts is not None:
            if doc_type != "progress-report":
                raise ValueError(f"{named} has reported_parts but is not a progress report")
            parts = _validate_reported_parts(parts, named)
        if (role == "report") != (policy_role == "progress-report"):
            raise InvalidDocumentRole(
                f"{where} has role {role!r} but policy_role {policy_role!r}; "
                f"a report must be a progress-report and vice versa")

        reports_on = entry.get("reports_on")
        if isinstance(reports_on, list):
            if (not reports_on
                    or any(not isinstance(s, str) or not s for s in reports_on)
                    or len(set(reports_on)) != len(reports_on)):
                raise InvalidDocumentRole(
                    f"{where} has reports_on {reports_on!r}; a list must be "
                    f"non-empty with unique plan slugs")
        elif reports_on is not None and not isinstance(reports_on, str):
            raise InvalidDocumentRole(
                f"{where} has reports_on {reports_on!r}; must be a plan slug "
                f"or a list of plan slugs")
        if role == "report" and not reports_on:
            raise InvalidDocumentRole(
                f"{where} has role 'report' but no 'reports_on'; a report must "
                f"name the plan whose actions it reports on")
        if role != "report" and reports_on:
            raise InvalidDocumentRole(
                f"{where} sets 'reports_on' but its role is {role!r}; "
                f"reports_on is only meaningful on a report")

        status_source = entry.get("status_source")
        if status_source is not None:
            if role != "report":
                raise InvalidDocumentRole(
                    f"{where} sets 'status_source' but its role is {role!r}; "
                    f"status_source is only meaningful on a report")
            if status_source not in VALID_STATUS_SOURCES:
                raise ValueError(
                    f"{where} has status_source {status_source!r}; "
                    f"must be one of {VALID_STATUS_SOURCES}")

        if "status_annex" in entry:
            annex = entry["status_annex"]
            name = f"{where} ({entry.get('doc_slug')}) has status_annex"
            if status_source != "annex":
                raise ValueError(
                    f"{name} but no status_source: annex; a status_annex is "
                    f"only permitted on a report that declares status_source: annex")
            if (not isinstance(annex, dict) or set(annex) != {"url", "format", "sha256"}
                    or not isinstance(annex["url"], str)
                    or not annex["url"].startswith(("http://", "https://"))):
                raise ValueError(
                    f"{name} {annex!r}; must be {{url (http/https), format, sha256}}")
            if (not isinstance(annex["sha256"], str)
                    or not re.fullmatch(r"[0-9a-f]{64}", annex["sha256"])):
                raise ValueError(
                    f"{name} sha256 {annex['sha256']!r}; must be 64 lowercase hex "
                    f"characters (the checksum of the annex file as published)")
            if annex["format"] not in VALID_STATUS_ANNEX_FORMATS:
                raise ValueError(
                    f"{name} format {annex['format']!r}; must be one of "
                    f"{VALID_STATUS_ANNEX_FORMATS}")

        if "hold" in entry:
            hold = entry["hold"]
            if not isinstance(hold, str) or not hold.strip():
                raise ValueError(
                    f"{where} has hold {hold!r}; must be a non-empty string "
                    f"giving the reason the document is withheld")

        if "ocr_pages" in entry:
            pages = entry["ocr_pages"]
            if (not isinstance(pages, list) or not pages
                    or any(isinstance(p, bool) or not isinstance(p, int) or p < 1
                           for p in pages)
                    or len(set(pages)) != len(pages)):
                raise ValueError(
                    f"{where} has ocr_pages {pages!r}; must be a non-empty list of "
                    f"unique 1-based page numbers (positive integers)")
            entry["ocr_pages"] = sorted(pages)

        if "converter" in entry and entry["converter"] not in VALID_CONVERTERS:
            raise ValueError(
                f"{where} has converter {entry['converter']!r}; must be one of "
                f"{VALID_CONVERTERS}")

        effective_converter = entry.get("converter") or converter_default
        if "converter_options" in entry:
            options = entry["converter_options"]
            name = f"{where} ({entry.get('doc_slug')}) has converter_options"
            if not isinstance(options, dict) or not options:
                raise ValueError(f"{name} {options!r}; must be a non-empty mapping")
            valid = (converter_option_keys(effective_converter)
                     | set(DOCUMENT_ONLY_CONVERTER_OPTIONS.get(effective_converter, ()))) \
                - set(MANAGED_CONVERTER_OPTIONS)
            for key, value in options.items():
                if not isinstance(key, str) or key not in valid:
                    raise ValueError(
                        f"{name} key {key!r}; {effective_converter} has no such "
                        f"option. Valid: {sorted(valid)}")
                if not (value is None or isinstance(value, (bool, int, float, str))):
                    raise ValueError(
                        f"{name} {key}={value!r}; must be null, a boolean, a number "
                        f"or a string")
            entry["converter_options"] = dict(sorted(options.items()))

        if "graphic_pages" in entry:
            gpages = entry["graphic_pages"]
            if (not isinstance(gpages, list) or not gpages
                    or any(isinstance(p, bool) or not isinstance(p, int) or p < 1
                           for p in gpages)
                    or len(set(gpages)) != len(gpages)):
                raise ValueError(
                    f"{where} has graphic_pages {gpages!r}; must be a non-empty list of "
                    f"unique 1-based page numbers (positive integers)")
            entry["graphic_pages"] = sorted(gpages)

        if "status_glyphs" in entry:
            glyphs = entry["status_glyphs"]
            if (not isinstance(glyphs, dict) or not glyphs
                    or any(not isinstance(k, str) or not k.strip() or not isinstance(v, str)
                           or not v.strip() or v != v.strip() or "[" in v or "]" in v
                           for k, v in glyphs.items())):
                raise ValueError(
                    f"{where} has status_glyphs {glyphs!r}; must be a non-empty mapping from "
                    f"a glyph name to a status word (no brackets, no surrounding spaces)")
            entry["status_glyphs"] = dict(sorted(glyphs.items()))

        if "infographic_subset" in entry:
            sub = entry["infographic_subset"]
            if (not isinstance(sub, dict) or set(sub) != {"page", "statement", "count"}
                    or not _is_page(sub["page"]) or not _is_page(sub["count"] or 0)
                    or not isinstance(sub["statement"], str) or not sub["statement"].strip()):
                raise ValueError(
                    f"{where} has infographic_subset {sub!r}; must be "
                    f"{{page: N, statement: <text from the document>, count: M}} with "
                    f"positive integers and a non-empty statement")
            entry["infographic_subset"] = {"page": sub["page"],
                                           "statement": sub["statement"].strip(),
                                           "count": sub["count"]}

        if "text_alternatives" in entry:
            entry["text_alternatives"] = _validate_text_alternatives(
                entry["text_alternatives"], where)

        if "expected_parts" in entry:
            entry["expected_parts"] = _validate_expected_parts(
                entry["expected_parts"], f"{where} ({entry.get('doc_slug')}) has expected_parts")

        # An action source: an action-plan, or a primary Plan that opts in with
        # an explicit table_format. The keys below belong to action sources only.
        source_ok = is_action_source({"policy_role": policy_role,
                                      "table_format": entry.get("table_format")})

        if "action_table_layout" in entry:
            layout = entry["action_table_layout"]
            if (not isinstance(layout, list) or not layout
                    or any(flag not in VALID_ACTION_TABLE_LAYOUTS for flag in layout)
                    or len(set(layout)) != len(layout)):
                raise ValueError(
                    f"{where} ({entry.get('doc_slug')}) has action_table_layout {layout!r}; must be a "
                    f"non-empty list of unique values from "
                    f"{VALID_ACTION_TABLE_LAYOUTS}")
            if not source_ok:
                raise ValueError(
                    f"{where} ({entry.get('doc_slug')}) sets action_table_layout but its policy_role is "
                    f"{policy_role!r} without a table_format; it is only permitted on an "
                    f"action-plan entry, or a primary entry that declares table_format")

        if "table_format" in entry:
            table_format = entry["table_format"]
            if table_format not in VALID_TABLE_FORMATS:
                raise ValueError(
                    f"{where} ({entry.get('doc_slug')}) has table_format {table_format!r}; "
                    f"must be one of {VALID_TABLE_FORMATS}")
            if policy_role not in ("action-plan", "primary"):
                raise ValueError(
                    f"{where} ({entry.get('doc_slug')}) sets table_format but its policy_role is "
                    f"{policy_role!r}; it is only permitted on an action-plan "
                    f"or primary entry")

        if "annex_marker_font" in entry:
            font = entry["annex_marker_font"]
            if not isinstance(font, str) or not font.strip():
                raise ValueError(
                    f"{where} ({entry.get('doc_slug')}) has annex_marker_font {font!r}; "
                    f"must be the exact font name of a marked reference cell")
            if not source_ok:
                raise ValueError(
                    f"{where} ({entry.get('doc_slug')}) sets annex_marker_font but is not "
                    f"an action source (an action-plan, or a primary entry that "
                    f"declares table_format)")
            entry["annex_marker_font"] = font.strip()

        if "action_anchor" in entry:
            anchor = entry["action_anchor"]
            if not isinstance(anchor, str) or not SLUG_RE.match(anchor):
                raise ValueError(
                    f"{where} ({entry.get('doc_slug')}) has action_anchor {anchor!r}; "
                    f"must be the doc_slug of another curated document")
            if not source_ok:
                raise ValueError(
                    f"{where} ({entry.get('doc_slug')}) sets action_anchor but is not "
                    f"an action source (an action-plan, or a primary entry that "
                    f"declares table_format)")

        if "reference_corrections" in entry:
            corrections = entry["reference_corrections"]
            name = f"{where} ({entry.get('doc_slug')}) has reference_corrections"
            if not isinstance(corrections, list) or not corrections:
                raise ValueError(f"{name} {corrections!r}; must be a non-empty list")
            for item in corrections:
                if (not isinstance(item, dict)
                        or set(item) != {"page", "printed", "corrected", "text_starts", "evidence"}
                        or isinstance(item["page"], bool)
                        or not isinstance(item["page"], int) or item["page"] < 1
                        or any(not isinstance(item[k], str) or not item[k].strip()
                               for k in ("printed", "corrected", "text_starts", "evidence"))
                        or item["printed"] == item["corrected"]):
                    raise ValueError(
                        f"{name} entry {item!r}; each must be "
                        f"{{page (>= 1), printed, corrected, text_starts, evidence}} with "
                        f"printed different from corrected")
            if not source_ok:
                raise ValueError(
                    f"{where} ({entry.get('doc_slug')}) sets reference_corrections but "
                    f"its policy_role is {policy_role!r}; it is only permitted on an "
                    f"action-plan entry, or a primary entry that declares table_format")

        expected_actions = entry.get("expected_action_count")
        if expected_actions is not None and (isinstance(expected_actions, bool)
                                             or not isinstance(expected_actions, int)
                                             or expected_actions < 0):
            raise ValueError(
                f"{where} has expected_action_count {expected_actions!r}; "
                f"must be a non-negative integer")

        expected_statuses = entry.get("expected_status_counts")
        if expected_statuses is not None:
            if not isinstance(expected_statuses, dict) or not expected_statuses:
                raise ValueError(
                    f"{where} has expected_status_counts {expected_statuses!r}; "
                    f"must be a non-empty mapping of status -> count")
            for status, count in expected_statuses.items():
                if (not isinstance(status, str) or isinstance(count, bool)
                        or not isinstance(count, int) or count < 0):
                    raise ValueError(
                        f"{where} has expected_status_counts entry "
                        f"{status!r}: {count!r}; must be str -> non-negative int")

        if "companions" in entry:
            entry["companions"] = _validate_companions(
                entry["companions"], f"{where} ({entry.get('doc_slug')})")

        if "section_titles" in entry:
            entry["section_titles"] = _validate_section_titles(
                entry["section_titles"], f"{where} ({entry.get('doc_slug')})")

        record = {field: entry[field] for field in _REQUIRED}
        record.update({field: entry.get(field) for field in _OPTIONAL})
        record["published_date"] = None if published is None else str(published)
        record["period"] = period
        record["reported_parts"] = parts
        record["supplied_file"] = supplied
        record["policy_area"] = policy_areas[entry["policy_id"]]
        record["role"] = role
        # Effective converter: the document's own, else the file's default.
        record["converter"] = entry.get("converter") or converter_default
        records.append(record)

    by_slug = {record["doc_slug"]: record for record in records}
    slugs = set(by_slug)
    for record in records:
        for target in reports_on_slugs(record["reports_on"]):
            if target not in slugs:
                raise InvalidDocumentRole(
                    f"{path} entry {record['doc_slug']!r} has reports_on {target!r}, "
                    f"which is not a doc_slug in this file")
            if by_slug[target]["policy_id"] != record["policy_id"]:
                raise InvalidDocumentRole(
                    f"{path} entry {record['doc_slug']!r} reports on {target!r}, "
                    f"which belongs to a different policy; a report and its plan must "
                    f"share the same policy_id")
            if by_slug[target]["role"] != "plan":
                raise InvalidDocumentRole(
                    f"{path} entry {record['doc_slug']!r} reports on {target!r}, "
                    f"which is not a role: plan entry")
        anchor = record["action_anchor"]
        if anchor is not None:
            name = f"{path} entry {record['doc_slug']!r} has action_anchor {anchor!r}"
            target = by_slug.get(anchor)
            if target is None:
                raise ValueError(f"{name}, which is not a doc_slug in this file")
            if target["policy_id"] != record["policy_id"]:
                raise ValueError(
                    f"{name}, which belongs to a different policy; a Plan and its "
                    f"anchor must share the same policy_id")
            if not is_action_source(target):
                raise ValueError(
                    f"{name}, which is not an action source (an action-plan, or a "
                    f"primary entry that declares table_format)")
            if (slug_edition_year(anchor) is None
                    or slug_edition_year(anchor) != slug_edition_year(record["doc_slug"])):
                raise ValueError(
                    f"{name}, which is from another edition; the anchor and the "
                    f"Plan must name the same edition year")
            if anchor == record["doc_slug"]:
                raise ValueError(f"{name}, which is the entry itself")
        for companion in record["companions"] or []:
            if companion["status"] == "published" and companion["doc_slug"] not in slugs:
                raise ValueError(
                    f"{path} entry {record['doc_slug']!r} has a published companion with "
                    f"doc_slug {companion['doc_slug']!r}, which is not a doc_slug in this file")

    return records
