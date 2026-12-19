"""Loader for action_relationships.yml — the hand-curated link table.

Validated strictly and loudly, the way documents.yml is, and for the same
reason: it is a hand-authored input that asserts published facts about how two
commitments relate. A malformed entry here would publish a claim the source
documents never made.

Renumbering can only ever arrive this way, because no document in the corpus
states it machine-readably. The schema and validation exist from day one so
that recording a renumbering later is a data addition, not a migration.

The same file carries `reviewed_without_successor`: curated records that an
open action was reviewed and has no successor, and `reviewed_candidates`:
dispositions for logged relationship candidates, keyed to action and report.
`load_relationship_file()` validates all three lists; `load_relationships()`
keeps returning just the edges.
"""
import datetime
import re
from pathlib import Path

import yaml

RELATIONSHIPS_PATH = Path(__file__).parent / "action_relationships.yml"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# notation -> family. Only lineage edges are valid for reconstructing an
# action's history across plan editions; `complements` does not imply
# continuity, and publishing the family as data is what stops each consumer
# deciding that for themselves and silently splicing two unrelated commitments
# into one timeline.
VOCABULARY = {
    "renumbered_as": "lineage",
    "supersedes": "lineage",
    "split_into": "lineage",
    "merged_into": "lineage",
    "carried_forward_to": "lineage",
    "complements": "reference",
    "references": "reference",
    "shares_reference_with": "reference",
    "reported_under": "reference",
    "part_of": "structure",
}

DISPOSITIONS = ("curated_edge", "no_successor", "dismissed")


class InvalidRelationshipFile(ValueError):
    """A malformed curated relationship file. Process-fatal."""


def _split_action_id(action_id: str):
    plan_slug, _, number = str(action_id).partition("#")
    return plan_slug, (number or None)


def _iso_date(value, where: str) -> str:
    if isinstance(value, datetime.datetime):
        raise InvalidRelationshipFile(
            f"{where} has reviewed_on {value!r}; must be an ISO date YYYY-MM-DD")
    if isinstance(value, datetime.date):
        text = value.isoformat()
    elif isinstance(value, str) and DATE_RE.match(value):
        text = value
    else:
        raise InvalidRelationshipFile(
            f"{where} has reviewed_on {value!r}; must be an ISO date YYYY-MM-DD")
    try:
        datetime.date.fromisoformat(text)
    except ValueError as err:
        raise InvalidRelationshipFile(
            f"{where} has reviewed_on {value!r}; must be an ISO date YYYY-MM-DD") from err
    return text


def _read_raw(path):
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise InvalidRelationshipFile(f"{path} is not valid YAML: {e}") from e
    if not isinstance(raw, dict):
        raise InvalidRelationshipFile(f"{path} must be a mapping")
    return raw


def _parse_edges(path, raw, known_action_ids) -> tuple:
    entries = raw.get("relationships")
    if entries is None:
        entries = []
    if not isinstance(entries, list):
        raise InvalidRelationshipFile(f"{path} 'relationships' must be a list")

    edges = []
    late = []
    seen = set()
    for index, entry in enumerate(entries):
        where = f"{path} entry {index}"
        if not isinstance(entry, dict):
            raise InvalidRelationshipFile(f"{where} is not a mapping")

        source = entry.get("from")
        if not source:
            raise InvalidRelationshipFile(f"{where} is missing 'from'")
        if source not in known_action_ids:
            raise InvalidRelationshipFile(
                f"{where} has from {source!r}, which resolves to no action")

        term = entry.get("relationship")
        if term not in VOCABULARY:
            raise InvalidRelationshipFile(
                f"{where} has relationship {term!r}; must be one of "
                f"{sorted(VOCABULARY)}")

        external = bool(entry.get("external"))
        target = entry.get("to")
        if external:
            if target:
                raise InvalidRelationshipFile(
                    f"{where} is marked external but also sets 'to' {target!r}")
            hint = entry.get("to_plan_hint")
            if not hint:
                raise InvalidRelationshipFile(
                    f"{where} is external and must set 'to_plan_hint'")
            number = entry.get("to_action_number")
            number = None if number is None else str(number)
            target_id = None
        else:
            if not target:
                raise InvalidRelationshipFile(
                    f"{where} must set 'to', or set external: true")
            if target == source:
                raise InvalidRelationshipFile(f"{where} is a self edge on {source!r}")
            if target not in known_action_ids:
                raise InvalidRelationshipFile(
                    f"{where} has to {target!r}, which resolves to no action; "
                    f"mark it external: true if the target plan is outside the corpus")
            target_id = target
            hint, number = _split_action_id(target)

        triple = (source, target_id, entry.get("to_plan_hint"),
                  None if target_id else str(entry.get("to_action_number")), term)
        if triple in seen:
            raise InvalidRelationshipFile(
                f"{where} is a duplicate (from, to, relationship) triple")
        seen.add(triple)

        evidence = entry.get("evidence")
        if not evidence:
            raise InvalidRelationshipFile(
                f"{where} is missing 'evidence'; a curated claim must say what "
                f"it is based on")

        edge = {
            "from_action_id": source,
            "to_action_id": target_id,
            "to_plan_hint": hint,
            "to_action_number": number,
            "relationship": term,
            "family": VOCABULARY[term],
            "method": "curated",
            "asserted_in": entry.get("asserted_in") or path.name,
            "evidence": str(evidence),
        }
        edges.append(edge)
        # An optional reviewed_on marks a newer curated edge that must be
        # emitted after the auto-extracted redirect edges, so already-published
        # positional relationship ids never move. Legacy entries without it
        # keep their original place before the redirects.
        reviewed_on = entry.get("reviewed_on")
        if reviewed_on is not None:
            late.append((_iso_date(reviewed_on, where), index, edge))

    late_edges = [edge for _, _, edge in sorted(late, key=lambda item: (item[0], item[1]))]
    return edges, late_edges


def _parse_reviews(path, raw, known_action_ids, edges) -> list:
    entries = raw.get("reviewed_without_successor")
    if entries is None:
        entries = []
    if not isinstance(entries, list):
        raise InvalidRelationshipFile(
            f"{path} 'reviewed_without_successor' must be a list")
    successor_ids = {e["from_action_id"] for e in edges
                     if e.get("family") == "lineage" and e.get("to_action_id")}
    allowed = {"action_id", "reviewed_on", "evidence"}
    required = allowed
    out = []
    seen = set()
    for index, entry in enumerate(entries):
        where = f"{path} reviewed_without_successor[{index}]"
        if not isinstance(entry, dict):
            raise InvalidRelationshipFile(f"{where} is not a mapping")
        unknown = sorted(set(entry) - allowed)
        missing = sorted(required - set(entry))
        if unknown or missing:
            raise InvalidRelationshipFile(
                f"{where} has unknown key(s) {unknown} and missing key(s) {missing}; "
                f"allowed: {sorted(allowed)}")
        action_id = entry["action_id"]
        if not isinstance(action_id, str) or not action_id.strip():
            raise InvalidRelationshipFile(
                f"{where} has action_id {action_id!r}; must be a non-empty string")
        action_id = action_id.strip()
        if action_id not in known_action_ids:
            raise InvalidRelationshipFile(
                f"{where} has action_id {action_id!r}, which resolves to no action")
        if action_id in seen:
            raise InvalidRelationshipFile(
                f"{where} repeats action_id {action_id!r}")
        seen.add(action_id)
        if action_id in successor_ids:
            raise InvalidRelationshipFile(
                f"{where} marks {action_id!r} reviewed without a successor, but that "
                f"action has a successor lineage edge")
        reviewed_on = _iso_date(entry["reviewed_on"], where)
        evidence = entry["evidence"]
        if not isinstance(evidence, str) or not evidence.strip():
            raise InvalidRelationshipFile(
                f"{where} has evidence {evidence!r}; must be a non-empty string")
        out.append({"action_id": action_id, "reviewed_on": reviewed_on,
                    "evidence": evidence.strip()})
    return out


def _parse_reviewed_candidates(path, raw, known_action_ids, edges, reviews,
                               candidate_pairs) -> list:
    entries = raw.get("reviewed_candidates")
    if entries is None:
        entries = []
    if not isinstance(entries, list):
        raise InvalidRelationshipFile(
            f"{path} 'reviewed_candidates' must be a list")
    candidate_pairs = set(candidate_pairs or ())
    lineage_actions = set()
    for edge in edges:
        if edge.get("family") != "lineage":
            continue
        if edge.get("from_action_id"):
            lineage_actions.add(edge["from_action_id"])
        if edge.get("to_action_id"):
            lineage_actions.add(edge["to_action_id"])
    reviewed_actions = {review["action_id"] for review in reviews}
    allowed = {"action_id", "report_slug", "disposition", "reason", "reviewed_on"}
    required = allowed
    out = []
    seen = set()
    for index, entry in enumerate(entries):
        where = f"{path} reviewed_candidates[{index}]"
        if not isinstance(entry, dict):
            raise InvalidRelationshipFile(f"{where} is not a mapping")
        unknown = sorted(set(entry) - allowed)
        missing = sorted(required - set(entry))
        if unknown or missing:
            raise InvalidRelationshipFile(
                f"{where} has unknown key(s) {unknown} and missing key(s) {missing}; "
                f"allowed: {sorted(allowed)}")
        action_id = entry["action_id"]
        if not isinstance(action_id, str) or not action_id.strip():
            raise InvalidRelationshipFile(
                f"{where} has action_id {action_id!r}; must be a non-empty string")
        action_id = action_id.strip()
        if action_id not in known_action_ids:
            raise InvalidRelationshipFile(
                f"{where} has action_id {action_id!r}, which resolves to no action")
        report_slug = entry["report_slug"]
        if not isinstance(report_slug, str) or not report_slug.strip():
            raise InvalidRelationshipFile(
                f"{where} has report_slug {report_slug!r}; must be a non-empty string")
        report_slug = report_slug.strip()
        key = (action_id, report_slug)
        if key in seen:
            raise InvalidRelationshipFile(
                f"{where} repeats candidate ({action_id!r}, {report_slug!r})")
        seen.add(key)
        if key not in candidate_pairs:
            raise InvalidRelationshipFile(
                f"{where} has report_slug {report_slug!r}, which is unknown or "
                f"produced no candidate for action {action_id!r}; stale entry")
        disposition = entry["disposition"]
        if disposition not in DISPOSITIONS:
            raise InvalidRelationshipFile(
                f"{where} has disposition {disposition!r}; must be one of "
                f"{sorted(DISPOSITIONS)}")
        if disposition == "curated_edge" and action_id not in lineage_actions:
            raise InvalidRelationshipFile(
                f"{where} has disposition 'curated_edge' for {action_id!r}, but "
                f"the file has no lineage edge from or to that action")
        if disposition == "no_successor" and action_id not in reviewed_actions:
            raise InvalidRelationshipFile(
                f"{where} has disposition 'no_successor' for {action_id!r}, but "
                f"the file has no reviewed_without_successor entry for that action")
        reason = entry["reason"]
        if not isinstance(reason, str) or not reason.strip():
            raise InvalidRelationshipFile(
                f"{where} has reason {reason!r}; must be a non-empty string")
        reviewed_on = _iso_date(entry["reviewed_on"], where)
        out.append({"action_id": action_id, "report_slug": report_slug,
                    "disposition": disposition, "reason": reason.strip(),
                    "reviewed_on": reviewed_on})
    return out


def load_relationship_file(path, known_action_ids, *, candidates=None) -> dict:
    """Load and strictly validate all three curated lists.

    Returns `{"relationships": [...], "late_relationships": [...],
    "reviewed_without_successor": [...], "reviewed_candidates": [...]}`.
    `late_relationships` are the curated edges marked with `reviewed_on`
    (ordered by review date, then file order), which `extract_relationships`
    emits after the redirect edges. `path` may be None or a missing file — an
    absent curated file is valid and means no curated edges or review records.
    `candidates` is the set of `(action_id, report_slug)` pairs that currently
    yield a `RelationshipCandidate`; a disposition for any other pair is stale
    and fatal.
    """
    if path is None:
        return {"relationships": [], "late_relationships": [],
                "reviewed_without_successor": [], "reviewed_candidates": []}
    path = Path(path)
    if not path.exists():
        return {"relationships": [], "late_relationships": [],
                "reviewed_without_successor": [], "reviewed_candidates": []}
    raw = _read_raw(path)
    allowed = {"relationships", "reviewed_without_successor", "reviewed_candidates"}
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise InvalidRelationshipFile(
            f"{path} has unknown top-level key(s) {unknown}; allowed: {sorted(allowed)}")
    edges, late_edges = _parse_edges(path, raw, known_action_ids)
    reviews = _parse_reviews(path, raw, known_action_ids, edges)
    reviewed_candidates = _parse_reviewed_candidates(
        path, raw, known_action_ids, edges, reviews, candidates)
    return {"relationships": edges, "late_relationships": late_edges,
            "reviewed_without_successor": reviews,
            "reviewed_candidates": reviewed_candidates}


def load_relationships(path, known_action_ids) -> list:
    """Parse and validate the curated edge list into published edge records.

    Review records are validated by `load_relationship_file` (used by the
    actions pipeline's extract step and the register builder); this wrapper
    keeps the edge-only API callers and tests already use.
    """
    if path is None:
        return []
    path = Path(path)
    if not path.exists():
        return []
    raw = _read_raw(path)
    edges, _ = _parse_edges(path, raw, known_action_ids)
    return edges


def load_reviewed_without_successor(path, known_action_ids, *, candidates=None) -> list:
    """The curated `reviewed_without_successor` records, fully validated."""
    return load_relationship_file(
        path, known_action_ids, candidates=candidates)["reviewed_without_successor"]
