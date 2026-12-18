import csv
import io
import json

import pytest

import transform_public_body_actions as transform

PLAN = "smp-2022-2025"


def action(number=1, **overrides):
    record = {"action_id": f"{PLAN}#{number}", "public_body_id": 1213,
              "plan_slug": PLAN, "plan_title": "SMP 2022-2025",
              "source_url": "https://example.ie/plan.pdf", "action_number": str(number),
              "action_reference_printed": str(number), "action_flags": [],
              "action_text": "Do a thing", "original_deadline_raw": "Q4 2024",
              "original_deadline_start": "2024-10-01",
              "original_deadline_end": "2024-12-31",
              "original_deadline_precision": "quarter",
              "original_deadline_confidence": "stated",
              "original_timeline_raw": "Q4 2024", "lead": "DoT", "support": "NTA",
              "output": "", "source_page": 9, "source_ref": "p009-t01-r01",
              "action_text_clean": "Do a thing",
              "original_deadline_label": "Q4 2024",
              "original_deadline_milestones": []}
    record.update(overrides)
    return record


def observation(number=1, report="year-one", **overrides):
    record = {"action_id": f"{PLAN}#{number}", "report_slug": report,
              "report_title": "Year One", "as_of": "2023-10-20",
              "status": "Delayed", "reported_deadline_raw": "Q4 2025",
              "reported_deadline_start": "2025-10-01",
              "reported_deadline_end": "2025-12-31",
              "reported_deadline_precision": "quarter",
              "progress_text": "Underway", "asi": "Improve",
              "source_page": 12, "source_ref": "p012-t01-r01",
              "progress_text_clean": "Underway"}
    record.update(overrides)
    return record


def relationship(**overrides):
    record = {"from_action_id": f"{PLAN}#1", "to_action_id": None,
              "to_plan_hint": "CAP", "to_action_number": "233",
              "relationship": "complements", "family": "reference",
              "method": "extracted", "asserted_in": PLAN,
              "evidence": "(Complements CAP action 233)"}
    record.update(overrides)
    return record


VOCABULARIES = {"status": {"Complete", "OnSchedule", "Delayed", "Ongoing", "Modified"},
                "relationship": {"complements", "references", "supersedes",
                                 "renumbered_as", "split_into", "merged_into",
                                 "carried_forward_to"}}


def check(actions, observations, relationships, expectations=None):
    return transform.check_invariants(
        actions, observations, relationships, expectations or {},
        VOCABULARIES["status"], VOCABULARIES["relationship"])


# --- invariant 1: action count ---------------------------------------------

def test_a_declared_action_count_must_match():
    violations = check([action(1)], [], [],
                       {PLAN: {"expected_action_count": 2}})
    assert any("expected_action_count" in v for v in violations)


def test_a_matching_action_count_passes():
    assert check([action(1)], [], [], {PLAN: {"expected_action_count": 1}}) == []


def test_a_plan_declaring_no_expected_count_is_not_checked():
    assert check([action(1)], [], [], {PLAN: {}}) == []


# --- invariant 2: published split -------------------------------------------

def test_a_declared_status_split_must_match():
    violations = check(
        [action(1), action(2)],
        [observation(1, status="Complete"), observation(2, status="Complete")],
        [], {"year-one": {"expected_status_counts": {"Complete": 1, "Delayed": 1}}})
    assert any("StatusCountMismatch" in v for v in violations)


def test_a_matching_status_split_passes():
    assert check(
        [action(1), action(2)],
        [observation(1, status="Complete"), observation(2, status="Delayed")],
        [], {"year-one": {"expected_status_counts": {"Complete": 1, "Delayed": 1}}}
    ) == []


# --- invariant 3: referential integrity -------------------------------------

def test_an_observation_referencing_no_action_is_a_violation():
    violations = check([action(1)], [observation(99)], [])
    assert any("action_id" in v for v in violations)


def test_a_relationship_source_referencing_no_action_is_a_violation():
    violations = check([action(1)], [], [relationship(from_action_id=f"{PLAN}#99")])
    assert any("from_action_id" in v for v in violations)


def test_a_non_null_relationship_target_must_resolve():
    violations = check([action(1)], [], [relationship(to_action_id=f"{PLAN}#99")])
    assert any("to_action_id" in v for v in violations)


def test_a_null_relationship_target_is_not_a_violation():
    assert check([action(1)], [], [relationship(to_action_id=None)]) == []


# --- invariant 4: vocabulary closure ----------------------------------------

def test_a_status_outside_the_vocabulary_is_a_violation():
    violations = check([action(1)], [observation(1, status="Nearly")], [])
    assert any("vocabulary" in v.lower() for v in violations)


def test_a_relationship_term_outside_the_vocabulary_is_a_violation():
    violations = check([action(1)], [], [relationship(relationship="sort_of")])
    assert any("vocabulary" in v.lower() for v in violations)


# --- invariant 5: observation uniqueness ------------------------------------

def test_a_duplicate_action_and_report_pair_is_a_violation():
    violations = check([action(1)], [observation(1), observation(1)], [])
    assert any("unique" in v.lower() for v in violations)


def test_the_same_action_observed_by_two_reports_is_fine():
    assert check([action(1)],
                 [observation(1, report="year-one"),
                  observation(1, report="year-two")], []) == []


# --- invariant 6: deadline comparability ------------------------------------

def test_a_precision_outside_the_shared_enumeration_is_a_violation():
    violations = check([action(1, original_deadline_precision="epoch")], [], [])
    assert any("precision" in v.lower() for v in violations)


# --- invariant 7: confidence closure ----------------------------------------

def test_an_unknown_confidence_value_is_a_violation():
    violations = check([action(1, original_deadline_confidence="guessed")], [], [])
    assert any("confidence" in v.lower() for v in violations)


def test_a_confidence_without_a_precision_is_a_violation():
    violations = check([action(1, original_deadline_start=None,
                               original_deadline_end=None,
                               original_deadline_precision=None,
                               original_deadline_confidence="stated")], [], [])
    assert any("confidence" in v.lower() for v in violations)


def test_a_deadline_without_a_confidence_is_a_violation():
    violations = check([action(1, original_deadline_confidence=None)], [], [])
    assert any("confidence" in v.lower() for v in violations)


def test_a_null_precision_with_a_null_confidence_is_allowed_where_no_deadline_is_printed():
    violations = check([action(1, original_deadline_start=None,
                               original_deadline_end=None,
                               original_deadline_precision=None,
                               original_deadline_confidence=None)], [], [])
    assert violations == []


# --- new columns and open-ended deadlines ---------------------------------

def test_a_null_original_precision_with_a_confidence_is_a_violation():
    violations = check([action(original_deadline_precision=None)], [], [])
    assert any("original_deadline_confidence must be null" in v for v in violations)


def test_an_open_ended_precision_must_not_have_bounds():
    violations = check([action(
        original_deadline_precision="ongoing",
        original_deadline_start=None, original_deadline_end=None,
        original_deadline_confidence="stated")], [], [])
    assert violations == []


def test_an_open_ended_precision_with_a_bound_is_a_violation():
    violations = check([action(original_deadline_precision="annual")], [], [])
    assert any("must not have" in v for v in violations)


def test_a_dated_precision_must_have_a_start():
    violations = check([action(
        original_deadline_precision="year",
        original_deadline_start=None, original_deadline_confidence="stated")], [], [])
    assert any("must have a start" in v for v in violations)


def test_confidence_is_null_exactly_when_precision_is_null():
    violations = check([action(
        original_deadline_precision=None,
        original_deadline_start=None,
        original_deadline_confidence="stated")], [], [])
    assert any("confidence" in v for v in violations)


def test_an_empty_label_is_a_violation():
    violations = check([action(original_deadline_label="")], [], [])
    assert any("original_deadline_label" in v for v in violations)


def test_a_null_label_is_allowed_where_the_plan_prints_no_deadline():
    assert not any("original_deadline_label" in v for v in
                   check([action(original_deadline_label=None)], [], []))


def test_a_multiline_label_is_a_violation():
    violations = check([action(original_deadline_label="Q4\n2024")], [], [])
    assert any("original_deadline_label" in v for v in violations)


def test_empty_clean_action_text_is_a_violation():
    violations = check([action(action_text_clean="")], [], [])
    assert any("action_text_clean" in v for v in violations)


def test_a_reported_raw_without_a_precision_is_allowed_when_unparsed():
    violations = check([action(1)], [observation(
        1, reported_deadline_precision=None, reported_deadline_start=None,
        reported_deadline_end=None)], [])
    assert not any("reported_deadline" in v for v in violations)


def test_a_reported_bound_without_a_precision_is_a_violation():
    violations = check([action(1)], [observation(
        1, reported_deadline_precision=None, reported_deadline_start="2024-01-01",
        reported_deadline_end=None)], [])
    assert any("reported_deadline_precision is null" in v for v in violations)


def test_an_empty_reported_raw_may_have_a_null_precision():
    assert check([action(1)], [observation(
        1, reported_deadline_raw="", reported_deadline_precision=None,
        reported_deadline_start=None, reported_deadline_end=None)], []) == []


def test_the_new_columns_are_appended_in_order():
    assert transform.ACTION_FIELDS[-11:-6] == [
        "action_text_clean", "original_deadline_label",
        "original_deadline_milestones",
        "action_reference_printed", "action_flags"]
    assert transform.OBSERVATION_FIELDS[-5] == "progress_text_clean"
    assert transform.OBSERVATION_FIELDS[-4:] == transform.STATED_FIELDS


# --- publication ------------------------------------------------------------

def test_a_violation_aborts_publication_and_writes_nothing(tmp_path, monkeypatch):
    written = []
    monkeypatch.setattr(transform, "stamp_if_changed",
                        lambda *a, **k: written.append(a) or True)
    with pytest.raises(transform.InvariantViolation):
        transform.publish_all([action(1)], [observation(99)], [],
                              {}, VOCABULARIES["status"],
                              VOCABULARIES["relationship"],
                              output_dir=tmp_path, ttl_path=tmp_path / "d.ttl")
    assert written == []
    assert list(tmp_path.iterdir()) == []


def test_csv_rows_carry_every_declared_field_in_order():
    rows = transform.build_action_rows([action(1)])
    assert list(rows[0]) == transform.ACTION_FIELDS
    rows = transform.build_observation_rows([observation(1)])
    assert list(rows[0]) == transform.OBSERVATION_FIELDS
    rows = transform.build_relationship_rows([relationship()])
    assert list(rows[0]) == transform.RELATIONSHIP_FIELDS


def test_a_null_is_rendered_as_an_empty_csv_cell_not_the_string_none():
    payload = transform.render_csv(
        transform.RELATIONSHIP_FIELDS,
        transform.build_relationship_rows([relationship(to_action_id=None)]))
    row = next(csv.DictReader(io.StringIO(payload.decode("utf-8"))))
    assert row["to_action_id"] == ""


def test_the_jsonld_graph_types_every_record():
    data = transform.transform_to_jsonld([action(1)], [observation(1)],
                                         [relationship()])
    assert {node["@type"] for node in data["@graph"]} == {
        "act:Action", "act:ActionStatusObservation", "act:ActionRelationship"}
    assert "act" in data["@context"]


def test_an_action_uri_is_path_safe_and_carries_no_hash():
    data = transform.transform_to_jsonld([action(48)], [], [])
    assert data["@graph"][0]["@id"].endswith(f"/action/{PLAN}/48")
    assert "#" not in data["@graph"][0]["@id"]


def test_an_observation_links_to_its_actions_uri():
    data = transform.transform_to_jsonld([action(1)], [observation(1)], [])
    action_node = next(n for n in data["@graph"] if n["@type"] == "act:Action")
    obs_node = next(n for n in data["@graph"]
                    if n["@type"] == "act:ActionStatusObservation")
    assert obs_node["action"] == action_node["@id"]


def test_output_lands_in_both_the_versioned_and_latest_directories():
    assert transform.OUTPUT_DIR == "public/v3.4.0/public-body-actions"
    assert transform.LATEST_DIR == "public/latest/public-body-actions"


def test_stamp_if_changed_is_called_once_with_every_payload_path(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(transform, "stamp_if_changed",
                        lambda ttl, paths, generated: calls.append(paths) or False)
    ttl = tmp_path / "d.ttl"
    transform.publish_all([action(1)], [observation(1)], [relationship()],
                          {}, VOCABULARIES["status"], VOCABULARIES["relationship"],
                          output_dir=tmp_path, ttl_path=ttl)
    assert len(calls) == 1
    assert {p.name for p in calls[0]} == {
        "actions.csv", "action-status-observations.csv",
        "action-relationships.csv", "action-milestones.csv",
        "public-body-actions.jsonld"}


# --- coded action references -------------------------------------------------

CAP = "climate-action-plan-2023-annex-of-actions"


def coded(number, **overrides):
    record = action(number, **overrides)
    record.update(action_id=f"{CAP}#{number}", plan_slug=CAP)
    return record


def test_a_coded_action_uri_keeps_the_slashes_of_its_reference():
    data = transform.transform_to_jsonld([coded("EL/23/6/A")], [], [])
    assert data["@graph"][0]["@id"].endswith(f"/action/{CAP}/EL/23/6/A")
    assert "#" not in data["@graph"][0]["@id"]


def test_an_attached_letter_reference_is_kept_as_printed_in_the_uri():
    data = transform.transform_to_jsonld([coded("EL/23/10A")], [], [])
    assert data["@graph"][0]["@id"].endswith(f"/action/{CAP}/EL/23/10A")


def test_action_flags_are_a_semicolon_separated_csv_cell():
    rows = transform.build_action_rows([
        coded("EL/23/6", action_reference_printed="EL/23/6**",
              action_flags=["non_reportable", "duplicate"]),
        coded("EL/23/7")])
    assert rows[0]["action_flags"] == "non_reportable;duplicate"
    assert rows[0]["action_reference_printed"] == "EL/23/6**"
    assert rows[1]["action_flags"] == ""


def test_action_flags_are_a_list_in_jsonld():
    data = transform.transform_to_jsonld(
        [coded("EL/23/6", action_flags=["taskforce"]), coded("EL/23/7")], [], [])
    assert data["@graph"][0]["action_flags"] == ["taskforce"]
    assert data["@graph"][1]["action_flags"] == []


def test_a_structure_edge_is_publishable_when_the_term_is_in_the_vocabulary():
    edge = relationship(from_action_id=f"{CAP}#EL/23/6/A",
                        to_action_id=f"{CAP}#EL/23/6", relationship="part_of",
                        family="structure")
    terms = VOCABULARIES["relationship"] | {"part_of"}
    assert transform.check_invariants(
        [coded("EL/23/6"), coded("EL/23/6/A")], [], [edge], {},
        VOCABULARIES["status"], terms) == []


# --- milestones ---------------------------------------------------------------


def milestone(ordinal=1, action_id=None, **overrides):
    action_id = action_id or action(1)["action_id"]
    record = {"milestone_id": f"{action_id}/m{ordinal}", "action_id": action_id,
              "ordinal": ordinal, "due_label": "Q1 2029",
              "due_start": "2029-01-01", "due_end": "2029-03-31",
              "due_precision": "quarter", "milestone_text": "Convene."}
    record.update(overrides)
    return record


def check_milestones(milestones):
    return transform.check_invariants(
        [action(1)], [], [], {}, VOCABULARIES["status"],
        VOCABULARIES["relationship"], milestones=milestones)


def test_valid_milestones_pass():
    assert check_milestones([milestone(1), milestone(2)]) == []


def test_a_milestone_referencing_no_action_is_a_violation():
    assert any("resolves to no action" in v
               for v in check_milestones([milestone(1, action_id="nope#1")]))


def test_a_duplicate_milestone_id_is_a_violation():
    assert any("not unique" in v for v in check_milestones([milestone(1), milestone(1)]))


def test_a_date_without_a_precision_is_a_violation():
    assert check_milestones([milestone(1, due_precision="")])


def test_an_undated_milestone_with_empty_fields_is_fine():
    undated = milestone(1, due_label="", due_start="", due_end="", due_precision="")
    assert check_milestones([undated]) == []


def test_milestone_rows_render_none_as_empty_and_keep_field_order():
    rows = transform.build_milestone_rows([milestone(1, due_start=None)])
    assert list(rows[0]) == transform.MILESTONE_FIELDS
    assert rows[0]["due_start"] == ""


def test_the_jsonld_carries_milestones_linked_to_their_action():
    data = transform.transform_to_jsonld([action(1)], [], [], milestones=[milestone(1)])
    nodes = [n for n in data["@graph"] if n["@type"] == "act:ActionMilestone"]
    assert len(nodes) == 1 and nodes[0]["action"].endswith("/1")
    assert nodes[0]["milestone_id"].endswith("/m1")


def test_existing_positional_callers_still_work_without_milestones():
    assert check([action(1)], [], []) == []

# --- stated deadlines (v3.3.0) -----------------------------------------------

def test_a_stated_deadline_requires_a_precision_and_ordered_bounds():
    for overrides in ({"stated_deadline_start": "2026-04-01"},
                      {"stated_deadline_end": "2026-06-30"},
                      {"stated_deadline_precision": "quarter"},
                      {"stated_deadline_precision": "quarter",
                       "stated_deadline_start": "2026-06-30",
                       "stated_deadline_end": "2026-04-01",
                       "stated_deadline_quote": "by Q2 2026"}):
        violations = check([action(1)], [observation(1, **overrides)], [])
        assert any("stated_deadline" in v for v in violations)


def test_a_stated_deadline_quote_must_come_from_the_update_text():
    bad = observation(1, stated_deadline_precision="quarter",
                      stated_deadline_start="2026-04-01",
                      stated_deadline_end="2026-06-30",
                      stated_deadline_quote="not in the text")
    assert any("stated_deadline_quote" in v for v in check([action(1)], [bad], []))


def test_a_stated_deadline_appears_on_at_most_one_observation_per_action():
    first = observation(1, stated_deadline_precision="year",
                        stated_deadline_start="2026-01-01",
                        stated_deadline_end="2026-12-31",
                        stated_deadline_quote="Underway")
    second = observation(1, report="year-two", stated_deadline_precision="year",
                         stated_deadline_start="2027-01-01",
                         stated_deadline_end="2027-12-31",
                         stated_deadline_quote="Underway")
    assert any("more than one observation" in v
               for v in check([action(1)], [first, second], []))


def test_a_stated_deadline_must_be_on_the_latest_observation():
    older = observation(1, as_of="2025-01-01", stated_deadline_precision="year",
                        stated_deadline_start="2026-01-01",
                        stated_deadline_end="2026-12-31",
                        stated_deadline_quote="Underway")
    newer = observation(1, report="year-two", as_of="2026-01-01")
    assert any("latest observation" in v
               for v in check([action(1)], [older, newer], []))


def test_stated_deadline_columns_are_appended_to_the_observation_csv():
    rows = transform.build_observation_rows([
        observation(1, stated_deadline_precision="quarter",
                    stated_deadline_start="2026-04-01",
                    stated_deadline_end="2026-06-30",
                    stated_deadline_quote="Underway")])
    assert list(rows[0])[-4:] == transform.STATED_FIELDS
    assert rows[0]["stated_deadline_quote"] == "Underway"


def test_merge_stated_deadlines_joins_on_action_and_report():
    merged = transform.merge_stated_deadlines(
        [observation(1), observation(2)],
        [{"action_id": f"{PLAN}#1", "report_slug": "year-one",
          "stated_deadline_precision": "year", "stated_deadline_start": "2026-01-01",
          "stated_deadline_end": "2026-12-31", "stated_deadline_quote": "Underway"}])
    assert merged[0]["stated_deadline_precision"] == "year"
    assert merged[1]["stated_deadline_start"] is None


def test_merge_stated_deadlines_rejects_an_unmatched_stated_record():
    with pytest.raises(ValueError, match="no matching observation"):
        transform.merge_stated_deadlines(
            [observation(1)],
            [{"action_id": f"{PLAN}#99", "report_slug": "year-one",
              "stated_deadline_precision": "year", "stated_deadline_start": "2026-01-01",
              "stated_deadline_end": "2026-12-31", "stated_deadline_quote": "Underway"}])


def test_merge_stated_deadlines_rejects_duplicate_stated_keys():
    record = {"action_id": f"{PLAN}#1", "report_slug": "year-one",
              "stated_deadline_precision": "year", "stated_deadline_start": "2026-01-01",
              "stated_deadline_end": "2026-12-31", "stated_deadline_quote": "Underway"}
    with pytest.raises(ValueError, match="duplicate stated-deadline key"):
        transform.merge_stated_deadlines([observation(1)], [record, dict(record)])


# --- dataset 3.4.0: annex membership, placement, sector, recurring ------------

NEW_FIELDS = ["in_annex", "in_annex_source", "chapter_slug", "section_slug",
              "sector", "recurring"]


def test_the_action_table_ends_with_the_six_new_columns():
    assert transform.ACTION_FIELDS[-6:] == NEW_FIELDS


def test_booleans_render_as_true_and_false_and_null_as_empty():
    rows = transform.build_action_rows([
        action(1, in_annex=True, recurring=False, sector="transport",
               in_annex_source="annex-document", chapter_slug="c", section_slug="s"),
        action(2, in_annex=None, recurring=None)])
    assert rows[0]["in_annex"] == "true" and rows[0]["recurring"] == "false"
    assert rows[1]["in_annex"] == "" and rows[1]["recurring"] == ""
    assert rows[0]["sector"] == "transport"
    assert rows[1]["chapter_slug"] == ""


def test_the_csv_text_of_a_boolean_is_never_python_text():
    text = transform.render_csv(transform.ACTION_FIELDS,
                                transform.build_action_rows([action(1, in_annex=True)]))
    text = text.decode("utf-8") if isinstance(text, bytes) else text
    assert "True" not in text and "False" not in text


def test_jsonld_keeps_booleans_as_booleans():
    data = transform.transform_to_jsonld(
        [action(1, in_annex=True, recurring=False)], [], [])
    node = data["@graph"][0]
    assert node["in_annex"] is True and node["recurring"] is False


def test_the_dataset_directory_is_3_4_0():
    assert transform.OUTPUT_DIR == "public/v3.4.0/public-body-actions"


def actions_file(slug, *rows):
    return {"doc_slug": slug, "actions": [dict(r) for r in rows]}


def file_row(number, **overrides):
    row = {"action_id": f"{PLAN}#{number}", "text": "Do a thing",
           "in_annex": None, "in_annex_source": None, "chapter_slug": "ch",
           "section_slug": "sec", "sector": None,
           "original_due": {"start": "2024-10-01", "end": "2024-12-31",
                            "precision": "quarter"},
           "recurring": False}
    row.update(overrides)
    return row


def test_placement_comes_from_the_own_rows_of_the_action_files():
    files = {PLAN: actions_file(PLAN, file_row(1, chapter_slug="chapter-6", section_slug="overview"))}
    placed = transform.attach_placement([action(1), action(2)], files)
    assert (placed[0]["chapter_slug"], placed[0]["section_slug"]) == ("chapter-6", "overview")
    assert (placed[1]["chapter_slug"], placed[1]["section_slug"]) == (None, None)


def test_a_joined_row_never_places_the_annex_action():
    annex = "smp-annex"
    files = {PLAN: actions_file(PLAN, file_row(1, action_id=f"{annex}#1",
                                               chapter_slug="plan-chapter"))}
    placed = transform.attach_placement([action(1, plan_slug=annex, action_id=f"{annex}#1")],
                                        files)
    assert placed[0]["chapter_slug"] is None


def test_attach_placement_does_not_change_its_input():
    files = {PLAN: actions_file(PLAN, file_row(1))}
    source = [action(1)]
    transform.attach_placement(source, files)
    assert "chapter_slug" not in source[0]


def release(actions, files):
    return transform.check_action_files(transform.attach_placement(actions, files), files)


def test_a_matching_action_file_passes_the_release_check():
    files = {PLAN: actions_file(PLAN, file_row(1, text="Do a thing"))}
    assert release([action(1)], files) == []


def test_an_action_file_row_with_no_release_action_is_an_orphan():
    files = {PLAN: actions_file(PLAN, file_row(1), file_row(7))}
    violations = release([action(1)], files)
    assert len(violations) == 1 and "smp-2022-2025#7" in violations[0]


def test_an_own_row_that_differs_from_the_release_is_reported_per_field():
    files = {PLAN: actions_file(PLAN, file_row(
        1, text="Other text", in_annex=True, sector="transport", recurring=True,
        original_due=None))}
    violations = release([action(1, in_annex=False, sector="energy")], files)
    text = " ".join(violations)
    for field in ("text", "in_annex", "sector", "recurring", "original_due"):
        assert field in text, field


def test_a_joined_row_is_only_checked_for_existence():
    annex = "smp-annex"
    row = file_row(1, action_id=f"{annex}#1", text="The Plan's own wording",
                   chapter_slug="plan-chapter")
    files = {PLAN: actions_file(PLAN, row)}
    annex_action = action(1, plan_slug=annex, action_id=f"{annex}#1")
    assert release([annex_action], files) == []
    assert release([action(1)], files) != []


def test_an_orphan_aborts_publication_and_writes_nothing(tmp_path):
    files = {PLAN: actions_file(PLAN, file_row(9))}
    with pytest.raises(transform.InvariantViolation, match="smp-2022-2025#9"):
        transform.publish_all([action(1)], [], [], {}, VOCABULARIES["status"],
                              VOCABULARIES["relationship"], output_dir=tmp_path / "out",
                              ttl_path=tmp_path / "d.ttl", action_files=files)
    assert not (tmp_path / "out").exists()


def test_publish_all_writes_the_placed_slugs(tmp_path, monkeypatch):
    files = {PLAN: actions_file(PLAN, file_row(1, chapter_slug="chapter-6"))}
    ttl = tmp_path / "d.ttl"
    ttl.write_text('dct:modified "2020-01-01"^^xsd:date ;\n')
    transform.publish_all([action(1)], [], [], {}, VOCABULARIES["status"],
                          VOCABULARIES["relationship"], output_dir=tmp_path,
                          ttl_path=ttl, action_files=files)
    rows = list(csv.DictReader((tmp_path / "actions.csv").open(encoding="utf-8")))
    assert rows[0]["chapter_slug"] == "chapter-6"


def test_the_due_date_disagreements_are_listed_for_the_release_check():
    errors = [{"error_type": "DueDateDisagreement",
               "error_message": "EL/24/3 original Q3 2024, stated Q2 2024",
               "context": {"action_id": "cap#EL/24/3"}},
              {"error_type": "OutOfEditionReference", "error_message": "x", "context": {}}]
    lines = transform.due_date_disagreements(errors)
    assert len(lines) == 1 and "EL/24/3" in lines[0]


def test_jsonld_carries_the_new_membership_placement_sector_and_recurring_fields():
    data = transform.transform_to_jsonld([action(
        1, in_annex=True, in_annex_source="annex-document", chapter_slug="chapter-6",
        section_slug="overview", sector="transport", recurring=True)], [], [])
    node = data["@graph"][0]
    assert node["in_annex"] is True
    assert node["in_annex_source"] == "annex-document"
    assert (node["chapter_slug"], node["section_slug"]) == ("chapter-6", "overview")
    assert node["sector"] == "transport"
    assert node["recurring"] is True


def test_the_actions_csv_keeps_the_3_3_0_columns_as_a_prefix():
    assert transform.ACTION_FIELDS[:23] == [
        "action_id", "public_body_id", "plan_slug", "plan_title", "source_url",
        "action_number", "action_text", "original_deadline_raw",
        "original_deadline_start", "original_deadline_end",
        "original_deadline_precision", "original_deadline_confidence",
        "original_timeline_raw", "lead", "support", "output", "source_page",
        "source_ref", "action_text_clean", "original_deadline_label",
        "original_deadline_milestones", "action_reference_printed", "action_flags"]


# --- action-register.json release invariant (change climate-action-plan-crosswalk-and-legacy-register) ---

def _register_inputs():
    return {
        "documents": [{"doc_slug": PLAN, "policy_id": "smp",
                       "role": "plan", "policy_role": "primary"}],
        "newest_doc": PLAN,
        "contract_version": "3.8.0",
        "dataset_version": "3.4.0",
        "plan_action_files": {},
        "reviewed_without_successor": [],
        "report_texts": {},
        "stated_records": [],
        "reprints": [],
    }


def _write_published_register(tmp_path, actions, observations, relationships):
    from steps.build_series_files.builders import build_register, render_json
    register = build_register(actions=actions, observations=observations,
                              relationships=relationships, **_register_inputs())
    path = tmp_path / "action-register.json"
    path.write_bytes(render_json(register))
    return path


def test_the_release_register_invariant_accepts_a_matching_register(tmp_path, monkeypatch):
    monkeypatch.setattr(transform, "stamp_if_changed", lambda ttl, paths, generated: False)
    actions, observations, relationships = [action(1)], [observation(1)], []
    path = _write_published_register(tmp_path, actions, observations, relationships)
    ttl = tmp_path / "d.ttl"
    out = tmp_path / "out"
    out.mkdir()
    transform.publish_all(
        actions, observations, relationships, {},
        VOCABULARIES["status"], VOCABULARIES["relationship"],
        output_dir=out, ttl_path=ttl,
        register_path=path, register_inputs=_register_inputs())


def test_a_changed_observation_fails_the_register_invariant_and_writes_nothing(tmp_path):
    actions, observations, relationships = [action(1)], [observation(1)], []
    path = _write_published_register(tmp_path, actions, observations, relationships)
    changed = [observation(1, status="Complete")]
    out = tmp_path / "out"
    with pytest.raises(transform.InvariantViolation, match="action-register.json"):
        transform.publish_all(
            actions, changed, relationships, {},
            VOCABULARIES["status"], VOCABULARIES["relationship"],
            output_dir=out, ttl_path=tmp_path / "d.ttl",
            register_path=path, register_inputs=_register_inputs())
    assert not out.exists() or list(out.iterdir()) == []
