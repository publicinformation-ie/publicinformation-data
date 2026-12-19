#!/usr/bin/env python3
"""Publish the Public Body Actions dataset from actions_pipeline output.

Three tables: what each plan committed to, what each progress report later
said about it, and how actions relate to one another.

This script is also where the dataset's validation invariants live, because it
is the first place the three tables are assembled together — and it is the main
defence against a silent mis-parse of a 50-page annex. A failed invariant
aborts publication outright; it never writes a partial dataset. The
expectations it checks against are *declared data*, read from documents.yml,
not constants: hard-coding "91 actions" or "58/28/5" here would make the check
unmaintainable the moment a second body is added, and would silently stop
applying if the corpus changed.

Deliberately not derived: no lineage_id (consumers traverse the link table),
and no slippage column. `actions` carries the original deadline, each
observation carries the reported one, both normalised through the same parser,
so slippage is one subtraction away without the dataset baking in a judgement
about what counts as a slip.

Usage: uv run python scripts/transform_public_body_actions.py
"""
import csv
import json
import os
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "pipelines" / "document_pipeline"))
sys.path.insert(0, str(REPO_ROOT / "pipelines" / "actions_pipeline"))
sys.path.insert(0, str(REPO_ROOT / "src"))

from src.lib.body_refs import BASE_URI, slugify
from src.lib.dataset_publish import render_csv, render_jsonld, stamp_if_changed
from src.lib.public_links import absolutize_readme
from src.lib.action_dataset import (
    ACTION_FIELDS,
    ACTIONS_CSV,
    BOOLEAN_FIELDS,
    DATASET_VERSION,
    JSONLD,
    LATEST_DIR,
    LIST_FIELDS,
    LIST_SEPARATOR,
    MILESTONE_FIELDS,
    MILESTONES_CSV,
    OBSERVATION_FIELDS,
    OBSERVATIONS_CSV,
    OUTPUT_DIR,
    RELATIONSHIP_FIELDS,
    RELATIONSHIPS_CSV,
    STATED_FIELDS,
    TTL_PATH,
    _cell,
    _rows,
    attach_placement,
    build_action_rows,
    build_observation_rows,
    build_milestone_rows,
    build_relationship_rows,
    due_object,
)
from src.lib.date_parse import PRECISIONS

RESOLVED_PATH = "pipelines/actions_pipeline/steps/resolve_action_identity/output.json"
RELATIONSHIPS_PATH = "pipelines/actions_pipeline/steps/extract_relationships/output.json"
MILESTONES_PATH = "pipelines/actions_pipeline/steps/extract_milestones/output.json"
STATED_PATH = "pipelines/actions_pipeline/steps/extract_stated_deadlines/output.json"
RESOLVE_ERRORS_PATH = "pipelines/actions_pipeline/steps/resolve_action_identity/errors.json"
# Placement of each own row in its bundle section (build_action_files), and the
# loose files that the document pipeline published (checked as a release rule).
ACTION_FILES_GLOB = "pipelines/document_pipeline/steps/build_action_files/*/actions.json"
PUBLISHED_ACTION_FILES_GLOB = "public/documents/*/actions.json"
PUBLISHED_REGISTER_GLOB = "public/documents/*/action-register.json"
FIND_PUBLIC_BODIES_PATH = "pipelines/foi_pipeline/steps/find_public_bodies/output.json"
STATUS_VOCABULARY_PATH = "public/vocabularies/action-status.csv"
RELATIONSHIP_VOCABULARY_PATH = "public/vocabularies/action-relationship.csv"

PUBLIC_DIR = REPO_ROOT / "public"

CONFIDENCES = ("stated", "interpreted")
OPEN_ENDED_PRECISIONS = ("annual", "ongoing")
DATED_PRECISIONS = ("day", "month", "quarter", "year", "range")


class InvariantViolation(Exception):
    """One or more §12 invariants failed. Nothing is written."""


# --------------------------------------------------------------------------
# Row building
# --------------------------------------------------------------------------


def due_date_disagreements(errors: list) -> list:
    """One line per `DueDateDisagreement` of the identity step, for the release
    output. The dataset keeps the original date; a person decides which is right."""
    return [f"{e['error_message']} ({(e.get('context') or {}).get('action_id', '')})"
            for e in errors if e.get("error_type") == "DueDateDisagreement"]


def check_action_files(actions: list, action_files: dict) -> list:
    """Every difference between the release and the published `actions.json` files.

    Every row must name an action in the release, so a bundle never links to an
    action the dataset lacks. For an own row, `text`, `in_annex`, `in_annex_source`,
    `chapter_slug`, `section_slug`, `sector`, `original_due` and `recurring` must
    equal the release. A joined row is only checked for existence: it shows the
    Plan's own wording of another document's action.
    """
    by_id = {a["action_id"]: a for a in actions}
    violations = []
    for doc_slug, content in sorted(action_files.items()):
        for row in content.get("actions", []):
            action = by_id.get(row["action_id"])
            if action is None:
                violations.append(
                    f"{doc_slug}/actions.json: {row['action_id']} is not an action "
                    f"in the release (orphan)")
                continue
            if row["action_id"].split("#")[0] != doc_slug:
                continue
            expected = {
                "text": action.get("action_text_clean"),
                "in_annex": action.get("in_annex"),
                "in_annex_source": action.get("in_annex_source"),
                "chapter_slug": action.get("chapter_slug"),
                "section_slug": action.get("section_slug"),
                "sector": action.get("sector"),
                "original_due": due_object(action),
                "recurring": bool(action.get("recurring")),
            }
            for field, value in expected.items():
                actual = row.get(field)
                if field == "recurring":
                    actual = bool(actual)
                if actual != value:
                    violations.append(
                        f"{doc_slug}/actions.json: {row['action_id']} {field} is "
                        f"{actual!r} but the release has {value!r}")
    return violations


def load_action_files(pattern: str) -> dict:
    """doc_slug -> parsed `actions.json`, for every file that matches `pattern`."""
    found = {}
    for path in sorted(Path(".").glob(pattern)):
        content = json.loads(path.read_text(encoding="utf-8"))
        found[content["doc_slug"]] = content
    return found


def build_action_rows(actions):
    return _rows(actions, ACTION_FIELDS)


def build_observation_rows(observations):
    return _rows(observations, OBSERVATION_FIELDS)


def build_relationship_rows(relationships):
    return _rows(relationships, RELATIONSHIP_FIELDS)


def build_milestone_rows(milestones):
    return _rows(milestones, MILESTONE_FIELDS)


def merge_stated_deadlines(observations: list[dict], stated: list[dict]) -> list[dict]:
    """Join stated deadlines onto observations by (action_id, report_slug).

    Returns new dicts; stated-deadline fields are None when no match exists.
    Raises ValueError on a duplicate stated key or a stated record with no
    matching observation (fail closed, never silently drop).
    """
    index = {}
    for record in stated:
        key = (record["action_id"], record["report_slug"])
        if key in index:
            raise ValueError(
                f"duplicate stated-deadline key {key[0]!r}/{key[1]!r}")
        index[key] = record

    observation_keys = {(o["action_id"], o["report_slug"]) for o in observations}
    unmatched = [key for key in index if key not in observation_keys]
    if unmatched:
        examples = ", ".join(f"{a!r}/{r!r}" for a, r in sorted(unmatched)[:5])
        raise ValueError(
            f"{len(unmatched)} stated-deadline record(s) have no matching observation: {examples}")

    merged = []
    for observation in observations:
        row = dict(observation)
        match = index.get((observation["action_id"], observation["report_slug"]))
        for field in STATED_FIELDS:
            row[field] = match.get(field) if match else None
        merged.append(row)
    return merged


# --------------------------------------------------------------------------
# Invariants (spec §12)
# --------------------------------------------------------------------------


def check_invariants(actions, observations, relationships, expectations,
                     status_terms, relationship_terms, *, milestones=None) -> list:
    """Every violation, as a human-readable string. Empty means publishable.

    Returns all violations rather than raising on the first: a release that
    fails two checks should show both, so one run of the pipeline tells a human
    everything that is wrong.
    """
    violations = []
    action_ids = {action["action_id"] for action in actions}

    # 1. Action count, where the plan declares one.
    counts = {}
    for action in actions:
        counts[action["plan_slug"]] = counts.get(action["plan_slug"], 0) + 1
    for slug, expectation in expectations.items():
        expected = expectation.get("expected_action_count")
        if expected is None:
            continue
        actual = counts.get(slug, 0)
        if actual != expected:
            violations.append(
                f"{slug}: expected_action_count is {expected} but {actual} "
                f"action(s) were extracted")

    # 2. Published split, where the report declares one.
    tallies = {}
    for observation in observations:
        report = tallies.setdefault(observation["report_slug"], {})
        report[observation["status"]] = report.get(observation["status"], 0) + 1
    for slug, expectation in expectations.items():
        expected = expectation.get("expected_status_counts")
        if expected is None:
            continue
        actual = tallies.get(slug, {})
        if actual != expected:
            violations.append(
                f"StatusCountMismatch {slug}: the report publishes {expected} "
                f"but {actual} was extracted")

    # 3. Referential integrity.
    for observation in observations:
        if observation["action_id"] not in action_ids:
            violations.append(
                f"observation {observation['action_id']}/"
                f"{observation['report_slug']}: action_id resolves to no action")
    for edge in relationships:
        if edge["from_action_id"] not in action_ids:
            violations.append(
                f"relationship from_action_id {edge['from_action_id']} "
                f"resolves to no action")
        if edge["to_action_id"] is not None and edge["to_action_id"] not in action_ids:
            violations.append(
                f"relationship to_action_id {edge['to_action_id']} is non-null "
                f"but resolves to no action")

    # 4. Vocabulary closure.
    for observation in observations:
        if observation["status"] not in status_terms:
            violations.append(
                f"status {observation['status']!r} is not in the action-status "
                f"vocabulary")
    for edge in relationships:
        if edge["relationship"] not in relationship_terms:
            violations.append(
                f"relationship {edge['relationship']!r} is not in the "
                f"action-relationship vocabulary")

    # 5. Observation uniqueness.
    seen = set()
    for observation in observations:
        key = (observation["action_id"], observation["report_slug"])
        if key in seen:
            violations.append(
                f"observation {key} is not unique on (action_id, report_slug)")
        seen.add(key)

    # 6. Deadline comparability — both sides drawn from the same enumeration.
    for action in actions:
        precision = action["original_deadline_precision"]
        if precision is not None and precision not in PRECISIONS:
            violations.append(
                f"{action['action_id']}: original_deadline_precision "
                f"{precision!r} is outside {PRECISIONS}")
        # A null precision is allowed where the plan prints no parseable
        # deadline (D10); invariant 7 ties it to a null confidence.
        elif precision in OPEN_ENDED_PRECISIONS:
            if (action["original_deadline_start"] is not None
                    or action["original_deadline_end"] is not None):
                violations.append(
                    f"{action['action_id']}: open-ended precision "
                    f"{precision!r} must not have deadline bounds")
        elif precision in DATED_PRECISIONS:
            if action["original_deadline_start"] is None:
                violations.append(
                    f"{action['action_id']}: dated precision {precision!r} "
                    f"must have a start")
    for observation in observations:
        precision = observation["reported_deadline_precision"]
        # A null precision with a non-empty raw is allowed: an annex timeline
        # that does not parse strictly as a quarter and year keeps its printed
        # text and nulls the structured fields (as D10 does for plan labels),
        # but the structured fields must then all be null together.
        if precision is None and (
                observation["reported_deadline_start"] is not None
                or observation["reported_deadline_end"] is not None):
            violations.append(
                f"observation {observation['action_id']}/"
                f"{observation['report_slug']}: reported_deadline_precision "
                f"is null but a reported deadline bound is set")
        if precision is not None and precision not in PRECISIONS:
            violations.append(
                f"observation {observation['action_id']}/"
                f"{observation['report_slug']}: reported_deadline_precision "
                f"{precision!r} is outside {PRECISIONS}")

    # 7. Confidence closure — null if and only if there is no parsed deadline.
    for action in actions:
        confidence = action["original_deadline_confidence"]
        if confidence is not None and confidence not in CONFIDENCES:
            violations.append(
                f"{action['action_id']}: original_deadline_confidence "
                f"{confidence!r} is outside {CONFIDENCES}")
        has_precision = action["original_deadline_precision"] is not None
        if has_precision != (confidence is not None):
            violations.append(
                f"{action['action_id']}: original_deadline_confidence must be "
                f"null if and only if original_deadline_precision is null "
                f"(confidence={confidence!r}, precision="
                f"{action['original_deadline_precision']!r})")

    # 8. An action's deadline label is a non-empty single-line string, or null
    #    where the plan prints no deadline (D10).
    for action in actions:
        label = action.get("original_deadline_label")
        if label is not None and (not label or "\n" in label):
            violations.append(
                f"{action['action_id']}: original_deadline_label must be a "
                f"non-empty single-line string or null (got {label!r})")

    # 9. Clean action text is present whenever the raw text is.
    for action in actions:
        if action.get("action_text") and not action.get("action_text_clean"):
            violations.append(
                f"{action['action_id']}: action_text_clean is empty but "
                f"action_text is not")

    # 10. Milestones: each belongs to a published action, ids and ordinals are
    #     unique, and a date is present if and only if a precision is.
    seen_ids = set()
    for milestone in milestones or []:
        mid = milestone["milestone_id"]
        if milestone["action_id"] not in action_ids:
            violations.append(
                f"milestone {mid}: action_id resolves to no action")
        if mid in seen_ids:
            violations.append(f"milestone {mid} is not unique")
        seen_ids.add(mid)
        precision = milestone.get("due_precision") or None
        if precision is not None and precision not in ("quarter", "year"):
            violations.append(
                f"milestone {mid}: due_precision {precision!r} is outside "
                f"('quarter', 'year')")
        if (precision is None) != (not milestone.get("due_start")):
            violations.append(
                f"milestone {mid}: due_start must be set if and only if "
                f"due_precision is set")

    # 11. Stated deadlines: only on the latest observation per action, at most
    #     one, and only when the quote is a verbatim substring of the update.
    dated_precisions = ("day", "month", "quarter", "year", "range")
    stated_by_action = {}
    latest_as_of = {}
    for observation in observations:
        action_id = observation["action_id"]
        as_of = observation.get("as_of")
        if as_of is not None:
            current = latest_as_of.get(action_id)
            if current is None or as_of > current:
                latest_as_of[action_id] = as_of

        precision = observation.get("stated_deadline_precision")
        start = observation.get("stated_deadline_start")
        end = observation.get("stated_deadline_end")
        quote = observation.get("stated_deadline_quote")
        has_any = any(value is not None for value in (precision, start, end, quote))

        if precision is None:
            if has_any:
                violations.append(
                    f"observation {action_id}/{observation.get('report_slug')}: "
                    f"stated_deadline_precision is null but another stated_deadline "
                    f"field is set")
            continue

        if precision not in dated_precisions:
            violations.append(
                f"observation {action_id}/{observation.get('report_slug')}: "
                f"stated_deadline_precision {precision!r} is outside {dated_precisions}")
            continue
        if start is None or end is None:
            violations.append(
                f"observation {action_id}/{observation.get('report_slug')}: "
                f"stated_deadline with precision {precision!r} must have both bounds")
            continue
        if start > end:
            violations.append(
                f"observation {action_id}/{observation.get('report_slug')}: "
                f"stated_deadline_start {start!r} is after stated_deadline_end {end!r}")
            continue
        if not quote or not str(quote).strip():
            violations.append(
                f"observation {action_id}/{observation.get('report_slug')}: "
                f"stated_deadline_quote must be non-empty when a stated deadline is present")
            continue
        haystack = observation.get("progress_text_clean") or observation.get("progress_text") or ""
        norm_quote = " ".join(str(quote).split())
        norm_haystack = " ".join(str(haystack).split())
        if norm_quote not in norm_haystack:
            violations.append(
                f"observation {action_id}/{observation.get('report_slug')}: "
                f"stated_deadline_quote is not a verbatim substring of the update text")
            continue

        stated_by_action.setdefault(action_id, []).append(observation)

    for action_id, rows in stated_by_action.items():
        if len(rows) > 1:
            violations.append(
                f"{action_id}: stated deadline appears on more than one observation")
            continue
        observation = rows[0]
        if observation.get("as_of") != latest_as_of.get(action_id):
            violations.append(
                f"{action_id}: stated deadline must be on the latest observation")

    return violations


# --------------------------------------------------------------------------
# JSON-LD
# --------------------------------------------------------------------------


def action_uri(action) -> str:
    """A path-safe URI. `action_id` contains a `#`, which is a fragment
    delimiter in a URI, so the identifier is re-expressed as a path here and
    the raw key is published alongside it as `action_id`."""
    return f"{BASE_URI}/action/{action['plan_slug']}/{action['action_number']}"


def transform_to_jsonld(actions, observations, relationships,
                        body_slug_lookup=None, milestones=None) -> dict:
    body_slug_lookup = body_slug_lookup or {}
    uris = {action["action_id"]: action_uri(action) for action in actions}
    graph = []

    for action in actions:
        node = {"@id": uris[action["action_id"]], "@type": "act:Action"}
        slug = body_slug_lookup.get(action["public_body_id"])
        node["public_body"] = f"{BASE_URI}/body/{slug}" if slug else None
        node.update({field: (list(action.get(field) or [])
                             if field in LIST_FIELDS else action.get(field))
                     for field in ACTION_FIELDS})
        graph.append(node)

    for observation in observations:
        action_id = observation["action_id"]
        node = {"@id": f"{uris[action_id]}/observation/{observation['report_slug']}",
                "@type": "act:ActionStatusObservation",
                "action": uris[action_id]}
        node.update({field: observation.get(field) for field in OBSERVATION_FIELDS})
        graph.append(node)

    for index, edge in enumerate(relationships):
        node = {"@id": f"{BASE_URI}/action-relationship/{index + 1}",
                "@type": "act:ActionRelationship",
                "from_action": uris[edge["from_action_id"]]}
        node.update({field: edge.get(field) for field in RELATIONSHIP_FIELDS})
        graph.append(node)

    for milestone in milestones or []:
        node = {"@id": f"{uris[milestone['action_id']]}/milestone/{milestone['ordinal']}",
                "@type": "act:ActionMilestone",
                "action": uris[milestone["action_id"]]}
        node.update({field: milestone.get(field) for field in MILESTONE_FIELDS})
        graph.append(node)

    return {
        "@context": {
            "@vocab": "https://schema.org/",
            "act": f"{BASE_URI}/ns/action#",
            "dct": "http://purl.org/dc/terms/",
            "public_body": {"@id": "act:publicBody", "@type": "@id"},
            "action": {"@id": "act:action", "@type": "@id"},
            "from_action": {"@id": "act:fromAction", "@type": "@id"},
        },
        "@graph": graph,
    }


# --------------------------------------------------------------------------
# Publication
# --------------------------------------------------------------------------


def copy_to_latest():
    """Copy the versioned directory to latest/ as a build-time snapshot.

    Not a symlink: Static hosts and various git checkout paths don't
    reliably serve or preserve them. This also sweeps the committed
    csv-metadata.json and README.md into latest/ alongside the payloads.
    Data links in the copied README are made absolute so they resolve on
    GitHub, where the data files are LFS pointers.
    """
    shutil.copytree(OUTPUT_DIR, LATEST_DIR, dirs_exist_ok=True)
    absolutize_readme(Path(LATEST_DIR) / "README.md", PUBLIC_DIR)


def check_register_against_release(register_path, *, actions, observations,
                                   relationships, register_inputs) -> list:
    """The published action-register.json must equal a fresh rebuild from the
    finished release; otherwise the run fails before writing anything."""
    from steps.build_series_files.builders import build_register, render_json
    label = "action-register.json"
    if not register_inputs:
        return [f"{label}: register rebuild inputs were not provided"]
    try:
        rebuilt = build_register(
            actions=actions, observations=observations,
            relationships=relationships, **register_inputs)
    except Exception as err:  # noqa: BLE001 - surface the build failure as an invariant
        return [f"{label}: rebuild from the finished release failed: {err}"]
    expected = render_json(rebuilt)
    path = Path(register_path)
    if not path.is_file():
        return [f"{label}: published file {path} does not exist"]
    if path.read_bytes() != expected:
        return [f"{label}: {path} differs from the register rebuilt from the "
                f"finished release"]
    return []


def publish_all(actions, observations, relationships, expectations,
                status_terms, relationship_terms, body_slug_lookup=None,
                output_dir=Path(OUTPUT_DIR), ttl_path=Path(TTL_PATH),
                *, milestones=None, action_files=None,
                published_action_files=None, register_path=None,
                register_inputs=None) -> bool:
    """Assert every invariant, then write. Returns True if content changed.

    `action_files` places each own row in its bundle section (build_action_files
    output). `published_action_files` are the loose `actions.json` files under
    `public/documents/`; they default to `action_files`. Each must agree with
    the release, and one orphan aborts the run."""
    actions = attach_placement(actions, action_files or {})
    violations = check_invariants(actions, observations, relationships,
                                  expectations, status_terms, relationship_terms,
                                  milestones=milestones)
    violations += check_action_files(
        actions, published_action_files if published_action_files is not None
        else (action_files or {}))
    if register_path is not None:
        violations += check_register_against_release(
            register_path, actions=actions, observations=observations,
            relationships=relationships, register_inputs=register_inputs)
    if violations:
        raise InvariantViolation(
            f"{len(violations)} validation invariant(s) failed; nothing "
            f"written:\n  - " + "\n  - ".join(violations))

    output_dir = Path(output_dir)
    paths = {
        output_dir / ACTIONS_CSV: render_csv(ACTION_FIELDS,
                                             build_action_rows(actions)),
        output_dir / OBSERVATIONS_CSV: render_csv(OBSERVATION_FIELDS,
                                                  build_observation_rows(observations)),
        output_dir / RELATIONSHIPS_CSV: render_csv(RELATIONSHIP_FIELDS,
                                                   build_relationship_rows(relationships)),
        output_dir / MILESTONES_CSV: render_csv(MILESTONE_FIELDS,
                                                build_milestone_rows(milestones or [])),
        output_dir / JSONLD: render_jsonld(
            transform_to_jsonld(actions, observations, relationships,
                                body_slug_lookup, milestones)),
    }
    # One call covering every payload: stamp_if_changed takes a list, so the
    # three CSVs and the JSON-LD share a single change-detection decision and
    # a single dct:modified stamp.
    return stamp_if_changed(Path(ttl_path), list(paths), paths)


# --------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------


def load_expectations() -> dict:
    """doc_slug -> the count expectations that document declares."""
    from documents import load_documents
    return {doc["doc_slug"]: {
        "expected_action_count": doc.get("expected_action_count"),
        "expected_status_counts": doc.get("expected_status_counts"),
    } for doc in load_documents()}


def load_vocabulary(path) -> set:
    with open(path, newline="", encoding="utf-8") as f:
        return {row["notation"] for row in csv.DictReader(f)}


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    with open(RESOLVED_PATH) as f:
        resolved = json.load(f)
    with open(RELATIONSHIPS_PATH) as f:
        relationships = json.load(f)["relationships"]
    with open(MILESTONES_PATH) as f:
        milestones = json.load(f)["milestones"]
    with open(STATED_PATH) as f:
        stated = json.load(f)
    with open(FIND_PUBLIC_BODIES_PATH) as f:
        public_bodies = json.load(f)["public_bodies"]

    actions = resolved["actions"]
    try:
        with open(RESOLVE_ERRORS_PATH) as f:
            for line in due_date_disagreements(json.load(f)):
                print(f"Release check, due date disagreement: {line}")
    except FileNotFoundError:
        pass
    observations = merge_stated_deadlines(resolved["observations"],
                                          stated["stated_deadlines"])
    body_slug_lookup = {b["public_body_id"]: slugify(b["name"])
                        for b in public_bodies}

    from documents import load_documents
    from relationships import (
        RELATIONSHIPS_PATH as CURATED_RELATIONSHIPS_PATH, load_relationship_file)
    from steps.extract_relationships.process import candidate_pairs
    from steps.build_series_files.builders import render_json
    from steps.build_series_files.process import load_report_texts
    from steps.publish_bundles.process import CONTRACT_VERSION
    from src.lib.action_dataset import DATASET_VERSION

    documents = load_documents()
    action_files = load_action_files(ACTION_FILES_GLOB)
    published_action_files = load_action_files(PUBLISHED_ACTION_FILES_GLOB)
    register_paths = sorted(Path(".").glob(PUBLISHED_REGISTER_GLOB))
    if len(register_paths) != 1:
        raise InvariantViolation(
            f"expected exactly one published action-register.json matching "
            f"{PUBLISHED_REGISTER_GLOB}, found {len(register_paths)}; nothing written")
    register_path = register_paths[0]
    newest_doc = register_path.parent.name
    reviews = load_relationship_file(
        CURATED_RELATIONSHIPS_PATH, {a["action_id"] for a in resolved["actions"]},
        candidates=candidate_pairs(observations),
    )["reviewed_without_successor"]
    register_inputs = {
        "documents": documents,
        "newest_doc": newest_doc,
        "contract_version": CONTRACT_VERSION,
        "dataset_version": DATASET_VERSION,
        "plan_action_files": action_files,
        "reviewed_without_successor": reviews,
        "report_texts": load_report_texts(REPO_ROOT, documents),
        "stated_records": stated["stated_deadlines"],
        "reprints": resolved.get("reprints") or [],
    }

    changed = publish_all(
        actions, observations, relationships,
        load_expectations(),
        load_vocabulary(STATUS_VOCABULARY_PATH),
        load_vocabulary(RELATIONSHIP_VOCABULARY_PATH),
        body_slug_lookup=body_slug_lookup, milestones=milestones,
        action_files=action_files,
        published_action_files=published_action_files,
        register_path=register_path, register_inputs=register_inputs)

    stated_count = sum(1 for o in observations if o.get("stated_deadline_precision"))
    summary = (f"{len(actions)} action(s), {len(observations)} observation(s), "
               f"{len(relationships)} relationship(s), "
               f"{len(milestones)} milestone(s), "
               f"{stated_count} stated deadline(s)")
    if changed:
        copy_to_latest()
        print(f"Published {summary} (content changed, dct:modified updated)")
    else:
        print(f"Published {summary} (no content change, dct:modified untouched)")


if __name__ == "__main__":
    main()
    from scripts.build_status import refresh_status

    refresh_status()
