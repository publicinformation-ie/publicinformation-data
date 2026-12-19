#!/usr/bin/env python3
"""Step: resolve_action_identity — give every published commitment a stable
name, and hang each report's observations off it.

Upstream, an action is identified by where its text sat on a page
(`p009-t01-r01`). That is a fine provenance record and a terrible identity: it
changes if the PDF is re-typeset, and it says nothing about which action the
document itself calls "action 48". This step derives identity from what the
document *states*:

    action_id = {plan_slug}#{action_number}

The plan edition is deliberately part of the key. An action renumbered in a
later plan is genuinely a different published row — a citation of "SMP action
48" means the 2022-2025 one — so continuity across editions is expressed as a
relationship (extract_relationships), never by collapsing two rows into one.
Action numbers are unique only within a plan, which is exactly why the key is
namespaced.

Two further jobs:

  * **The original deadline comes from the plan that declares the action**,
    never from a progress report. A deadline in a report is a *reported*
    deadline. Sourcing the baseline from the earliest report was considered and
    rejected: it agrees with the plan on ~91% of the SMP corpus, which is what
    makes it dangerous rather than merely imprecise — it would look right
    almost everywhere while being wrong on exactly the actions whose first
    reported deadline differs from the plan's, whether earlier or later.
  * **Observations join to actions via the report's explicit `reports_on`**,
    never inferred from content or filename. An observation whose number has no
    matching plan action is `UnresolvedActionNumber`: skipped and logged, never
    guessed onto a neighbouring action.
"""
import argparse
import hashlib
import re
import sys
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from lib.date_parse import OPEN_ENDED, is_recurring, parse_date
from lib.file_utils import append_errors, read_json, write_json, write_status
from lib.text_repairs import repair_text

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from cap_sectors import SectorMap  # noqa: E402
from action_references import (  # noqa: E402
    InvalidReference,
    edition_year,
    parse_reference,
)
from text_reviews import (  # noqa: E402
    TEXT_REVIEWS_PATH,
    filter_text_mismatches,
    load_text_reviews,
    mismatch_key,
)

STEP_NAME = "resolve_action_identity"

# Column aliases. extract_actions keys `columns` with normalize_text (not
# normalize_header), so the keys keep their source casing — always compare
# lowercased.
LEAD_ALIASES = ("owner", "lead", "lead organisation", "lead body",
                "responsible body", "responsible")
SUPPORT_ALIASES = ("support", "supporting bodies", "support organisation",
                   "supporting")
OUTPUT_ALIASES = ("output", "outputs", "proposed output")
TIMELINE_ALIASES = ("timeline & output", "timeline and output", "timeline",
                    "timeline & outputs", "timeframe", "deadline", "target date")
MILESTONE_ALIASES = ("interim milestones", "milestones", "interim milestone")
DELIVERY_STEPS_ALIASES = ("steps necessary for delivery",)
# A column that carries the action's printed reference (Climate Action Plan
# annexes: `Action Number`). Plans that number their actions with a leading
# ordinal in the action cell have no such column.
REFERENCE_ALIASES = ("action number", "action no", "action no.",
                     "action reference", "reference", "ref", "ref.")

_BEL = "\x07"
_ORDINAL_RE = re.compile(r"^\s*(\d{1,3})\s*[.)]\s*")
_YEAR_RE = re.compile(r"\d{4}")
_QUARTER_PREFIX_RE = re.compile(r"q\s?([1-4])\s*$", re.IGNORECASE)
_DASHES = "-–—"


def _error_dict(error_type: str, message: str, context: dict) -> dict:
    return {"step": STEP_NAME,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "error_type": error_type,
            "error_message": message,
            "context": context}


def mint_action_id(plan_slug: str, action_number) -> str:
    return f"{plan_slug}#{action_number}"


def strip_leading_ordinal(text):
    """`(action_number, clean_text)` for a plan action cell.

    Plan action cells carry their number as a leading ordinal and are peppered
    with `\\x07` (BEL) bullet artifacts, e.g. `"1. \\x07Develop and publish…"`.
    Stripping both is mechanical, but it is a named, tested transform rather
    than an incidental regex because the number it recovers *is* the published
    identity of the row.
    """
    cleaned = (text or "").replace(_BEL, " ")
    cleaned = " ".join(cleaned.split())
    match = _ORDINAL_RE.match(cleaned)
    if not match:
        return None, cleaned
    return int(match.group(1)), cleaned[match.end():].strip()


def column_value(columns: dict, aliases) -> str:
    lowered = {str(key).lower(): value for key, value in (columns or {}).items()}
    for alias in aliases:
        if lowered.get(alias):
            return lowered[alias]
    return ""


def _date_candidates(text):
    """`(year, quarter, labelled)` for every year token that could be a date.

    Rejects a year adjacent to a dash — `IMMAC 2025-2030` is the title of a
    contract, not a deadline, and naive "latest year wins" reads 2030 out of
    it. `labelled` marks a year introduced the way this corpus introduces
    milestones: `Q<n> <year>` or `<year>:`.
    """
    candidates = []
    for match in _YEAR_RE.finditer(text):
        before, after = text[:match.start()], text[match.end():]
        # `before[-1:] in _DASHES`/`after[:1] in _DASHES` would wrongly reject
        # every match at the very start (or end) of `text`: an empty slice is
        # a substring of any string in Python, so `"" in _DASHES` is True.
        # `.endswith`/`.startswith` on the dash tuple don't have that trap.
        if before.endswith(tuple(_DASHES)) or after.startswith(tuple(_DASHES)):
            continue
        quarter_match = _QUARTER_PREFIX_RE.search(before)
        if quarter_match:
            candidates.append((int(match.group()), int(quarter_match.group(1)), True))
        else:
            candidates.append((int(match.group()), None,
                               after.lstrip(" ").startswith(":")))
    return candidates


def _parse_candidate(candidate):
    year, quarter, _ = candidate
    return parse_date(f"Q{quarter} {year}" if quarter else str(year))


@dataclass(frozen=True)
class DeadlineResolution:
    """One plan action's original deadline, display-ready.

    `parsed`/`confidence` are the structured result (`"stated"` for what the
    document wrote, `"interpreted"` for what the last-milestone rule
    concluded); `label` is the short display form a consumer can print
    without re-parsing anything, and `milestones` is the plan's own interim
    milestone prose. A cell with no resolvable deadline yields null
    parsed/confidence and an empty label — never a guessed date.
    """

    parsed: dict | None
    confidence: str | None
    label: str
    milestones: str


def _format_candidate(candidate):
    """The display form of a `(year, quarter, labelled)` candidate."""
    year, quarter, _ = candidate
    return f"Q{quarter} {year}" if quarter else str(year)


def _label_for(parsed, raw_text):
    """Short display label for a transcribed date.

    An open-ended cell would otherwise label itself with the whole cell text
    (`"Annual campaigns"`); `Annual`/`Ongoing` is what the deadline actually
    says. Every other precision keeps the normalised raw text, which for a
    transcribed cell is already short.
    """
    if parsed["precision"] in OPEN_ENDED and not re.search(r"\d", raw_text):
        return parsed["precision"].capitalize()
    return raw_text


def _default_milestones(timeline, parsed, label, explicit):
    """The milestone prose to publish alongside a deadline.

    A separate milestone column wins whenever the plan publishes one. A bare
    date (the timeline *is* the label) and an open-ended cell have no
    separate milestones to keep, and nothing is attributed to a deadline that
    did not resolve. Anything else is milestone prose — the timeline cell
    itself, preserved in full rather than flattened into the label.
    """
    if explicit:
        return explicit
    if parsed is None or parsed["precision"] in OPEN_ENDED or timeline == label:
        return ""
    return timeline


_NO_DEADLINE = {"", "-", "\u2013", "\u2014"}


def _printed_label(timeline):
    """D10: when no deadline can be parsed the label is the Timeline text as
    printed (whitespace-normalised), or None for an empty or dash cell. A dash
    is not inherited from a parent row."""
    return None if timeline in _NO_DEADLINE else timeline


def resolve_deadline(raw_date, timeline_cell,
                     milestone_cell="") -> DeadlineResolution:
    """Resolve one plan action's original deadline into a display-ready form.

    Order of authority, each return carrying its milestone prose:

    1. A separate deadline column (`raw_date`) wins outright — the plan
       stating the deadline is worth more than any inference from prose.
    2. A timeline cell that *is* a single date is transcribed, `"stated"`.
    3. A timeline cell with exactly one distinct candidate `(year, quarter)`
       resolves to that candidate, `"stated"`.
    4. A multi-milestone cell with at least one labelled milestone resolves
       to its latest candidate by `(year, quarter or 4)`, `"interpreted"` —
       the last milestone is the deadline whether or not its year carried a
       label, since the labelled ones establish the cell as a milestone list.
    5. Several candidate years with no milestone label among them have no
       rule that picks one, so the result is refused rather than guessed at;
       a cell with no candidates at all is refused the same way.
    """
    raw_date = " ".join(str(raw_date or "").split())
    timeline = " ".join(str(timeline_cell or "").replace(_BEL, " ").split())

    if raw_date:
        parsed = parse_date(raw_date)
        if parsed is not None:
            label = _label_for(parsed, raw_date)
            return DeadlineResolution(
                parsed, "stated", label,
                _default_milestones(timeline, parsed, label, milestone_cell))

    if timeline:
        parsed = parse_date(timeline)
        if parsed is not None:
            label = _label_for(parsed, timeline)
            return DeadlineResolution(
                parsed, "stated", label,
                _default_milestones(timeline, parsed, label, milestone_cell))

    candidates = _date_candidates(timeline)
    distinct = {(year, quarter) for year, quarter, _ in candidates}
    if len(distinct) == 1:
        candidate = candidates[0]
        parsed = _parse_candidate(candidate)
        label = _format_candidate(candidate)
        return DeadlineResolution(
            parsed, "stated", label,
            _default_milestones(timeline, parsed, label, milestone_cell))

    if candidates:
        if not any(candidate[2] for candidate in candidates):
            # Several candidate years, none introduced as a milestone: there
            # is no rule that picks one, so refuse rather than take the
            # latest.
            return DeadlineResolution(
                None, None, _printed_label(timeline),
                _default_milestones(timeline, None, "", milestone_cell))
        # The last-milestone rule: the latest candidate year is the deadline.
        candidate = max(candidates, key=lambda c: (c[0], c[1] or 4))
        parsed = _parse_candidate(candidate)
        label = _format_candidate(candidate)
        return DeadlineResolution(
            parsed, "interpreted", label,
            _default_milestones(timeline, parsed, label, milestone_cell))

    return DeadlineResolution(
        None, None, _printed_label(timeline),
        _default_milestones(timeline, None, "", milestone_cell))


def resolve_original_deadline(raw_date, timeline_cell):
    """`(structured_date | None, confidence | None)` — compatibility wrapper
    around `resolve_deadline` for callers that predate the label/milestones
    fields.

    `confidence` is published so a consumer can tell what the document *stated*
    from what we *concluded* (in the 2022-2025 plan's 91 baselines, measured at
    the 2.1.0 release: 68 stated, 23 interpreted by the latest-milestone rule)
    without having to re-derive that judgement from the raw text.
    """
    result = resolve_deadline(raw_date, timeline_cell)
    return result.parsed, result.confidence


ANNEX_SLUG_SUFFIX = "-annex-of-actions"


def is_annex_slug(slug) -> bool:
    """True for a Climate Action Plan annex document. Only an annex's own
    actions are "in the annex" by virtue of the document itself."""
    return str(slug or "").endswith(ANNEX_SLUG_SUFFIX)


def _normalise_font(font) -> str:
    return " ".join(str(font or "").split())


def _row_deadline(raw, columns):
    """`(timeline_raw, resolution)` for one extracted row."""
    timeline_raw = (column_value(columns, TIMELINE_ALIASES)
                    or raw.get("raw_date") or "").replace(_BEL, " ")
    timeline_raw = " ".join(timeline_raw.split())
    milestone_raw = column_value(columns, MILESTONE_ALIASES)
    return timeline_raw, resolve_deadline(raw.get("raw_date"), timeline_raw,
                                          milestone_raw)


def _mint_record(record, meta, sector_map, errors, legacy):
    """Every action one extracted document declares, as candidate rows.

    A candidate carries its `reference_font` (the printed font of the
    reference cell, when the parser recorded it) under a private key; the
    anchoring step needs it and drops it. Legacy reprints (a reference whose
    delivery year predates the edition) are not minted. They are appended to
    `legacy` so a later step can attach their stated date to the action that
    first declared them."""
    plan_slug = record["doc_slug"]
    seen_ids = set()
    candidates = []
    for raw in record.get("actions") or []:
        source_ref = raw.get("action_id")
        columns = raw.get("columns") or {}
        where = {"plan_slug": plan_slug, "source_ref": source_ref,
                 "source_page": raw.get("source_page")}

        reference_cell = column_value(columns, REFERENCE_ALIASES)
        if reference_cell:
            # The plan prints a reference column (Climate Action Plan
            # annexes). It is the identity; the action cell is only text.
            correction = raw.get("reference_correction")
            try:
                reference = parse_reference(reference_cell)
                printed_as = reference.printed
                if correction:
                    # D8: a curated misprint correction; the corrected
                    # reference is the identity, the misprint stays in
                    # action_reference_printed.
                    reference = parse_reference(reference_cell.replace(
                        correction["printed"], correction["corrected"], 1))
            except InvalidReference as e:
                errors.append(_error_dict(
                    e.error_type, f"{e} Row skipped, no number minted.",
                    {**where, "raw_reference": reference_cell}))
                continue
            if reference.year is not None:
                # Fatal for a slug that does not name its edition (3.2e).
                plan_year = edition_year(plan_slug)
                if reference.year < plan_year:
                    errors.append(_error_dict(
                        "OutOfEditionReference",
                        f"Reference delivery year {reference.year} is "
                        f"earlier than the {plan_year} edition: a legacy "
                        f"reprint, excluded from this edition.",
                        {**where, "raw_reference": reference_cell,
                         "edition_year": plan_year}))
                    legacy.append({"plan_slug": plan_slug, "number": reference.number,
                                   "printed": printed_as, "raw": raw,
                                   "columns": columns, "where": where})
                    continue
            number = reference.number
            printed = printed_as if correction else reference.printed
            flags = reference.flags
            action_text = " ".join(
                (raw.get("action") or "").replace(_BEL, " ").split())
        elif raw.get("action_number"):
            # A document-specific extractor (`table_format` in
            # documents.yml) states the printed number outright, e.g. the
            # RSS Phase 2 sub-action "7A". It is the identity.
            number = str(raw["action_number"]).strip()
            printed, flags = number, []
            action_text = " ".join(
                (raw.get("action") or "").replace(_BEL, " ").split())
        else:
            ordinal, action_text = strip_leading_ordinal(raw.get("action"))
            if ordinal is None:
                errors.append(_error_dict(
                    "UnresolvedActionNumber",
                    "Plan action cell carries no leading ordinal and the "
                    "row no reference column, so the row has no stated "
                    "number to be identified by; skipped.",
                    {**where, "raw_reference": None}))
                continue
            number = str(ordinal)
            printed, flags = number, []

        action_id = mint_action_id(plan_slug, number)
        if action_id in seen_ids:
            errors.append(_error_dict(
                "DuplicateActionReference",
                "The plan prints this reference on more than one row (for "
                "example with and without a flag); the first row is "
                "kept, this one is excluded.",
                {**where, "action_number": number,
                 "raw_reference": reference_cell or number}))
            continue
        seen_ids.add(action_id)

        timeline_raw, resolution = _row_deadline(raw, columns)
        parsed, confidence = resolution.parsed, resolution.confidence
        # A dash-only cell (CAP23 prints `-`) states "no deadline": the raw
        # text is kept, but it is not a failed parse.
        if timeline_raw.strip(_DASHES) and parsed is None:
            errors.append(_error_dict(
                "DateParseError",
                "Timeline cell is non-empty but yielded no confident "
                "deadline; raw text kept, structured fields null.",
                {"plan_slug": plan_slug, "action_number": number,
                 "original_timeline_raw": timeline_raw}))

        sector, prefix = sector_map.for_reference(number)
        if prefix is not None and sector is None:
            errors.append(_error_dict(
                "UnmappedSectorPrefix",
                f"Reference prefix {prefix!r} is not in cap_sectors.yml; "
                f"sector left null, never guessed.",
                {**where, "action_number": number}))

        candidates.append({
            "action_id": action_id,
            "public_body_id": meta.get("public_body_id") or record.get("public_body_id"),
            "plan_slug": plan_slug,
            "plan_title": meta.get("doc_title") or record.get("doc_title") or plan_slug,
            "source_url": meta.get("source_url") or record.get("source_url") or "",
            "action_number": number,
            "action_reference_printed": printed,
            "action_flags": flags,
            "action_text": action_text,
            "action_text_clean": repair_text(action_text),
            "original_deadline_raw": timeline_raw,
            "original_deadline_start": parsed["start"] if parsed else None,
            "original_deadline_end": parsed["end"] if parsed else None,
            "original_deadline_precision": parsed["precision"] if parsed else None,
            "original_deadline_confidence": confidence,
            "original_deadline_label": resolution.label,
            "original_deadline_milestones": repair_text(resolution.milestones),
            "original_timeline_raw": timeline_raw,
            "lead": column_value(columns, LEAD_ALIASES),
            "support": column_value(columns, SUPPORT_ALIASES),
            "output": column_value(columns, OUTPUT_ALIASES),
            "delivery_steps": column_value(columns, DELIVERY_STEPS_ALIASES),
            "sector": sector,
            "recurring": is_recurring(parsed),
            "source_page": raw.get("source_page"),
            "source_ref": source_ref,
            "_reference_font": _normalise_font(columns.get("Reference Font")),
        })
    return candidates


def _anchor_of(record, meta):
    return record.get("action_anchor") or meta.get("action_anchor")


def _marker_font_of(record, meta):
    return _normalise_font(record.get("annex_marker_font")
                           or meta.get("annex_marker_font"))


def _same_reference(number, other_numbers):
    """The spelling under which `other_numbers` declares `number`, or None.
    The exact spelling wins. Only then is the other sub-action spelling
    tried (`EL/23/10B` and `EL/23/10/B`), never an invented one."""
    if number in other_numbers:
        return number
    alternate = _alternate_sub_action_spelling(number)
    if alternate and alternate in other_numbers:
        return alternate
    return None


def build_actions(plan_records, plan_meta, extras=None):
    """`(actions, errors)` — the canonical action set across every plan.

    When `extras` is a dict it also receives `joined_rows` (anchored rows
    that mint no action), `reprints` (legacy reprints that state a date for
    an earlier action) and `printed_forms` (action_id to every printed
    spelling seen), which `main` publishes beside the actions."""
    errors = []
    sector_map = SectorMap()
    legacy = []
    candidates = {}
    order = []
    records_by_slug = {}
    for record in plan_records:
        slug = record["doc_slug"]
        records_by_slug[slug] = record
        order.append(slug)
        candidates[slug] = _mint_record(
            record, plan_meta.get(slug) or {}, sector_map, errors, legacy)

    # Anchoring (D1). A record that names an anchor loses every row whose
    # reference the anchor already declares: that row becomes a joined row,
    # published only in actions.json. The anchor's own rows always mint, so a
    # published identity never moves when an anchor is added later.
    joined_rows = []
    annex_refs = {}        # plan slug -> numbers its annex declares
    anchored_plans = set()  # plans whose annex membership is decided by an anchor
    anchor_of = {}
    for slug in order:
        record = records_by_slug[slug]
        anchor = _anchor_of(record, plan_meta.get(slug) or {})
        if not anchor:
            continue
        if anchor not in candidates or anchor == slug:
            errors.append(_error_dict(
                "AnchorNotPublished",
                f"{slug!r} names {anchor!r} as its anchor, but that document "
                f"published no actions in this run; no row is joined.",
                {"plan_slug": slug, "action_anchor": anchor}))
            continue
        if _anchor_of(records_by_slug[anchor], plan_meta.get(anchor) or {}):
            errors.append(_error_dict(
                "AnchorIsAnchored",
                f"{slug!r} names {anchor!r} as its anchor, but that document "
                f"has an anchor of its own; no row is joined.",
                {"plan_slug": slug, "action_anchor": anchor}))
            continue
        anchor_of[slug] = anchor
        anchor_numbers = {c["action_number"] for c in candidates[anchor]}
        plan_slug = anchor if is_annex_slug(slug) else slug
        plan_side = anchor if plan_slug == anchor else slug
        keep, matched = [], set()
        for candidate in candidates[slug]:
            declared = _same_reference(candidate["action_number"], anchor_numbers)
            if declared is None:
                keep.append(candidate)
                continue
            matched.add(candidate["action_number"] if plan_slug == slug else declared)
            anchor_action = next(c for c in candidates[anchor]
                                 if c["action_number"] == declared)
            joined_rows.append({
                "action_id": anchor_action["action_id"],
                "source_slug": slug,
                "action_number": declared,
                "action_reference_printed": candidate["action_reference_printed"],
                "action_flags": candidate["action_flags"],
                "action_text": candidate["action_text"],
                "action_text_clean": candidate["action_text_clean"],
                "lead": candidate["lead"],
                "support": candidate["support"],
                "output": candidate["output"],
                "original_deadline_raw": candidate["original_deadline_raw"],
                "original_deadline_label": candidate["original_deadline_label"],
                "source_page": candidate["source_page"],
                "source_ref": candidate["source_ref"],
                "reference_font": candidate["_reference_font"],
            })
            if (candidate["action_text_clean"] != anchor_action["action_text_clean"]
                    and _comparison_key(candidate["action_text"])
                    != _comparison_key(anchor_action["action_text"])):
                errors.append(_error_dict(
                    "JoinedRowTextMismatch",
                    "The anchored document prints different wording for an "
                    "action its anchor declares. Non-blocking: both texts are "
                    "kept, the anchor's identity is published.",
                    {"action_id": anchor_action["action_id"],
                     "source_slug": slug, "anchor_slug": anchor,
                     "action_number": declared,
                     "joined_text": _normalise_text(candidate.get("action_text")),
                     "anchor_text": _normalise_text(anchor_action.get("action_text"))}))
        candidates[slug] = keep
        annex_refs.setdefault(plan_side, set()).update(matched)
        anchored_plans.add(plan_side)

    actions = []
    for slug in order:
        actions.extend(candidates[slug])

    _assign_annex_membership(actions, joined_rows, records_by_slug, plan_meta,
                             anchored_plans, annex_refs, anchor_of, errors)
    reprints = _attach_reprints(legacy, actions, errors)

    printed_forms = {}
    for action in actions:
        printed_forms.setdefault(action["action_id"], set()).add(
            action["action_reference_printed"])
    for joined in joined_rows:
        printed_forms.setdefault(joined["action_id"], set()).add(
            joined["action_reference_printed"])
    for action in actions:
        action.pop("_reference_font", None)
    if extras is not None:
        extras["joined_rows"] = joined_rows
        extras["reprints"] = reprints
        extras["printed_forms"] = printed_forms
    return actions, errors


def _assign_annex_membership(actions, joined_rows, records_by_slug, plan_meta,
                             anchored_plans, annex_refs, anchor_of, errors):
    """Set `in_annex` / `in_annex_source` on every action (D2).

    Precedence: (1) the action's own document is an annex; (2) a Plan whose
    anchor is published, or that a published annex anchors to: membership in
    that annex, cross-checked against the marker font when one is declared;
    (3) a Plan with only a marker font: the marker; (4) anything else:
    empty, `not-applicable`."""
    joined_fonts = {}
    for joined in joined_rows:
        joined_fonts.setdefault(joined["source_slug"], {})[
            joined["action_number"]] = joined["reference_font"]

    by_plan = {}
    for action in actions:
        by_plan.setdefault(action["plan_slug"], []).append(action)

    for slug, rows in by_plan.items():
        meta = plan_meta.get(slug) or {}
        marker = _marker_font_of(records_by_slug[slug], meta)
        if is_annex_slug(slug) and slug not in anchored_plans:
            for action in rows:
                action["in_annex"], action["in_annex_source"] = True, "annex-document"
            continue
        if slug in anchored_plans:
            declared = annex_refs.get(slug, set())
            fonts = {}
            for action in rows:
                fonts[action["action_number"]] = action["_reference_font"]
            fonts.update(joined_fonts.get(slug, {}))
            for action in rows:
                action["in_annex"] = action["action_number"] in declared
                action["in_annex_source"] = "annex-document"
            if marker:
                for number, font in sorted(fonts.items()):
                    flagged = font == marker
                    in_anchor = number in declared
                    if flagged != in_anchor:
                        errors.append(_error_dict(
                            "AnnexMembershipDisagreement",
                            f"{number!r} in {slug!r}: the {marker!r} marker "
                            f"says {'in' if flagged else 'not in'} the annex, "
                            f"the anchor says {'in' if in_anchor else 'not in'}. "
                            f"Non-blocking: anchor membership decides.",
                            {"plan_slug": slug, "action_number": number,
                             "reference_font": font, "annex_marker_font": marker,
                             "in_anchor": in_anchor}))
            continue
        if marker:
            fonts = {action["_reference_font"] for action in rows}
            flagged = [a for a in rows if a["_reference_font"] == marker]
            if not flagged or len(flagged) == len(rows):
                errors.append(_error_dict(
                    "AnnexMarkerUnusable",
                    f"{slug!r} declares annex_marker_font {marker!r}, but it "
                    f"marks {'every' if flagged else 'no'} row "
                    f"(fonts seen: {sorted(fonts)}). in_annex left empty.",
                    {"plan_slug": slug, "annex_marker_font": marker,
                     "fonts_seen": sorted(fonts)}))
                for action in rows:
                    action["in_annex"], action["in_annex_source"] = None, "bold-marker"
                continue
            for action in rows:
                action["in_annex"] = action["_reference_font"] == marker
                action["in_annex_source"] = "bold-marker"
            continue
        for action in rows:
            action["in_annex"], action["in_annex_source"] = None, "not-applicable"


def _reprint_target(entry, targets, errors):
    """The unambiguous action an out-of-edition reprint belongs to.

    A reprint's reference year names its own edition. When more than one
    published action carries the same bare reference (for example a forward
    year printed in an earlier edition), prefer the action whose edition year
    equals the reference year; anything still ambiguous, or with no target,
    is logged rather than silently dropped."""
    if not targets:
        errors.append(_error_dict(
            "UnresolvedReprintTarget",
            "A legacy reprint states a date for a reference that matches no "
            "published action; no reprint recorded.",
            {"reprint_slug": entry["plan_slug"],
             "raw_reference": entry["number"],
             "source_page": entry["raw"].get("source_page")}))
        return None
    if len(targets) == 1:
        return targets[0]
    reference = parse_reference(entry["number"])
    if reference.year is not None:
        exact = [target for target in targets
                 if edition_year(target["plan_slug"]) == reference.year]
        if len(exact) == 1:
            return exact[0]
        candidates = exact or targets
    else:
        candidates = targets
    errors.append(_error_dict(
        "AmbiguousReprintTarget",
        "A legacy reprint matches more than one published action and its "
        "reference year does not name exactly one of them; no reprint recorded.",
        {"reprint_slug": entry["plan_slug"],
         "raw_reference": entry["number"],
         "source_page": entry["raw"].get("source_page"),
         "candidates": [target["action_id"] for target in candidates]}))
    return None


def _attach_reprints(legacy, actions, errors):
    """Attach each legacy reprint's stated due date to the action that
    declared the reference in its own edition.

    A reprint of `EL/24/3` in the 2025 annex is not a 2025 action, so it
    mints nothing. When it states a deadline that differs from the original
    one, the two are kept apart and the disagreement is logged as
    `DueDateDisagreement`. Nothing is silently resolved."""
    by_number = {}
    for action in actions:
        by_number.setdefault(action["action_number"], []).append(action)
    reprints = []
    for entry in legacy:
        target = _reprint_target(entry, by_number.get(entry["number"]) or [], errors)
        if target is None:
            continue
        timeline_raw, resolution = _row_deadline(entry["raw"], entry["columns"])
        parsed = resolution.parsed
        record = {
            "action_id": target["action_id"],
            "source_slug": entry["plan_slug"],
            "action_reference_printed": entry["printed"],
            "stated_due_raw": timeline_raw,
            "stated_due_label": resolution.label,
            "stated_due_start": parsed["start"] if parsed else None,
            "stated_due_end": parsed["end"] if parsed else None,
            "stated_due_precision": parsed["precision"] if parsed else None,
            "recurring": is_recurring(parsed),
            "source_page": entry["raw"].get("source_page"),
        }
        reprints.append(record)
        if parsed and (parsed["start"], parsed["end"]) != (
                target["original_deadline_start"], target["original_deadline_end"]):
            errors.append(_error_dict(
                "DueDateDisagreement",
                f"{target['action_id']!r} is due {target['original_deadline_label']!r} "
                f"in its own edition and {resolution.label!r} in the reprint in "
                f"{entry['plan_slug']!r}. Both are kept; neither is chosen.",
                {"action_id": target["action_id"],
                 "original_due": target["original_deadline_label"],
                 "stated_due": resolution.label,
                 "reprint_slug": entry["plan_slug"]}))
    return reprints


def _plans_of(record) -> list:
    """The plan slugs a report observes: `reports_on` is one slug or a list."""
    reports_on = record.get("reports_on")
    if not reports_on:
        return []
    return [reports_on] if isinstance(reports_on, str) else list(reports_on)


def _normalise_text(text) -> str:
    return " ".join(str(text or "").split())


def _comparison_key(text) -> str:
    """The shared wording-comparison key: NFKC, casefold, letters and digits.

    Punctuation, spacing and case are presentation differences; a change in
    letters or digits is a wording difference and stays a mismatch.
    """
    normalised = unicodedata.normalize("NFKC", str(text or "")).casefold()
    return "".join(char for char in normalised if char.isalnum())


_ATTACHED_SUB_RE = re.compile(r"^([A-Z]{2}/\d{2}/\d+)([A-Z])$")
_SEGMENT_SUB_RE = re.compile(r"^([A-Z]{2}/\d{2}/\d+)/([A-Z])$")


def _alternate_sub_action_spelling(number):
    """`EL/23/10B` <-> `EL/23/10/B`; None for anything that is not a coded
    sub-action."""
    text = str(number or "")
    match = _ATTACHED_SUB_RE.match(text)
    if match:
        return f"{match.group(1)}/{match.group(2)}"
    match = _SEGMENT_SUB_RE.match(text)
    if match:
        return f"{match.group(1)}{match.group(2)}"
    return None


def attribute_annex_observation(raw, plans, by_id):
    """`(action_id | None, error_type | None, detail)` for one annex observation.

    Attribution is by *declared reference within the report's listed plans* —
    never by the report's own plan, never to a neighbour. If several listed
    plans declare the reference, the one whose edition year equals the
    reference's code year wins, provided exactly one does.
    """
    number = raw.get("action_number")
    declaring = [plan for plan in plans if mint_action_id(plan, number) in by_id]
    if not declaring:
        # Annexes and plans spell a sub-action's letter two ways: attached
        # (`EL/23/10B`) or as its own segment (`EL/23/10/B`). Only after the
        # exact spelling misses, try the other one; never invent a new id.
        alternate = _alternate_sub_action_spelling(number)
        if alternate:
            declaring = [plan for plan in plans
                         if mint_action_id(plan, alternate) in by_id]
            if declaring:
                number = alternate
    if not declaring:
        return None, "UnattributableObservation", {"plans_searched": plans}
    if len(declaring) == 1:
        return mint_action_id(declaring[0], number), None, {}
    year = raw.get("reference_year")
    matching = [plan for plan in declaring if year is not None and edition_year(plan) == year]
    if len(matching) == 1:
        return mint_action_id(matching[0], number), None, {}
    return None, "AmbiguousAttribution", {"plans_declaring": declaring,
                                          "reference_year": year}


def build_observations(report_records, actions, printed_forms=None):
    """`(observations, errors)` — every report observation joined to an action.

    Two sources reach here, and both are joined through the report's explicit
    `reports_on` (one plan slug, or a list of them), never inferred from
    content or filename:

      * PDF reports (`extract_action_status`): ordinal numbers, joined to the
        single plan the report names. A report that lists several plans cannot
        resolve an ordinal — it exists in each — so it is `AmbiguousAttribution`.
      * Annex workbooks (`extract_annex_status`): printed references, attributed
        by `attribute_annex_observation`.

    Also emits the informational `DeadlineDivergedAtFirstReport` marker, and
    only for the *earliest* report that mentions an action: a plan baseline
    that already differs from the first thing anyone reported about it is the
    dataset's headline signal — the first reported deadline can be earlier or
    later than the plan's — not a fault.
    """
    by_id = {action["action_id"]: action for action in actions}
    observations = []
    errors = []

    earliest_by_action = {}
    for record in sorted(report_records, key=lambda r: r.get("as_of") or ""):
        plans = _plans_of(record)
        is_annex = record.get("report_format") == "annex-xlsx"
        for raw in record.get("observations") or []:
            number = raw.get("action_number")
            context = {"report_slug": record["doc_slug"],
                       "reports_on": record.get("reports_on"),
                       "action_number": number, "source_ref": raw.get("source_ref")}
            if is_annex:
                action_id, error_type, detail = attribute_annex_observation(
                    raw, plans, by_id)
                context.update(sheet=raw.get("sheet"), row=raw.get("row"),
                               raw_reference=raw.get("raw_reference"), **detail)
                message = (
                    f"Annex observation of {number!r} in report "
                    f"{record['doc_slug']!r} is declared by none of the plans "
                    f"it reports on ({plans}); excluded, never assigned to "
                    f"another plan." if error_type == "UnattributableObservation" else
                    f"Annex observation of {number!r} in report "
                    f"{record['doc_slug']!r} is declared by several listed plans "
                    f"({detail.get('plans_declaring')}) and the reference's code "
                    f"year does not single one out; excluded.")
            elif len(plans) == 1:
                action_id = mint_action_id(plans[0], number)
                error_type = None if action_id in by_id else "UnresolvedActionNumber"
                message = (f"Observation of action {number!r} in report "
                           f"{record['doc_slug']!r} matches no action in plan "
                           f"{plans[0]!r}; skipped, never guessed onto a neighbour.")
            else:
                action_id = None
                error_type = "AmbiguousAttribution" if plans else "UnresolvedActionNumber"
                message = (f"Ordinal observation {number!r} in report "
                           f"{record['doc_slug']!r} cannot be attributed: it "
                           f"reports on {plans or 'no plan'}, and an ordinal "
                           f"exists in each.")
            if error_type is not None:
                errors.append(_error_dict(error_type, message, context))
                continue
            action = by_id[action_id]
            if printed_forms is not None and is_annex and raw.get("raw_reference"):
                printed_forms.setdefault(action_id, set()).add(
                    " ".join(str(raw["raw_reference"]).split()))

            if is_annex:
                reported = _normalise_text(raw.get("action_text"))
                published = {_comparison_key(action.get("action_text")),
                             _comparison_key(action.get("action_text_clean"))}
                if reported and _comparison_key(reported) not in published:
                    errors.append(_error_dict(
                        "ActionTextMismatch",
                        f"The annex text for {number!r} differs from the text "
                        f"published by {action['plan_slug']!r}. Non-blocking: "
                        f"the observation still publishes; review before release.",
                        {"report_slug": record["doc_slug"], "action_id": action_id,
                         "action_number": number, "source_ref": raw.get("source_ref"),
                         "annex_text": reported,
                         "plan_text": _normalise_text(action.get("action_text_clean"))}))

            observations.append({
                "action_id": action_id,
                "report_slug": record["doc_slug"],
                "report_title": record.get("doc_title") or record["doc_slug"],
                "as_of": record.get("as_of"),
                "status": raw.get("status"),
                "reported_deadline_raw": raw.get("reported_deadline_raw") or "",
                "reported_deadline_start": raw.get("reported_deadline_start"),
                "reported_deadline_end": raw.get("reported_deadline_end"),
                "reported_deadline_precision": raw.get("reported_deadline_precision"),
                "progress_text": raw.get("progress_text") or "",
                "progress_text_clean": repair_text(raw.get("progress_text") or ""),
                "asi": raw.get("asi"),
                "source_page": raw.get("source_page"),
                "source_ref": raw.get("source_ref"),
            })

            if action_id in earliest_by_action:
                continue
            earliest_by_action[action_id] = record["doc_slug"]
            baseline = action["original_deadline_start"]
            reported_start = raw.get("reported_deadline_start")
            if baseline and reported_start and baseline != reported_start:
                errors.append(_error_dict(
                    "DeadlineDivergedAtFirstReport",
                    f"The plan's original deadline ({baseline}) differs from "
                    f"the earliest reported deadline ({reported_start}). "
                    f"Informational — a finding, not a fault.",
                    {"action_id": action_id, "report_slug": record["doc_slug"],
                     "original_deadline_start": baseline,
                     "reported_deadline_start": reported_start}))

    return observations, errors


def _repo_root() -> Path:
    root = Path(__file__).resolve()
    while not (root / ".git").exists():
        if root == root.parent:
            raise RuntimeError("Could not find the repository root")
        root = root.parent
    return root


def _plan_meta(documents) -> dict:
    return {doc["doc_slug"]: {"doc_title": doc.get("title"),
                              "source_url": doc.get("url"),
                              "public_body_id": doc.get("public_body_id"),
                              "action_anchor": doc.get("action_anchor"),
                              "annex_marker_font": doc.get("annex_marker_font")}
            for doc in documents}


def build_metadata(actions, observations, joined_rows, extract_actions_bytes) -> dict:
    """The output's `metadata`. `extract_actions_sha256` is the hash of the
    exact extract_actions output this run resolved: build_action_files
    refuses to run against any other."""
    return {"step": STEP_NAME,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "action_count": len(actions),
            "observation_count": len(observations),
            "joined_row_count": len(joined_rows),
            "extract_actions_sha256": hashlib.sha256(extract_actions_bytes).hexdigest()}


def apply_id_variants(actions, printed_forms):
    """Set `id_variants` on every action: every distinct printed spelling of
    its reference seen across the corpus when more than one appears, else
    empty. The canonical `action_number` and `action_reference_printed` stay
    as they are."""
    for action in actions:
        forms = printed_forms.get(action["action_id"]) or set()
        forms = forms | {action["action_reference_printed"]}
        action["id_variants"] = sorted(forms) if len(forms) > 1 else []


def main():
    parser = argparse.ArgumentParser(
        description="Mint stable action ids, resolve each action's original "
                    "deadline, and join every report observation to an action")
    parser.add_argument("--input", required=True,
                        help="Path to document_pipeline extract_actions/output.json")
    parser.add_argument("--output", default=None, help="Path to write output.json")
    parser.add_argument("--force", action="store_true",
                        help="Accepted for runner compatibility; this step is "
                             "a whole-corpus recomputation and always rebuilds")
    parser.add_argument("--verbose", action="store_true", help="Print progress")
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    write_json(step_dir / "errors.json", [])

    input_path = Path(args.input).resolve()
    plan_records = read_json(input_path).get("results", [])

    # extract_action_status is a sibling *of the input path* — the input is a
    # document_pipeline step output, so its parents[1] is that pipeline's
    # steps/ directory (see the pipeline's README on cross-pipeline wiring).
    document_steps = input_path.parents[1]
    status_path = document_steps / "extract_action_status" / "output.json"
    if not status_path.exists():
        sys.exit(f"Missing {status_path} — run document_pipeline first")
    report_records = read_json(status_path).get("results", [])

    # Annex-derived observations (extract_annex_status) join through the same
    # path; the step is required, so a pipeline run that skipped it is loud.
    annex_path = document_steps / "extract_annex_status" / "output.json"
    if not annex_path.exists():
        sys.exit(f"Missing {annex_path} — run document_pipeline first")
    report_records = report_records + read_json(annex_path).get("results", [])

    sys.path.insert(0, str(_repo_root() / "pipelines" / "document_pipeline"))
    from documents import load_documents
    documents = load_documents()

    extras = {}
    actions, action_errors = build_actions(plan_records, _plan_meta(documents), extras)
    observations, observation_errors = build_observations(
        report_records, actions, extras["printed_forms"])

    # Suppress text differences the owner already reviewed, keyed to the
    # exact texts; validate the curated entries against the whole corpus so a
    # stale, duplicate or malformed entry is process-fatal.
    all_step_errors = action_errors + observation_errors
    current_identities = {
        (key[0], key[1], key[2])
        for error in all_step_errors
        if (key := mismatch_key(error)) is not None
    }
    reviews = load_text_reviews(
        TEXT_REVIEWS_PATH, {action["action_id"] for action in actions},
        current_identities=current_identities)
    action_errors = filter_text_mismatches(action_errors, reviews)
    observation_errors = filter_text_mismatches(observation_errors, reviews)
    apply_id_variants(actions, extras["printed_forms"])

    append_errors(step_dir, action_errors + observation_errors)
    write_json(output_path, {
        "metadata": build_metadata(actions, observations, extras["joined_rows"],
                                   input_path.read_bytes()),
        "actions": actions,
        "observations": observations,
        "joined_rows": extras["joined_rows"],
        "reprints": extras["reprints"],
    })
    write_status(step_dir, len(actions))
    print(f"Resolved {len(actions)} action(s) and {len(observations)} "
          f"observation(s) to {output_path}")


if __name__ == "__main__":
    main()
