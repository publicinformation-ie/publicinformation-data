"""Pure builders for the series files: crosswalk.json, changelog.json and
action-register.json.

Every value here comes from published data files or curated inputs; no source
PDF text is read and no prose is generated. The builders are deterministic:
the same inputs produce byte-identical JSON.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from documents import reports_on_slugs, slug_edition_year
from lib.action_dataset import attach_placement, due_object

VALID_RELATIONS = ("carried", "merged", "split", "dropped", "new")
ACTION_FIELDS_ORDER = ("text", "lead_body", "timeline", "original_due",
                       "stated_due", "in_annex", "sector", "status")
TARGET_FIELDS_ORDER = ("metric", "value", "unit", "baseline_year", "baseline_value")
RECONCILIATION_ORDER = ("complete", "succeeded", "reviewed-no-successor",
                        "open", "unreported")

_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9/])([A-Z]{2})\s*/\s*(\d{2})\s*/\s*(\d+)"
    r"(?:\s*/\s*[A-Z]|[A-Z])?(?![A-Za-z0-9]|\s*/)")
_REPRINT_RE = re.compile(
    r"(?i)\bin addition to(?:\s+action)?\s+([A-Z]{2}/\d{2}/\d+(?:/[A-Z]|[A-Z])?)")


def render_json(content: dict) -> bytes:
    return (json.dumps(content, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _norm_ref(value) -> str:
    text = re.sub(r"\s*/\s*", "/", str(value or "").strip())
    return text.rstrip("*")


def _cell_str(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def format_due(due) -> str | None:
    """Human-readable form of a published due object, used for diff values."""
    if due is None:
        return None
    if isinstance(due, str):
        return due
    if not isinstance(due, dict):
        return str(due)
    precision = due.get("precision")
    start, end = due.get("start"), due.get("end")
    if precision == "quarter" and start:
        year = str(start)[:4]
        month = int(str(start)[5:7])
        return f"Q{(month - 1) // 3 + 1} {year}"
    if precision == "year" and start:
        return str(start)[:4]
    if precision == "month" and start:
        return str(start)[:7]
    if precision == "day" and start:
        return str(start)[:10]
    if precision == "range" and start and end:
        return f"{start} to {end}"
    if start and end and start != end:
        return f"{start} to {end}"
    if start:
        return str(start)
    if precision:
        return str(precision)
    return str(due)


# --------------------------------------------------------------------------
# crosswalk.json
# --------------------------------------------------------------------------


def _chapter_titles(meta: dict, doc_slug: str) -> dict:
    chapters = (meta or {}).get("chapters")
    if not isinstance(chapters, list):
        raise ValueError(f"meta.json for {doc_slug!r} has no chapters list")
    return {c["slug"]: c.get("title") for c in chapters
            if isinstance(c, dict) and c.get("slug")}


def build_crosswalk(entry: dict, meta_by_doc: dict, contract_version: str) -> dict:
    from_doc, to_doc = entry["from_doc"], entry["to_doc"]
    from_titles = _chapter_titles(meta_by_doc.get(from_doc), from_doc)
    to_titles = _chapter_titles(meta_by_doc.get(to_doc), to_doc)
    mappings = []
    for m in entry["mappings"]:
        fs, ts = m.get("from_chapter_slug"), m.get("to_chapter_slug")
        if fs is not None and fs not in from_titles:
            raise ValueError(f"crosswalk names unknown {from_doc!r} chapter {fs!r}")
        if ts is not None and ts not in to_titles:
            raise ValueError(f"crosswalk names unknown {to_doc!r} chapter {ts!r}")
        mappings.append({
            "from_chapter_slug": fs,
            "from_title": from_titles.get(fs) if fs is not None else None,
            "to_chapter_slug": ts,
            "to_title": to_titles.get(ts) if ts is not None else None,
            "chapter_key": m["chapter_key"],
            "relation": m["relation"],
            "reason": m.get("reason"),
            "note": m.get("note", ""),
        })
    return {
        "from_doc": from_doc,
        "to_doc": to_doc,
        "contract_version": contract_version,
        "reviewed_on": entry["reviewed_on"],
        "mappings": mappings,
    }


# --------------------------------------------------------------------------
# changelog.json
# --------------------------------------------------------------------------


def _entry(item_type, item, field, old, new, status, note=""):
    return {"item_type": item_type, "item": item, "field": field,
            "old_value": _cell_str(old), "new_value": _cell_str(new), "status": status,
            "note": note or ""}


def _same(a, b):
    return a == b


def _action_entries(actions_from, actions_to, relationships=None, status_rows=None):
    """Compare action rows across editions; matched by lineage or id+sector."""
    rows_from = actions_from or []
    rows_to = actions_to or []
    by_action_id = {r["action_id"]: r for r in rows_from}
    by_id_sector = {}
    for r in rows_from:
        by_id_sector.setdefault((r.get("id"), r.get("sector")), r)
    matched_from_ids = set()
    matched_to_ids = set()
    entries = []
    lineage_successors = set()
    for r in relationships or []:
        if r.get("family") == "lineage" and r.get("from_action_id"):
            lineage_successors.add(r["from_action_id"])
    for r in rows_to:
        if r.get("replaces"):
            lineage_successors.update(r["replaces"])

    for to_row in rows_to:
        matched = []
        for pred in to_row.get("replaces") or []:
            if pred in by_action_id:
                matched.append(by_action_id[pred])
        if not matched:
            candidate = by_id_sector.get((to_row.get("id"), to_row.get("sector")))
            if candidate is not None and candidate["action_id"] not in matched_from_ids:
                matched = [candidate]
        if matched:
            matched_to_ids.add(to_row["action_id"])
            for from_row in matched:
                matched_from_ids.add(from_row["action_id"])
                item = from_row.get("id") or to_row.get("id")
                for field in ACTION_FIELDS_ORDER:
                    if field == "status":
                        old, new = from_row.get("status"), to_row.get("status")
                        if old is None or new is None:
                            continue
                    elif field in ("original_due", "stated_due"):
                        old_obj = from_row.get(field)
                        new_obj = to_row.get(field)
                        if _same(old_obj, new_obj):
                            continue
                        old, new = format_due(old_obj), format_due(new_obj)
                    else:
                        old, new = from_row.get(field), to_row.get(field)
                        if _same(old, new):
                            continue
                    entries.append(_entry("action", item, field, old, new, "changed"))
        elif not to_row.get("replaces"):
            entries.append(_entry("action", to_row.get("id"), "text", None,
                                  to_row.get("text"), "added"))
            matched_to_ids.add(to_row["action_id"])

    for from_row in rows_from:
        if from_row["action_id"] in matched_from_ids:
            continue
        if from_row["action_id"] in lineage_successors:
            continue
        entries.append(_entry("action", from_row.get("id"), "text",
                              from_row.get("text"), None, "removed"))
    return entries


def _target_entries(targets_from, targets_to):
    if targets_from is None or targets_to is None:
        return []
    f = {(r.get("metric_key"), r.get("year")): r for r in targets_from}
    t = {(r.get("metric_key"), r.get("year")): r for r in targets_to}
    rows = []
    for key in set(f) | set(t):
        fr, tr = f.get(key), t.get(key)
        item = f"{key[0]}:{key[1]}"
        status = "changed"
        if fr is None:
            status = "added"
        elif tr is None:
            status = "removed"
        for field in TARGET_FIELDS_ORDER:
            old = None if fr is None else fr.get(field)
            new = None if tr is None else tr.get(field)
            if _same(old, new):
                continue
            rows.append((tr or fr, _entry("target", item, field, old, new, status)))
    rows.sort(key=lambda pair: (
        str((pair[0] or {}).get("sector") or ""),
        str((pair[0] or {}).get("metric_key") or ""),
        (pair[0] or {}).get("year") if isinstance((pair[0] or {}).get("year"), int) else 0,
        TARGET_FIELDS_ORDER.index(pair[1]["field"]),
        pair[1]["old_value"] or "", pair[1]["new_value"] or ""))
    return [entry for _row, entry in rows]


def _term_entries(from_doc, to_doc, glossaries_from, glossaries_to, term_aliases):
    entries = []
    if term_aliases is not None:
        aliases = term_aliases.get("aliases") or []
        for alias in aliases:
            terms = alias.get("terms") or []
            to_terms = [t for t in terms if t.get("doc_slug") == to_doc]
            other_terms = [t for t in terms if t.get("doc_slug") != to_doc]
            if not to_terms:
                continue
            new_term = to_terms[0]
            for old_term in other_terms:
                if old_term.get("term") == new_term.get("term"):
                    continue
                note = new_term.get("note") or old_term.get("note") or ""
                entries.append(_entry(
                    "term", alias.get("key"), "term",
                    old_term.get("term"), new_term.get("term"), "changed", note))
    if glossaries_from is not None and glossaries_to is not None:
        f = {r.get("term"): r for r in glossaries_from if isinstance(r, dict)}
        t = {r.get("term"): r for r in glossaries_to if isinstance(r, dict)}
        for term in sorted(set(f) | set(t)):
            fr, tr = f.get(term), t.get(term)
            if fr is None or tr is None:
                if fr is None:
                    entries.append(_entry("term", term, "definition", None,
                                          tr.get("definition"), "added"))
                else:
                    entries.append(_entry("term", term, "definition",
                                          fr.get("definition"), None, "removed"))
            elif not _same(fr.get("definition"), tr.get("definition")):
                entries.append(_entry("term", term, "definition",
                                      fr.get("definition"), tr.get("definition"),
                                      "changed"))
    entries.sort(key=lambda e: (e["item"] or "", e["field"],
                                e["old_value"] or "", e["new_value"] or "",
                                e["status"], e["note"]))
    return entries


def _reprint_entries(from_doc, reprints, action_records):
    """Due-date changes recorded by reprints in the from edition.

    A reprint in an edition's annex records a new due date for an earlier
    action (for example EL/24/3 reprinted in the CAP25 annex). The changelog
    reports that published data change alongside cross-edition diffs.
    """
    if not reprints or not action_records:
        return []
    from_year = slug_edition_year(from_doc)
    by_id = {r["action_id"]: r for r in reprints
             if slug_edition_year(r.get("source_slug")) == from_year}
    entries = []
    for action_id, reprint in sorted(by_id.items()):
        action = action_records.get(action_id)
        if not action:
            continue
        old = due_object(action)
        new = None
        precision = reprint.get("stated_due_precision")
        if precision:
            new = {"start": reprint.get("stated_due_start"),
                   "end": reprint.get("stated_due_end"), "precision": precision}
        if old is None or new is None or old == new:
            continue
        item = action.get("action_number") or reprint.get("action_reference_printed")
        entries.append(_entry("action", item, "original_due",
                              format_due(old), format_due(new), "changed"))
    return entries


def build_changelog(*, from_doc, to_doc, contract_version, crosswalk_entry,
                    actions_by_doc=None, targets_by_doc=None,
                    glossaries_by_doc=None, term_aliases=None,
                    relationships=None, reprints=None, action_records=None) -> dict:
    actions_by_doc = actions_by_doc or {}
    targets_by_doc = targets_by_doc or {}
    glossaries_by_doc = glossaries_by_doc or {}
    entries = []

    # Chapters: one entry per crosswalk mapping, in curated order.
    for mapping in (crosswalk_entry or {}).get("mappings") or []:
        relation = mapping.get("relation")
        old_title = mapping.get("from_title")
        new_title = mapping.get("to_title")
        if relation == "dropped":
            status, old_title, new_title = "removed", old_title, None
        elif relation == "new":
            status, old_title, new_title = "added", None, new_title
        else:
            status = "changed"
        entries.append(_entry("chapter", mapping.get("chapter_key"), "relation",
                              old_title, new_title, status, mapping.get("note", "")))

    # Actions: both editions' actions.json plus reprint due-date changes.
    a_from = actions_by_doc.get(from_doc)
    a_to = actions_by_doc.get(to_doc)
    action_entries = []
    if a_from is not None and a_to is not None:
        action_entries.extend(_action_entries(a_from.get("actions") or [],
                                              a_to.get("actions") or [],
                                              relationships))
    action_entries.extend(_reprint_entries(from_doc, reprints, action_records))
    action_entries.sort(key=lambda e: (_natural_key(e["item"]),
                                       ACTION_FIELDS_ORDER.index(e["field"])
                                       if e["field"] in ACTION_FIELDS_ORDER else 99,
                                       e["old_value"] or "", e["new_value"] or ""))
    entries.extend(action_entries)

    # Targets and terms.
    def _rows(doc, key):
        content = targets_by_doc.get(doc)
        return None if content is None else content.get("targets") or []
    entries.extend(_target_entries(
        _rows(from_doc, "targets"), _rows(to_doc, "targets")))

    def _terms(doc):
        content = glossaries_by_doc.get(doc)
        return None if content is None else content.get("terms") or []
    entries.extend(_term_entries(from_doc, to_doc, _terms(from_doc), _terms(to_doc),
                                 term_aliases))

    return {"from_doc": from_doc, "to_doc": to_doc,
            "contract_version": contract_version, "entries": entries}


def _natural_key(value):
    parts = []
    for token in re.split(r"(\d+)", str(value or "")):
        if not token:
            continue
        parts.append((0, int(token)) if token.isdigit() else (1, token.upper()))
    return tuple(parts)


# --------------------------------------------------------------------------
# action-register.json
# --------------------------------------------------------------------------


def _default_sector_prefixes() -> set:
    root = Path(__file__).resolve().parents[4]
    path = root / "pipelines" / "actions_pipeline" / "cap_sectors.yml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {prefix for sector in raw.get("sectors") or []
            for prefix in sector.get("prefixes") or []}


def _stated_due_index(stated_records, observations) -> dict:
    records = stated_records
    if records is None:
        records = [o for o in observations
                   if o.get("stated_deadline_precision")]
    latest = {}
    for rec in records:
        precision = rec.get("stated_deadline_precision")
        if not precision:
            continue
        key = (rec.get("as_of") or "", rec.get("report_slug") or "")
        current = latest.get(rec["action_id"])
        if current is None or key > current[0]:
            latest[rec["action_id"]] = (key, {
                "start": rec.get("stated_deadline_start"),
                "end": rec.get("stated_deadline_end"),
                "precision": precision})
    return {k: v[1] for k, v in latest.items()}


def _reprint_due_index(reprints, actions_by_id) -> dict:
    best = {}
    for r in reprints or []:
        action = actions_by_id.get(r.get("action_id"))
        if not action:
            continue
        if (r.get("stated_due_start") == action.get("original_deadline_start")
                and r.get("stated_due_end") == action.get("original_deadline_end")):
            continue
        precision = r.get("stated_due_precision")
        if not precision:
            continue
        due = {"start": r.get("stated_due_start"),
               "end": r.get("stated_due_end"), "precision": precision}
        key = slug_edition_year(r.get("source_slug")) or 0
        current = best.get(r["action_id"])
        if current is None or key > current[0]:
            best[r["action_id"]] = (key, due)
    return {k: v[1] for k, v in best.items()}


def extract_citations(text, sector_prefixes) -> list[tuple[str, str]]:
    """(canonical_id, printed_form) for action-ID tokens in one report text."""
    found = []
    for match in _TOKEN_RE.finditer(text or ""):
        if match.group(1) not in sector_prefixes:
            continue
        printed = match.group(0)
        canonical = re.sub(r"\s*/\s*", "/", printed)
        found.append((canonical, printed))
    return found


def _report_slugs_for(report_doc) -> set:
    return set(reports_on_slugs(report_doc.get("reports_on")))


def build_register(*, actions, observations, relationships, documents, newest_doc,
                   contract_version, dataset_version, plan_action_files=None,
                   reviewed_without_successor=None, report_texts=None,
                   stated_records=None, reprints=None, sector_prefixes=None) -> dict:
    docs_by_slug = {d["doc_slug"]: d for d in documents}
    newest_doc_entry = docs_by_slug.get(newest_doc) or {}
    series_policy_id = newest_doc_entry.get("policy_id") or "climate-action-plan"
    sector_prefixes = set(sector_prefixes) if sector_prefixes is not None \
        else _default_sector_prefixes()

    # CAP actions only (same policy_id), all editions; transport excluded.
    series_doc_slugs = {d["doc_slug"] for d in documents
                        if d.get("policy_id") == series_policy_id}
    cap_actions = [a for a in actions if a.get("plan_slug") in series_doc_slugs]

    # Placement from own actions.json rows (transform already places them; this
    # makes the builder usable from a raw resolved list too).
    if any("chapter_slug" not in a for a in cap_actions) and plan_action_files:
        cap_actions = attach_placement(cap_actions, plan_action_files)
    by_action = {a["action_id"]: a for a in cap_actions}

    # Plan chapter: the Plan edition's actions.json row (joined row for an
    # annex action, own row for a Plan action); null for CAP23 (no actions.json).
    plan_chapter = {}
    for doc in documents:
        if (doc.get("policy_id") != series_policy_id
                or doc.get("role") != "plan"
                or doc.get("policy_role") != "primary"):
            continue
        content = (plan_action_files or {}).get(doc["doc_slug"])
        for row in (content or {}).get("actions") or []:
            if row.get("action_id") is not None:
                plan_chapter[row["action_id"]] = row.get("chapter_slug")

    reviews = {r["action_id"]: r for r in (reviewed_without_successor or [])}

    # Status observations by action.
    obs_by_action = {}
    for o in observations:
        obs_by_action.setdefault(o["action_id"], []).append(o)

    # Lineage edges only.
    lineage = [r for r in (relationships or [])
               if r.get("family") == "lineage" and r.get("to_action_id")]
    succ_map, pred_map = {}, {}
    for edge in lineage:
        succ_map.setdefault(edge["from_action_id"], []).append(
            {"action_id": edge["to_action_id"], "relationship": edge["relationship"]})
        pred_map.setdefault(edge["to_action_id"], []).append(
            {"action_id": edge["from_action_id"], "relationship": edge["relationship"]})

    # Citation lookup from every published action reference variant.
    ref_lookup = {}
    for a in cap_actions:
        refs = {a.get("action_number"), a.get("action_reference_printed"),
                *(a.get("id_variants") or [])}
        for ref in refs:
            if ref:
                ref_lookup.setdefault(_norm_ref(ref), set()).add(a["action_id"])

    mentions = {}
    unmatched = []
    report_texts = report_texts or {}
    for report in documents:
        slug = report.get("doc_slug")
        if (slug not in report_texts
                or report.get("policy_id") != series_policy_id
                or report.get("role") != "report"):
            continue
        reported = _report_slugs_for(report)
        seen_mentions, seen_unmatched = set(), set()
        for canonical, printed in extract_citations(report_texts[slug], sector_prefixes):
            candidates = ref_lookup.get(_norm_ref(canonical), set())
            restricted = {c for c in candidates
                          if (by_action.get(c) or {}).get("plan_slug") in reported}
            pool = restricted or candidates
            chosen = None
            if len(pool) == 1:
                chosen = next(iter(pool))
            elif len(pool) > 1:
                observed = {c for c in pool
                            if any(o.get("report_slug") == slug
                                   for o in obs_by_action.get(c, []))}
                if len(observed) == 1:
                    chosen = next(iter(observed))
                else:
                    newest = max(pool, key=lambda c: (
                        slug_edition_year((by_action.get(c) or {}).get("plan_slug")) or 0,
                        (by_action.get(c) or {}).get("plan_slug") or "", c))
                    chosen = newest
            if chosen is None:
                key = (slug, canonical, printed)
                if key not in seen_unmatched:
                    unmatched.append({"id": canonical, "printed_form": printed,
                                      "report_slug": slug})
                    seen_unmatched.add(key)
            else:
                key = (chosen, slug, printed)
                if key not in seen_mentions:
                    mentions.setdefault(chosen, []).append(
                        {"report_slug": slug, "printed_form": printed})
                    seen_mentions.add(key)

    actions_by_id = {a["action_id"]: a for a in actions}
    stated_map = _stated_due_index(stated_records, observations)
    reprint_map = _reprint_due_index(reprints, actions_by_id)

    counts = {name: 0 for name in RECONCILIATION_ORDER}
    rows = []
    for action in cap_actions:
        aid = action["action_id"]
        plan_slug = action["plan_slug"]
        obs = sorted(obs_by_action.get(aid, []),
                     key=lambda o: (o.get("as_of") or "", o.get("report_slug") or "",
                                    o.get("status") or ""))
        latest = None
        if obs:
            dated = [o for o in obs if o.get("as_of")]
            if dated:
                latest_as_of = max(o["as_of"] for o in dated)
                on_latest = [o for o in dated if o["as_of"] == latest_as_of]
                if len(on_latest) > 1:
                    names = ", ".join(sorted(str(o.get("report_slug")) for o in on_latest))
                    raise ValueError(
                        f"{aid}: two observations on the latest date {latest_as_of}: {names}")
                latest = on_latest[0]
        timeline = [{"as_of": o.get("as_of"), "report_slug": o.get("report_slug"),
                     "status": o.get("status")}
                    for o in obs if o.get("as_of")]
        successors = sorted(succ_map.get(aid, []),
                            key=lambda e: (e["action_id"], e["relationship"]))
        predecessors = sorted(pred_map.get(aid, []),
                              key=lambda e: (e["action_id"], e["relationship"]))
        latest_status = latest.get("status") if latest else None
        reviewed = aid in reviews
        if latest_status == "Complete":
            reconciliation = "complete"
        elif successors:
            reconciliation = "succeeded"
        elif reviewed:
            reconciliation = "reviewed-no-successor"
        elif latest_status is not None:
            reconciliation = "open"
        else:
            reconciliation = "unreported"
        counts[reconciliation] += 1
        stated_due = stated_map.get(aid) or reprint_map.get(aid)
        lead = action.get("lead")
        if isinstance(lead, str) and not lead.strip():
            lead = None
        row = {
            "action_id": aid,
            "id": action.get("action_number"),
            "plan_slug": plan_slug,
            "edition_year": slug_edition_year(plan_slug),
            "in_annex": bool(action.get("in_annex")),
            "text": action.get("action_text_clean"),
            "lead": lead,
            "chapter_slug": action.get("chapter_slug"),
            "plan_chapter_slug": plan_chapter.get(aid),
            "original_due": due_object(action),
            "stated_due": stated_due,
            "latest_status": latest_status,
            "latest_status_as_of": latest.get("as_of") if latest else None,
            "latest_status_report": latest.get("report_slug") if latest else None,
            "status_timeline": timeline,
            "predecessors": predecessors,
            "successors": successors,
            "report_mentions": sorted(mentions.get(aid, []),
                                      key=lambda m: (m["report_slug"], m["printed_form"])),
            "reconciliation": reconciliation,
            "reviewed_without_successor": reviewed,
        }
        rows.append(row)

    rows.sort(key=lambda r: (-(r["edition_year"] or 0), _natural_key(r["id"]),
                             r["plan_slug"], r["action_id"]))
    unmatched.sort(key=lambda u: (u["report_slug"], u["id"], u["printed_form"]))
    return {
        "series": series_policy_id,
        "newest_doc": newest_doc,
        "contract_version": contract_version,
        "dataset_version": dataset_version,
        "counts": counts,
        "unmatched_ids": unmatched,
        "actions": rows,
    }


def explicit_complements(text: str) -> list[str]:
    """Action references cited by `In addition to [action] <ref>` in text."""
    return [m.group(1) for m in _REPRINT_RE.finditer(text or "")]
