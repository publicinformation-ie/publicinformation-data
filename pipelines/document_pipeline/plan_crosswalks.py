"""Strict loader for the curated Plan chapter crosswalks.

`plan_crosswalks.yml` sits next to `documents.yml` and maps the chapters of one
Plan edition to the next. It is hand-authored source of truth: a malformed file
or a stale chapter slug is process-fatal, because publishing a wrong map would
silently mis-compare two editions.

The loader checks the pair (same policy, newer edition second, at most one
crosswalk per newer edition), that every chapter slug of both published
`meta.json` files is accounted for, and that each mapping's relation matches the
shape of the mapping (one-to-one `carried`, many-to-one `merged`, one-to-many
`split`, `dropped` with a closed-set reason, `new` with no source). Titles are
never curated; they are copied from `meta.json` at build time.
"""
from __future__ import annotations

import datetime
import re
from pathlib import Path

import yaml

DOCUMENTS_PATH = Path(__file__).parent / "documents.yml"
PLAN_CROSSWALKS_PATH = Path(__file__).parent / "plan_crosswalks.yml"
PUBLIC_DOCUMENTS_PATH = Path(__file__).resolve().parents[2] / "public" / "documents"

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
KEY_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

VALID_RELATIONS = ("carried", "merged", "split", "dropped", "new")
VALID_DROPPED_REASONS = ("delivered", "subsumed", "deferred", "discontinued", "unknown")

_TOP_KEYS = {"crosswalks"}
_ENTRY_REQUIRED = {"from_doc", "to_doc", "reviewed_on", "mappings"}
_ENTRY_ALLOWED = _ENTRY_REQUIRED
_MAPPING_REQUIRED = {"from_chapter_slug", "to_chapter_slug", "chapter_key", "relation"}
_MAPPING_ALLOWED = _MAPPING_REQUIRED | {"reason", "note"}


class InvalidPlanCrosswalks(ValueError):
    """plan_crosswalks.yml breaks its schema or names stale chapters."""


def _iso_date(value, where: str) -> str:
    if isinstance(value, datetime.datetime):
        raise InvalidPlanCrosswalks(f"{where} has reviewed_on {value!r}; must be YYYY-MM-DD")
    if isinstance(value, datetime.date):
        text = value.isoformat()
    elif isinstance(value, str) and DATE_RE.match(value):
        text = value
    else:
        raise InvalidPlanCrosswalks(f"{where} has reviewed_on {value!r}; must be YYYY-MM-DD")
    try:
        datetime.date.fromisoformat(text)
    except ValueError as err:
        raise InvalidPlanCrosswalks(
            f"{where} has reviewed_on {value!r}; must be YYYY-MM-DD") from err
    return text


def _non_empty_str(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _edition_year(slug: str, where: str) -> int:
    from documents import slug_edition_year
    year = slug_edition_year(slug)
    if year is None:
        raise InvalidPlanCrosswalks(
            f"{where} document slug {slug!r} carries no four-digit edition year")
    return year


def _chapter_slugs(doc_slug: str, chapter_slugs_by_doc, public_documents_path) -> set:
    if chapter_slugs_by_doc is not None and doc_slug in chapter_slugs_by_doc:
        value = chapter_slugs_by_doc[doc_slug]
        if isinstance(value, dict) and "chapters" in value:
            return {c["slug"] for c in value.get("chapters") or []}
        return set(value)
    meta_path = Path(public_documents_path) / doc_slug / "meta.json"
    try:
        import json
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise InvalidPlanCrosswalks(
            f"cannot read published chapters for {doc_slug!r} from {meta_path}: {err}") from err
    chapters = meta.get("chapters")
    if not isinstance(chapters, list) or not chapters:
        raise InvalidPlanCrosswalks(
            f"published meta.json for {doc_slug!r} has no chapters list")
    return {c["slug"] for c in chapters if isinstance(c, dict) and c.get("slug")}


def _validate_mapping(index: int, item, where: str, entry_label: str) -> dict:
    place = f"{where} ({entry_label}) mappings[{index}]"
    if not isinstance(item, dict):
        raise InvalidPlanCrosswalks(f"{place} must be a mapping")
    unknown = sorted(set(item) - _MAPPING_ALLOWED)
    missing = sorted(_MAPPING_REQUIRED - set(item))
    if unknown or missing:
        raise InvalidPlanCrosswalks(
            f"{place} has unknown key(s) {unknown} and missing key(s) {missing}; "
            f"allowed: {sorted(_MAPPING_ALLOWED)}")
    from_slug = item["from_chapter_slug"]
    to_slug = item["to_chapter_slug"]
    for name, value in (("from_chapter_slug", from_slug), ("to_chapter_slug", to_slug)):
        if value is not None and not _non_empty_str(value):
            raise InvalidPlanCrosswalks(
                f"{place} has {name} {value!r}; must be a non-empty chapter slug or null")
    chapter_key = item["chapter_key"]
    if not _non_empty_str(chapter_key) or not KEY_RE.match(chapter_key.strip()):
        raise InvalidPlanCrosswalks(
            f"{place} has chapter_key {chapter_key!r}; must be a non-empty lowercase kebab identifier")
    chapter_key = chapter_key.strip()
    relation = item["relation"]
    if relation not in VALID_RELATIONS:
        raise InvalidPlanCrosswalks(
            f"{place} has relation {relation!r}; must be one of {list(VALID_RELATIONS)}")
    reason = item.get("reason")
    if reason is not None:
        if not isinstance(reason, str):
            raise InvalidPlanCrosswalks(f"{place} has reason {reason!r}; must be a string or null")
        reason = reason.strip() or None
    note = item.get("note", "")
    if note is None:
        note = ""
    if not isinstance(note, str):
        raise InvalidPlanCrosswalks(f"{place} has note {note!r}; must be a string")
    note = note.strip()

    if relation == "dropped":
        if from_slug is None:
            raise InvalidPlanCrosswalks(f"{place} is dropped but has no from_chapter_slug")
        if to_slug is not None:
            raise InvalidPlanCrosswalks(
                f"{place} is dropped and names a to_chapter_slug {to_slug!r}; dropped has no target")
        if reason is None:
            raise InvalidPlanCrosswalks(
                f"{place} is dropped without a reason; allowed: {list(VALID_DROPPED_REASONS)}")
        if reason not in VALID_DROPPED_REASONS:
            raise InvalidPlanCrosswalks(
                f"{place} has reason {reason!r}; allowed values: {list(VALID_DROPPED_REASONS)}")
    elif relation == "new":
        if from_slug is not None:
            raise InvalidPlanCrosswalks(
                f"{place} is new and names a from_chapter_slug {from_slug!r}; new has no source")
        if to_slug is None:
            raise InvalidPlanCrosswalks(f"{place} is new but has no to_chapter_slug")
        if reason is not None:
            raise InvalidPlanCrosswalks(f"{place} is {relation} and must not set reason")
    else:
        if from_slug is None or to_slug is None:
            raise InvalidPlanCrosswalks(
                f"{place} is {relation} and needs both from_chapter_slug and to_chapter_slug")
        if reason is not None:
            raise InvalidPlanCrosswalks(f"{place} is {relation} and must not set reason")
    return {
        "from_chapter_slug": from_slug.strip() if isinstance(from_slug, str) else None,
        "to_chapter_slug": to_slug.strip() if isinstance(to_slug, str) else None,
        "chapter_key": chapter_key,
        "relation": relation,
        "reason": reason,
        "note": note,
    }


def load_plan_crosswalks(path=PLAN_CROSSWALKS_PATH, *, documents=None,
                         chapter_slugs_by_doc=None,
                         public_documents_path=PUBLIC_DOCUMENTS_PATH) -> dict:
    """Parse and validate `plan_crosswalks.yml`. Raises InvalidPlanCrosswalks.

    Returns `{"crosswalks": [...]}` with mappings normalised in curated order.
    `documents` defaults to the committed `documents.yml`; `chapter_slugs_by_doc`
    defaults to each published document's `meta.json`.
    """
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as err:
        raise InvalidPlanCrosswalks(f"{path}: unreadable: {err}") from err
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise InvalidPlanCrosswalks(f"{path}: top level must be a mapping")
    unknown = sorted(set(raw) - _TOP_KEYS)
    if unknown:
        raise InvalidPlanCrosswalks(
            f"{path}: unknown top-level key(s) {unknown}; allowed: {sorted(_TOP_KEYS)}")
    entries = raw.get("crosswalks")
    if entries is None:
        entries = []
    if not isinstance(entries, list):
        raise InvalidPlanCrosswalks(f"{path}: `crosswalks` must be a list")

    if documents is None:
        from documents import load_documents
        documents = load_documents()
    docs_by_slug = {d["doc_slug"]: d for d in documents}

    out = []
    seen_to = {}
    for index, entry in enumerate(entries):
        where = f"{path}: crosswalks[{index}]"
        if not isinstance(entry, dict):
            raise InvalidPlanCrosswalks(f"{where} must be a mapping")
        unknown = sorted(set(entry) - _ENTRY_ALLOWED)
        missing = sorted(_ENTRY_REQUIRED - set(entry))
        if unknown or missing:
            raise InvalidPlanCrosswalks(
                f"{where} has unknown key(s) {unknown} and missing key(s) {missing}; "
                f"allowed: {sorted(_ENTRY_ALLOWED)}")
        from_doc, to_doc = entry["from_doc"], entry["to_doc"]
        for name, slug in (("from_doc", from_doc), ("to_doc", to_doc)):
            if not _non_empty_str(slug):
                raise InvalidPlanCrosswalks(
                    f"{where} has {name} {slug!r}; must be a non-empty doc_slug")
            if slug.strip() not in docs_by_slug:
                raise InvalidPlanCrosswalks(
                    f"{where} has {name} {slug!r}, which is not in documents.yml")
        from_doc, to_doc = from_doc.strip(), to_doc.strip()
        if from_doc == to_doc:
            raise InvalidPlanCrosswalks(f"{where} maps {from_doc!r} to itself")
        label = f"{from_doc} -> {to_doc}"
        from_entry, to_entry = docs_by_slug[from_doc], docs_by_slug[to_doc]
        if from_entry.get("policy_id") != to_entry.get("policy_id"):
            raise InvalidPlanCrosswalks(
                f"{where} ({label}) maps across policies "
                f"{from_entry.get('policy_id')!r} and {to_entry.get('policy_id')!r}")
        for slug, doc in (("from_doc", from_entry), ("to_doc", to_entry)):
            if doc.get("role", "plan") != "plan":
                raise InvalidPlanCrosswalks(
                    f"{where} ({label}) {slug} {doc['doc_slug']!r} is not a Plan (role "
                    f"{doc.get('role')!r})")
        from_year = _edition_year(from_doc, where)
        to_year = _edition_year(to_doc, where)
        if to_year <= from_year:
            raise InvalidPlanCrosswalks(
                f"{where} ({label}) has to_doc not later than from_doc "
                f"({to_year} <= {from_year})")
        if to_doc in seen_to:
            raise InvalidPlanCrosswalks(
                f"{where} ({label}) gives {to_doc!r} a second crosswalk; "
                f"it already has one from {seen_to[to_doc]!r}")
        seen_to[to_doc] = from_doc
        reviewed_on = _iso_date(entry["reviewed_on"], where)

        raw_mappings = entry["mappings"]
        if not isinstance(raw_mappings, list) or not raw_mappings:
            raise InvalidPlanCrosswalks(f"{where} ({label}) mappings must be a non-empty list")
        mappings = [_validate_mapping(i, item, where, label)
                    for i, item in enumerate(raw_mappings)]

        from_chapters = _chapter_slugs(from_doc, chapter_slugs_by_doc, public_documents_path)
        to_chapters = _chapter_slugs(to_doc, chapter_slugs_by_doc, public_documents_path)
        used_from, used_to = set(), set()
        for i, mapping in enumerate(mappings):
            place = f"{where} ({label}) mappings[{i}]"
            fs, ts = mapping["from_chapter_slug"], mapping["to_chapter_slug"]
            if fs is not None and fs not in from_chapters:
                raise InvalidPlanCrosswalks(
                    f"{place} names from_chapter_slug {fs!r}, which is not a chapter "
                    f"slug of {from_doc!r}")
            if ts is not None and ts not in to_chapters:
                raise InvalidPlanCrosswalks(
                    f"{place} names to_chapter_slug {ts!r}, which is not a chapter "
                    f"slug of {to_doc!r}")
            if fs is not None:
                used_from.add(fs)
            if ts is not None:
                used_to.add(ts)
        missing_from = sorted(from_chapters - used_from)
        missing_to = sorted(to_chapters - used_to)
        if missing_from:
            raise InvalidPlanCrosswalks(
                f"{where} ({label}) leaves chapter(s) of {from_doc!r} unmapped: {missing_from}")
        if missing_to:
            raise InvalidPlanCrosswalks(
                f"{where} ({label}) leaves chapter(s) of {to_doc!r} unmapped: {missing_to}")

        # Relation shape across the mapping set.
        by_from, by_to = {}, {}
        for i, mapping in enumerate(mappings):
            if mapping["from_chapter_slug"] is not None:
                by_from.setdefault(mapping["from_chapter_slug"], []).append(i)
            if mapping["to_chapter_slug"] is not None:
                by_to.setdefault(mapping["to_chapter_slug"], []).append(i)
        for slug, indices in by_from.items():
            relations = [mappings[i]["relation"] for i in indices]
            if len(indices) > 1 and any(r != "split" for r in relations):
                bad = [f"mappings[{i}] ({mappings[i]['relation']})" for i in indices]
                raise InvalidPlanCrosswalks(
                    f"{where} ({label}) maps from {slug!r} more than once; every such "
                    f"mapping must be split, got {', '.join(bad)}")
            if len(indices) == 1 and relations[0] == "split":
                raise InvalidPlanCrosswalks(
                    f"{where} ({label}) mappings[{indices[0]}] uses split but {slug!r} "
                    f"maps to only one chapter")
        for slug, indices in by_to.items():
            relations = [mappings[i]["relation"] for i in indices]
            if len(indices) > 1 and any(r != "merged" for r in relations):
                bad = [f"mappings[{i}] ({mappings[i]['relation']})" for i in indices]
                raise InvalidPlanCrosswalks(
                    f"{where} ({label}) maps to {slug!r} more than once; every such "
                    f"mapping must be merged, got {', '.join(bad)}")
            if len(indices) == 1 and relations[0] == "merged":
                raise InvalidPlanCrosswalks(
                    f"{where} ({label}) mappings[{indices[0]}] uses merged but {slug!r} "
                    f"has only one source mapping")

        # chapter_key: one key cannot mean different targets; a shared target
        # uses one key.
        key_targets = {}
        for i, mapping in enumerate(mappings):
            key = mapping["chapter_key"]
            target = mapping["to_chapter_slug"]
            key_targets.setdefault(key, []).append((i, target))
        for key, pairs in key_targets.items():
            targets = {t for _i, t in pairs}
            if len(targets) > 1:
                raise InvalidPlanCrosswalks(
                    f"{where} ({label}) chapter_key {key!r} maps to different "
                    f"to_chapter_slug values {sorted(str(t) for t in targets)}")
        for target, indices in by_to.items():
            keys = {mappings[i]["chapter_key"] for i in indices}
            if len(keys) > 1:
                raise InvalidPlanCrosswalks(
                    f"{where} ({label}) shared target {target!r} has more than one "
                    f"chapter_key: {sorted(keys)}")

        out.append({
            "from_doc": from_doc,
            "to_doc": to_doc,
            "reviewed_on": reviewed_on,
            "mappings": mappings,
        })
    return {"crosswalks": out}
