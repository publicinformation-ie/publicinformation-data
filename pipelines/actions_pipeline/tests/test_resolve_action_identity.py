import pytest

from action_references import InvalidEditionSlug
from steps.resolve_action_identity.process import (
    build_actions,
    build_observations,
    column_value,
    mint_action_id,
    resolve_deadline,
    resolve_original_deadline,
    strip_leading_ordinal,
)

PLAN_SLUG = "sustainable-mobility-policy-action-plan-2022-2025"


def plan_record(actions, slug=PLAN_SLUG):
    return {"doc_slug": slug, "doc_title": "SMP Action Plan 2022-2025",
            "source_url": "https://example.ie/plan.pdf", "public_body_id": 1213,
            "actions": actions}


def plan_action(action, raw_date="", columns=None, ref="p009-t01-r01", page=9):
    return {"action_id": ref, "action": action, "raw_date": raw_date,
            "year": None, "quarter": None, "month": None, "day": None,
            "precision": None, "start": None, "end": None,
            "source_page": page, "source_table": 0, "columns": columns or {}}


def report_record(observations, slug="year-one", reports_on: str | list = PLAN_SLUG):
    return {"doc_slug": slug, "doc_title": "Year One", "reports_on": reports_on,
            "as_of": "2023-10-20", "report_format": "A",
            "observations": observations}


def observation(number, **overrides):
    obs = {"action_number": number, "action_text": "Do a thing",
           "proposed_output": "A thing", "reported_deadline_raw": "Q4 2024",
           "reported_deadline_start": "2024-10-01", "reported_deadline_end": "2024-12-31",
           "reported_deadline_precision": "quarter", "progress_text": "Underway",
           "status": "Delayed", "asi": "Improve", "source_page": 12,
           "source_ref": "p012-t01-r01"}
    obs.update(overrides)
    return obs


# --- identity ---------------------------------------------------------------

def test_the_key_is_namespaced_by_plan_slug():
    assert mint_action_id(PLAN_SLUG, 48) == f"{PLAN_SLUG}#48"


def test_two_plans_may_each_have_an_action_48_without_collision():
    assert mint_action_id("plan-a", 48) != mint_action_id("plan-b", 48)


def test_a_zero_padded_number_normalises_to_an_integer():
    actions, _ = build_actions([plan_record([plan_action("07. Do a thing")])], {})
    assert actions[0]["action_number"] == "7"
    assert actions[0]["action_id"] == f"{PLAN_SLUG}#7"


def test_leading_ordinal_and_bel_artifacts_are_stripped():
    number, text = strip_leading_ordinal("1. \x07Develop and publish an annual review")
    assert number == 1
    assert text == "Develop and publish an annual review"


def test_raw_action_text_is_kept_and_clean_text_is_repaired():
    actions, _ = build_actions(
        [plan_record([plan_action("1. Improve staf.f support")])], {})
    assert actions[0]["action_text"] == "Improve staf.f support"
    assert actions[0]["action_text_clean"] == "Improve staff support"


def test_a_close_paren_ordinal_is_also_stripped():
    assert strip_leading_ordinal("12) Do a thing") == (12, "Do a thing")


def test_an_action_with_no_leading_ordinal_yields_no_number():
    assert strip_leading_ordinal("Develop a thing") == (None, "Develop a thing")


def test_an_action_with_no_number_is_skipped_and_logged():
    errors = []
    actions, errors = build_actions([plan_record([plan_action("Develop a thing")])], {})
    assert actions == []


# --- original deadline ------------------------------------------------------

def test_a_single_stated_date_is_transcribed_and_marked_stated():
    parsed, confidence = resolve_original_deadline("", "Q4 2024")
    assert confidence == "stated"
    assert parsed["precision"] == "quarter"
    assert parsed["start"] == "2024-10-01"


def test_a_single_year_inside_narrative_text_is_still_stated():
    parsed, confidence = resolve_original_deadline(
        "", "Publish the review by 2024. Output: a published review.")
    assert confidence == "stated"
    assert parsed["year"] == 2024


def test_a_multi_milestone_cell_resolves_to_its_latest_milestone():
    parsed, confidence = resolve_original_deadline(
        "", "2024: Draft published. 2025: Final published.")
    assert confidence == "interpreted"
    assert parsed["year"] == 2025


def test_the_incidental_year_guard_rejects_a_contract_name_range():
    """Action 3's real cell. A naive 'latest year wins' yields 2030 — from the
    title of a contract, not a deadline."""
    parsed, confidence = resolve_original_deadline(
        "", "2024: Existing IMMAC reviewed. 2025: IMMAC 2025-2030 agreed.")
    assert confidence == "interpreted"
    assert parsed["year"] == 2025


def test_an_en_dashed_range_is_rejected_too():
    parsed, _ = resolve_original_deadline("", "2024: X. 2025: RSS 2025–2030 agreed.")
    assert parsed["year"] == 2025


def test_a_cell_whose_only_years_are_all_in_ranges_yields_nothing():
    assert resolve_original_deadline("", "Deliver IMMAC 2025-2030") == (None, None)


def test_an_open_ended_cell_parses_with_a_stated_open_ended_precision():
    for cell, precision in (("Ongoing", "ongoing"), ("Annual campaigns", "annual")):
        result = resolve_deadline("", cell)
        assert result.parsed["precision"] == precision
        assert result.parsed["start"] is None
        assert result.confidence == "stated"


def test_as_soon_as_practicable_is_still_not_a_deadline():
    assert resolve_original_deadline("", "As soon as practicable") == (None, None)


def test_unlabelled_years_in_a_multi_year_cell_are_not_guessed_at():
    """Two candidate years, neither introduced as a milestone: refuse rather
    than pick the later one."""
    assert resolve_original_deadline(
        "", "Building on the 2021 review and the 2022 consultation") == (None, None)


def test_a_real_deadline_column_wins_over_the_timeline_cell():
    parsed, confidence = resolve_original_deadline("2029", "2024: X. 2025: Y.")
    assert confidence == "stated"
    assert parsed["year"] == 2029


# --- deadline label and milestones ------------------------------------------

def test_an_unlabelled_final_milestone_is_the_deadline():
    result = resolve_deadline(
        "", "2023: 41 additional carriages placed into passenger service. "
            "2025 95 DART+ carriages delivered.")
    assert (result.parsed["year"], result.label, result.confidence) == (
        2025, "2025", "interpreted")


def test_incidental_years_without_a_milestone_label_are_refused():
    result = resolve_deadline(
        "", "Building on the 2021 review and the 2022 consultation")
    assert result.parsed is None
    assert result.label == "Building on the 2021 review and the 2022 consultation"


def test_the_label_is_short_and_the_milestones_keep_the_prose():
    cell = ("2022: Report developed. 2023: First report published and annual "
            "reports published thereafet r.")
    result = resolve_deadline("", cell)
    assert result.label == "2023"
    assert result.milestones == cell


def test_milestones_are_repaired_but_the_deadline_raw_is_not():
    actions, _ = build_actions([plan_record([plan_action(
        "1. Do a thing",
        columns={"TIMELINE & OUTPUT":
                 "2022: Report developed. 2023: Report published thereafet r."})])], {})
    assert "thereafet r" in actions[0]["original_deadline_raw"]
    assert actions[0]["original_deadline_milestones"].endswith("thereafter.")


def test_a_bare_date_has_no_separate_milestones():
    result = resolve_deadline("", "Q4 2024")
    assert result.label == "Q4 2024"
    assert result.milestones == ""


def test_an_annual_prefix_does_not_hide_a_dated_milestone():
    result = resolve_deadline(
        "", "Annual: Train 5,000 pupils. 2022: Programme commenced.")
    assert result.parsed["year"] == 2022
    assert result.label == "2022"


def test_a_deadline_column_wins_and_interim_milestones_are_kept():
    actions, _ = build_actions([plan_record([plan_action(
        "1. Do a thing", raw_date="2029",
        columns={"INTERIM MILESTONES": "Q2 2026 - Preferred model agreed."})])], {})
    assert actions[0]["original_deadline_label"] == "2029"
    assert actions[0]["original_deadline_milestones"] == (
        "Q2 2026 - Preferred model agreed.")
    assert actions[0]["original_deadline_raw"] == "2029"


def test_an_annual_cell_gets_an_annual_label_and_no_start():
    result = resolve_deadline("", "Annual campaigns")
    assert result.parsed["precision"] == "annual"
    assert result.label == "Annual"
    assert result.confidence == "stated"
    assert result.parsed["start"] is None


def test_a_contract_name_range_is_still_not_a_deadline():
    result = resolve_deadline(
        "", "2024: Existing IMMAC reviewed. 2025: IMMAC 2025-2030 agreed.")
    assert result.parsed["year"] == 2025


def test_the_raw_timeline_cell_is_preserved_in_every_case():
    for cell in ("Q4 2024", "2024: X. 2025: Y.", "Annual campaigns"):
        actions, _ = build_actions(
            [plan_record([plan_action("1. Do a thing",
                                      columns={"TIMELINE & OUTPUT": cell})])], {})
        assert actions[0]["original_timeline_raw"] == cell


def test_bel_artifacts_are_stripped_from_the_published_timeline_raw():
    """`original_deadline_raw`/`original_timeline_raw` are published verbatim
    to consumers, so the `\\x07` bullet artifact that pollutes plan cells must
    not leak into the CSV alongside the action text it's already stripped
    from."""
    actions, _ = build_actions(
        [plan_record([plan_action("1. Do a thing",
                                  columns={"TIMELINE & OUTPUT": "\x07Q4 2024"})])], {})
    assert "\x07" not in actions[0]["original_deadline_raw"]
    assert "\x07" not in actions[0]["original_timeline_raw"]
    assert actions[0]["original_timeline_raw"] == "Q4 2024"


def test_an_unparseable_timeline_logs_a_date_parse_error():
    _, errors = build_actions(
        [plan_record([plan_action("1. Do a thing",
                                  columns={"TIMELINE & OUTPUT": "As soon as practicable"})])], {})
    assert [e["error_type"] for e in errors] == ["DateParseError"]


def test_confidence_is_null_exactly_when_no_deadline_resolved():
    actions, _ = build_actions(
        [plan_record([plan_action("1. Do a thing",
                                  columns={"TIMELINE & OUTPUT": "As soon as practicable"})])], {})
    assert actions[0]["original_deadline_start"] is None
    assert actions[0]["original_deadline_confidence"] is None

    actions, _ = build_actions(
        [plan_record([plan_action("1. Do a thing",
                                  columns={"TIMELINE & OUTPUT": "Ongoing"})])], {})
    assert actions[0]["original_deadline_start"] is None
    assert actions[0]["original_deadline_confidence"] == "stated"


# --- columns ----------------------------------------------------------------

def test_column_lookup_is_case_insensitive():
    """extract_actions keys `columns` with normalize_text, not
    normalize_header, so the keys keep their source casing (`LEAD`, `OWNER`)."""
    assert column_value({"LEAD": "DoT"}, ("owner", "lead")) == "DoT"
    assert column_value({"Owner": "DoT"}, ("owner", "lead")) == "DoT"
    assert column_value({}, ("owner", "lead")) == ""


def test_lead_support_and_timeline_are_read_from_the_plans_columns():
    actions, _ = build_actions([plan_record([plan_action(
        "1. Do a thing",
        columns={"OWNER": "DoT", "SUPPORT": "NTA", "TIMELINE & OUTPUT": "Q4 2024"})])], {})
    assert actions[0]["lead"] == "DoT"
    assert actions[0]["support"] == "NTA"
    assert actions[0]["original_timeline_raw"] == "Q4 2024"


def test_delivery_steps_text_is_carried_through_for_relationship_extraction():
    actions, _ = build_actions([plan_record([plan_action(
        "1. Do a thing",
        columns={"Steps necessary for delivery":
                 "Action will be reported under BE/23/18"})])], {})
    assert actions[0]["delivery_steps"] == "Action will be reported under BE/23/18"
    other, _ = build_actions([plan_record([plan_action("1. Do a thing")])], {})
    assert other[0]["delivery_steps"] == ""


def test_the_positional_reference_is_kept_as_source_ref_not_identity():
    actions, _ = build_actions(
        [plan_record([plan_action("1. Do a thing", ref="p009-t01-r01")])], {})
    assert actions[0]["source_ref"] == "p009-t01-r01"
    assert actions[0]["action_id"] == f"{PLAN_SLUG}#1"


# --- joining observations ---------------------------------------------------

def test_an_observation_joins_to_its_plan_via_reports_on():
    actions, _ = build_actions([plan_record([plan_action("1. Do a thing")])], {})
    observations, errors = build_observations([report_record([observation(1)])], actions)
    assert observations[0]["action_id"] == f"{PLAN_SLUG}#1"
    assert observations[0]["report_slug"] == "year-one"
    assert observations[0]["as_of"] == "2023-10-20"
    assert errors == []


def test_progress_text_is_repaired_in_a_clean_column():
    actions, _ = build_actions([plan_record([plan_action("1. Do a thing")])], {})
    observations, _ = build_observations(
        [report_record([observation(1, progress_text="Signed of flater in Q3.")])],
        actions)
    assert observations[0]["progress_text"] == "Signed of flater in Q3."
    assert observations[0]["progress_text_clean"] == "Signed off later in Q3."


def test_an_unresolvable_action_number_is_skipped_not_attached_to_a_neighbour():
    actions, _ = build_actions([plan_record([plan_action("1. Do a thing")])], {})
    observations, errors = build_observations([report_record([observation(2)])], actions)
    assert observations == []
    assert [e["error_type"] for e in errors] == ["UnresolvedActionNumber"]


def test_an_observation_whose_reports_on_names_no_known_plan_is_skipped():
    actions, _ = build_actions([plan_record([plan_action("1. Do a thing")])], {})
    observations, errors = build_observations(
        [report_record([observation(1)], reports_on="no-such-plan")], actions)
    assert observations == []
    assert [e["error_type"] for e in errors] == ["UnresolvedActionNumber"]


def test_a_plan_with_no_reports_yields_actions_and_zero_observations():
    """The 2026-2030 plan. Not a gap: it is the correct representation of a
    plan whose first progress report does not yet exist."""
    actions, _ = build_actions(
        [plan_record([plan_action("1. Do a thing")], slug="smp-2026-2030")], {})
    observations, errors = build_observations([], actions)
    assert len(actions) == 1 and observations == [] and errors == []


def test_divergence_at_the_first_report_is_informational_not_an_error():
    actions, _ = build_actions([plan_record([plan_action(
        "1. Do a thing", columns={"TIMELINE & OUTPUT": "Q4 2024"})])], {})
    observations, errors = build_observations(
        [report_record([observation(1, reported_deadline_start="2025-10-01",
                                    reported_deadline_end="2025-12-31")])], actions)
    assert len(observations) == 1
    assert [e["error_type"] for e in errors] == ["DeadlineDivergedAtFirstReport"]
    (error,) = errors
    assert error["context"]["original_deadline_start"] == "2024-10-01"
    assert error["context"]["reported_deadline_start"] == "2025-10-01"
    assert "2024-10-01" in error["error_message"]
    assert "2025-10-01" in error["error_message"]
    assert "slippage" not in error["error_message"].lower()




def test_only_the_earliest_report_can_raise_the_divergence_marker():
    actions, _ = build_actions([plan_record([plan_action(
        "1. Do a thing", columns={"TIMELINE & OUTPUT": "Q4 2024"})])], {})
    late = report_record([observation(1, reported_deadline_start="2025-10-01")],
                         slug="year-two")
    late["as_of"] = "2024-08-27"
    early = report_record([observation(1, reported_deadline_start="2024-10-01")])
    observations, errors = build_observations([late, early], actions)
    assert len(observations) == 2
    assert errors == []


# --- coded references (Climate Action Plan annexes) -------------------------

CAP23 = "climate-action-plan-2023-annex-of-actions"
CAP25 = "climate-action-plan-2025-annex-of-actions"


def coded_action(code, text="Do the thing", timeline="Q4 2023", ref=None, page=12,
                 extra=None):
    columns = {"Action Number": code, "Output": "Done"}
    columns.update(extra or {})
    return plan_action(text, raw_date=timeline, columns=columns,
                       ref=ref or f"p{page:03d}-t01-r01", page=page)


def build(slug, rows):
    return build_actions([plan_record(rows, slug=slug)], {})


def test_an_ordinal_row_gets_a_text_number_and_empty_flags():
    actions, errors = build_actions([plan_record([plan_action("12. Do a thing")])], {})
    action = actions[0]
    assert action["action_number"] == "12"
    assert action["action_id"] == f"{PLAN_SLUG}#12"
    assert action["action_reference_printed"] == "12"
    assert action["action_flags"] == []
    assert errors == []


def test_a_coded_row_is_identified_by_its_printed_code():
    actions, errors = build(CAP23, [coded_action("EL/23/1", "Establish a taskforce")])
    assert errors == []
    assert actions[0]["action_number"] == "EL/23/1"
    assert actions[0]["action_id"] == f"{CAP23}#EL/23/1"
    assert actions[0]["action_text"] == "Establish a taskforce"
    assert actions[0]["action_reference_printed"] == "EL/23/1"
    assert actions[0]["action_flags"] == []


def test_a_sub_action_row_is_its_own_action():
    actions, _ = build(CAP23, [coded_action("EL/23/6"), coded_action("EL/23/6/A", page=13)])
    assert [a["action_number"] for a in actions] == ["EL/23/6", "EL/23/6/A"]


def test_flagged_references_keep_identity_printed_form_and_flags():
    rows = [coded_action("TR/23/46(TF)"), coded_action("TR/24/4 (TF)", page=13),
            coded_action("RE/23/2*", page=14), coded_action("TR/23/26**(TF)", page=15)]
    actions, errors = build(CAP23, rows)
    assert errors == []
    assert [(a["action_number"], a["action_reference_printed"], a["action_flags"])
            for a in actions] == [
        ("TR/23/46", "TR/23/46(TF)", ["taskforce"]),
        ("TR/24/4", "TR/24/4 (TF)", ["taskforce"]),
        ("RE/23/2", "RE/23/2*", ["non_reportable"]),
        ("TR/23/26", "TR/23/26**(TF)", ["duplicate", "taskforce"]),
    ]


def test_the_same_action_printed_with_and_without_a_flag_is_one_action():
    rows = [coded_action("TR/23/46(TF)", text="Same text"),
            coded_action("TR/23/46", text="Same text", page=20)]
    actions, errors = build(CAP23, rows)
    assert [a["action_id"] for a in actions] == [f"{CAP23}#TR/23/46"]
    assert [e["error_type"] for e in errors] == ["DuplicateActionReference"]
    assert errors[0]["context"]["action_number"] == "TR/23/46"


def test_a_wrapped_reference_is_read_whole():
    actions, errors = build(CAP23, [coded_action("EN/23/\n1*")])
    assert errors == []
    assert actions[0]["action_number"] == "EN/23/1"
    assert actions[0]["action_flags"] == ["non_reportable"]


def test_an_unrecognised_suffix_excludes_the_row_and_logs_it():
    actions, errors = build(CAP23, [coded_action("EL/23/4(X)", page=33)])
    assert actions == []
    assert errors[0]["error_type"] == "InvalidActionReference"
    assert errors[0]["context"]["plan_slug"] == CAP23
    assert errors[0]["context"]["source_page"] == 33
    assert errors[0]["context"]["raw_reference"] == "EL/23/4(X)"


def test_a_stray_character_excludes_the_row_and_logs_the_raw_reference():
    actions, errors = build(CAP23, [coded_action("EL/23/1#")])
    assert actions == []
    assert errors[0]["error_type"] == "InvalidActionReference"
    assert errors[0]["context"]["raw_reference"] == "EL/23/1#"


def test_an_unreadable_coded_row_is_excluded_and_no_number_is_minted():
    actions, errors = build(CAP23, [coded_action("Note")])
    assert actions == []
    assert errors[0]["error_type"] == "UnresolvedActionNumber"
    assert errors[0]["context"]["raw_reference"] == "Note"


def test_a_row_with_neither_ordinal_nor_reference_is_excluded():
    actions, errors = build(CAP23, [plan_action("Do a thing")])
    assert actions == []
    assert errors[0]["error_type"] == "UnresolvedActionNumber"


def test_an_earlier_year_row_in_a_later_annex_is_excluded_as_legacy():
    rows = [coded_action("EL/23/1", page=40), coded_action("EL/25/1", page=41)]
    actions, errors = build(CAP25, rows)
    assert [a["action_number"] for a in actions] == ["EL/25/1"]
    legacy = [e for e in errors if e["error_type"] == "OutOfEditionReference"]
    assert len(legacy) == 1
    ctx = legacy[0]["context"]
    assert (ctx["plan_slug"], ctx["source_page"], ctx["raw_reference"]) == (CAP25, 40, "EL/23/1")


def test_a_forward_year_row_belongs_to_the_edition_that_prints_it():
    actions, errors = build(CAP23, [coded_action("RE/24/1"), coded_action("LU/25/1", page=13)])
    assert [a["action_number"] for a in actions] == ["RE/24/1", "LU/25/1"]
    assert errors == []


def test_a_coded_reference_in_a_plan_whose_slug_names_no_edition_is_fatal():
    with pytest.raises(InvalidEditionSlug):
        build("some-plan", [coded_action("EL/23/1")])


def test_an_ordinal_plan_is_never_subject_to_the_year_check():
    actions, _ = build_actions(
        [plan_record([plan_action("5. Do it")], slug="plan-2020")], {})
    assert actions[0]["action_number"] == "5"


def test_observations_still_join_to_a_text_number():
    actions, _ = build_actions([plan_record([plan_action("7. Do a thing")])], {})
    obs, errors = build_observations([report_record([observation(7)])], actions)
    assert all(e["error_type"] != "UnresolvedActionNumber" for e in errors)
    assert obs[0]["action_id"] == f"{PLAN_SLUG}#7"


def test_a_curated_correction_uses_the_corrected_identity_and_keeps_the_printed_form():
    misprint = coded_action("BE/23/36", page=57)
    misprint["reference_correction"] = {"printed": "BE/23/36", "corrected": "BE/23/38"}
    genuine = coded_action("BE/23/36", page=57)
    actions, errors = build(CAP23, [genuine, misprint])
    assert [a["action_number"] for a in actions] == ["BE/23/36", "BE/23/38"]
    assert actions[1]["action_reference_printed"] == "BE/23/36"
    assert not [e for e in errors if e["error_type"] == "DuplicateActionReference"]


# --- D10: the label when no deadline can be parsed -----------------------------

@pytest.mark.parametrize("cell,label", [
    ("Q4", "Q4"), ("Q1 or Q3", "Q1 or Q3"), ("-", None), ("", None), ("\u2013", None)])
def test_an_unparseable_timeline_is_the_label_as_printed_or_null(cell, label):
    result = resolve_deadline("", cell)
    assert result.parsed is None and result.confidence is None
    assert result.label == label


def test_a_dash_timeline_is_not_inherited_from_a_parent_row():
    actions, _ = build(CAP23, [coded_action("BE/23/1", timeline="Q4 2023"),
                               coded_action("BE/23/1/A", timeline="-")])
    assert [a["original_deadline_label"] for a in actions] == ["Q4 2023", None]


# --- annex observations: attribution within the report's listed plans --------

CAP24 = "climate-action-plan-2024-annex-of-actions"


def annex_obs(code, text="Do the thing", year=None, **overrides):
    record = {"action_number": code, "action_text": text, "status": "Complete",
              "reference_year": year if year is not None else 2000 + int(code.split("/")[1]),
              "reported_deadline_raw": "Q3 2023", "progress_text": "done",
              "source_ref": "Q1!r2", "sheet": "Q1", "row": 2, "raw_reference": code}
    record.update(overrides)
    return record


def annex_report(observations, reports_on, slug="cap-report"):
    return {"doc_slug": slug, "doc_title": "CAP report", "as_of": "2025-02-20",
            "report_format": "annex-xlsx", "reports_on": reports_on,
            "observations": observations}


def cap_actions(*editions):
    """`editions`: (slug, [codes...]) pairs."""
    records = [plan_record([coded_action(code, page=10 + i) for i, code in enumerate(codes)],
                           slug=slug) for slug, codes in editions]
    actions, errors = build_actions(records, {})
    assert errors == []
    return actions


def test_a_carried_over_action_attributes_to_the_edition_that_declares_it():
    actions = cap_actions((CAP23, ["EN/23/6"]), (CAP25, ["EN/25/1"]))
    obs, errors = build_observations(
        [annex_report([annex_obs("EN/23/6")], [CAP23, CAP25])], actions)
    assert [o["action_id"] for o in obs] == [f"{CAP23}#EN/23/6"]
    assert errors == [] or all(e["error_type"] == "DeadlineDivergedAtFirstReport" for e in errors)


def test_a_forward_year_code_attributes_to_the_only_listed_edition_declaring_it():
    actions = cap_actions((CAP23, ["RE/24/1"]))
    obs, _ = build_observations([annex_report([annex_obs("RE/24/1")], [CAP23])], actions)
    assert [o["action_id"] for o in obs] == [f"{CAP23}#RE/24/1"]


def test_a_reference_in_two_listed_editions_goes_to_the_code_year_edition():
    actions = cap_actions((CAP23, ["LU/25/1"]), (CAP25, ["LU/25/1"]))
    obs, _ = build_observations(
        [annex_report([annex_obs("LU/25/1")], [CAP23, CAP25])], actions)
    assert [o["action_id"] for o in obs] == [f"{CAP25}#LU/25/1"]


def test_an_unlisted_plans_reference_is_unattributable_and_never_falls_back():
    actions = cap_actions((CAP23, ["EN/23/1"]), (CAP25, ["EN/25/1"]))
    obs, errors = build_observations(
        [annex_report([annex_obs("EN/25/1")], [CAP23])], actions)
    assert obs == []
    (e,) = errors
    assert e["error_type"] == "UnattributableObservation"
    assert e["context"]["plans_searched"] == [CAP23]
    assert e["context"]["raw_reference"] == "EN/25/1"
    assert (e["context"]["sheet"], e["context"]["row"]) == ("Q1", 2)


def test_an_unbreakable_tie_is_ambiguous_and_excluded():
    # both editions declare a forward-year code that equals neither edition year
    actions = cap_actions((CAP23, ["EN/25/1"]), (CAP24, ["EN/25/1"]))
    obs, errors = build_observations(
        [annex_report([annex_obs("EN/25/1")], [CAP23, CAP24])], actions)
    assert obs == []
    (e,) = errors
    assert e["error_type"] == "AmbiguousAttribution"
    assert e["context"]["plans_declaring"] == [CAP23, CAP24]


def test_an_ordinal_observation_of_a_multi_plan_report_is_ambiguous():
    actions, _ = build_actions([plan_record([plan_action("1. Do a thing")], slug="plan-a"),
                                plan_record([plan_action("1. Do a thing")], slug="plan-b")], {})
    report = report_record([observation(1)], reports_on=["plan-a", "plan-b"])
    obs, errors = build_observations([report], actions)
    assert obs == []
    assert [e["error_type"] for e in errors] == ["AmbiguousAttribution"]


def test_a_single_element_reports_on_list_behaves_like_a_scalar():
    actions, _ = build_actions([plan_record([plan_action("1. Do a thing")])], {})
    obs, errors = build_observations(
        [report_record([observation(1)], reports_on=[PLAN_SLUG])], actions)
    assert [o["action_id"] for o in obs] == [f"{PLAN_SLUG}#1"] and errors == []


def test_annex_text_mismatch_warns_but_still_publishes():
    actions = cap_actions((CAP23, ["EN/23/1"]))
    obs, errors = build_observations(
        [annex_report([annex_obs("EN/23/1", text="A different action entirely")], [CAP23])],
        actions)
    assert len(obs) == 1
    (e,) = [e for e in errors if e["error_type"] == "ActionTextMismatch"]
    assert e["context"]["action_id"] == f"{CAP23}#EN/23/1"
    assert e["context"]["annex_text"] == "A different action entirely"
    assert e["context"]["plan_text"] == "Do the thing"


def test_annex_text_differing_only_in_whitespace_is_not_a_mismatch():
    actions = cap_actions((CAP23, ["EN/23/1"]))
    obs, errors = build_observations(
        [annex_report([annex_obs("EN/23/1", text="Do  the thing ")], [CAP23])], actions)
    assert len(obs) == 1
    assert not [e for e in errors if e["error_type"] == "ActionTextMismatch"]


def test_annex_text_differing_only_in_punctuation_spacing_or_case_is_not_a_mismatch():
    actions = cap_actions((CAP23, ["EN/23/1"]))
    obs, errors = build_observations(
        [annex_report([annex_obs("EN/23/1", text="do the THING.")], [CAP23])], actions)
    assert len(obs) == 1
    assert not [e for e in errors if e["error_type"] == "ActionTextMismatch"]


@pytest.mark.parametrize("plan_text,annex_text", [
    ("Support Ireland", "Support reland"),
    ("Support GPP", "Support Green Public Procurement"),
    ("Support café", "Support cafe"),
    ("Deliver 2 reports", "Deliver 3 reports"),
])
def test_annex_text_that_changes_letters_or_digits_is_still_a_mismatch(plan_text, annex_text):
    actions = cap_actions((CAP23, ["EN/23/1"]))
    actions[0]["action_text"] = plan_text
    actions[0]["action_text_clean"] = plan_text
    _, errors = build_observations(
        [annex_report([annex_obs("EN/23/1", text=annex_text)], [CAP23])], actions)
    assert [e["error_type"] for e in errors] == ["ActionTextMismatch"]


def test_the_text_comparison_key_ignores_unicode_width_and_punctuation():
    from steps.resolve_action_identity.process import _comparison_key
    assert _comparison_key("ＡＢＣ—déf, ghi") == _comparison_key("abc déf ghi")
    assert _comparison_key("café") != _comparison_key("cafe")
    assert _comparison_key("2") != _comparison_key("3")


def test_an_explicit_action_number_from_the_extractor_is_the_identity():
    # A format-specific extractor (RSS Phase 2's `rss-primary-actions`) states
    # the printed number outright, including lettered sub-actions; the action
    # cell then carries no leading ordinal and the row no reference column.
    raw = {**plan_action("Expand Network Safety Analysis", columns={"No.": "2", "Sub": "A"}),
           "action_number": "2A"}
    actions, errors = build_actions([plan_record([raw])], {})
    assert [a["action_id"] for a in actions] == [mint_action_id(PLAN_SLUG, "2A")]
    assert not [e for e in errors if e["error_type"] == "UnresolvedActionNumber"]


def test_an_annex_sub_action_spelled_with_an_attached_letter_finds_the_segment_form():
    # CAP23 Q2/Q3 annexes print `EL/23/10B`; the plan prints `EL/23/10/B`.
    from steps.resolve_action_identity.process import attribute_annex_observation
    cap23 = "climate-action-plan-2023-annex-of-actions"
    by_id = {f"{cap23}#EL/23/10/B": {}}
    assert attribute_annex_observation({"action_number": "EL/23/10B"}, [cap23], by_id) \
        == (f"{cap23}#EL/23/10/B", None, {})


def test_the_exact_spelling_wins_over_the_alternate_sub_action_spelling():
    from steps.resolve_action_identity.process import attribute_annex_observation
    cap23 = "climate-action-plan-2023-annex-of-actions"
    by_id = {f"{cap23}#LU/23/7A": {}, f"{cap23}#LU/23/7/A": {}}
    assert attribute_annex_observation({"action_number": "LU/23/7A"}, [cap23], by_id)[0] \
        == f"{cap23}#LU/23/7A"


@pytest.mark.parametrize("cell", ["-", "–", " — "])
def test_a_dash_only_timeline_is_a_stated_absence_not_a_parse_failure(cell):
    # CAP23 prints `-` in the timeline cell of actions with no deadline.
    actions, errors = build_actions(
        [plan_record([plan_action("1. Do a thing", columns={"Timeline": cell})])], {})
    (action,) = actions
    assert action["original_timeline_raw"] == cell.strip()
    assert action["original_deadline_start"] is None
    assert not [e for e in errors if e["error_type"] == "DateParseError"]


def test_a_non_dash_unparseable_timeline_is_still_a_parse_failure():
    _, errors = build_actions(
        [plan_record([plan_action("1. Do a thing", columns={"Timeline": "Q1 or Q3"})])], {})
    assert [e["error_type"] for e in errors] == ["DateParseError"]


# --- quarter codes and recurring schedules -----------------------------------

def test_a_spaced_quarter_code_is_the_stated_quarter_not_the_year():
    result = resolve_deadline("", "Q 4 2024")
    assert (result.parsed["precision"], result.parsed["quarter"]) == ("quarter", 4)
    assert (result.parsed["start"], result.parsed["end"]) == ("2024-10-01", "2024-12-31")
    assert result.label == "Q 4 2024"
    assert result.confidence == "stated"


def test_a_spaced_quarter_code_inside_milestone_prose_is_the_stated_quarter():
    result = resolve_deadline("", "Publish the plan by Q 4 2024")
    assert result.parsed["end"] == "2024-12-31"
    assert result.parsed["precision"] == "quarter"


@pytest.mark.parametrize("cell", ["Q1 and Q3", "Q2  and Q4\nAnnually", "Q1, Q3"])
def test_a_multi_quarter_schedule_parses_as_recurring_and_keeps_its_wording(cell):
    result = resolve_deadline("", cell)
    assert result.parsed["precision"] == "annual"
    assert result.parsed["start"] is None
    assert result.label == " ".join(cell.split())
    assert result.confidence == "stated"


def test_recurring_is_true_for_a_schedule_and_false_for_a_dated_deadline():
    actions, errors = build(CAP23, [
        coded_action("CP/23/6/A", timeline="Q2 and Q4 Annually"),
        coded_action("CP/23/7", timeline="Q4 2023"),
        coded_action("CP/23/8", timeline="Q1 and Q3")])
    assert [a["recurring"] for a in actions] == [True, False, True]
    assert not [e for e in errors if e["error_type"] == "DateParseError"]


def test_the_ongoing_cell_is_not_recurring():
    actions, _ = build(CAP23, [coded_action("CP/23/9", timeline="Ongoing")])
    assert actions[0]["recurring"] is False


# --- sector ------------------------------------------------------------------

def test_a_coded_action_gets_the_sector_of_its_prefix():
    actions, errors = build(CAP23, [coded_action("EN/23/1"), coded_action("IN/23/1", page=13)])
    assert [a["sector"] for a in actions] == ["industry", "industry"]
    assert errors == []


def test_an_unknown_prefix_gives_a_null_sector_and_an_error_naming_it():
    actions, errors = build(CAP23, [coded_action("ZZ/23/1")])
    assert actions[0]["sector"] is None
    (error,) = [e for e in errors if e["error_type"] == "UnmappedSectorPrefix"]
    assert error["context"]["action_number"] == "ZZ/23/1"


def test_an_ordinal_action_has_no_sector_and_no_error():
    actions, errors = build_actions([plan_record([plan_action("1. Do a thing")])], {})
    assert actions[0]["sector"] is None
    assert not [e for e in errors if e["error_type"] == "UnmappedSectorPrefix"]


# --- anchoring, in_annex and joined rows -------------------------------------

CAP25_PLAN = "climate-action-plan-2025"
LATO_HEAVY, LATO_SEMI = "Lato-Heavy", "Lato-Semibold"


def font_row(code, font, text="Do the thing", page=20):
    return plan_action(text, columns={"Action Number": code, "Reference Font": font},
                       ref=f"p{page:03d}-t01-r01", page=page)


def annex_row(code, text="Do the thing", page=5):
    return coded_action(code, text, timeline="Q4 2025", page=page)


def anchored_records(*, plan_rows, annex_rows, anchor=CAP25, marker=LATO_HEAVY):
    plan = plan_record(plan_rows, slug=CAP25_PLAN)
    plan["action_anchor"] = anchor
    if marker:
        plan["annex_marker_font"] = marker
    return [plan_record(annex_rows, slug=CAP25), plan]


def test_a_plan_row_the_anchor_declares_is_a_joined_row_not_an_action():
    extras = {}
    actions, errors = build_actions(anchored_records(
        plan_rows=[font_row("AG/25/1", LATO_HEAVY), font_row("AG/25/6", LATO_SEMI)],
        annex_rows=[annex_row("AG/25/1")]), {}, extras)
    assert [a["action_id"] for a in actions] == [
        f"{CAP25}#AG/25/1", f"{CAP25_PLAN}#AG/25/6"]
    (joined,) = extras["joined_rows"]
    assert joined["action_id"] == f"{CAP25}#AG/25/1"
    assert joined["source_slug"] == CAP25_PLAN
    assert joined["reference_font"] == LATO_HEAVY
    assert errors == []


def test_the_anchor_works_whichever_order_the_documents_arrive():
    records = anchored_records(
        plan_rows=[font_row("AG/25/1", LATO_HEAVY), font_row("AG/25/6", LATO_SEMI)],
        annex_rows=[annex_row("AG/25/1")])
    forward, _ = build_actions(records, {})
    backward, _ = build_actions(list(reversed(records)), {})
    assert sorted(a["action_id"] for a in forward) == sorted(a["action_id"] for a in backward)


def test_a_published_identity_does_not_move_when_the_anchor_is_added():
    without = anchored_records(
        plan_rows=[font_row("AG/25/1", LATO_HEAVY)], annex_rows=[annex_row("AG/25/1")])
    without[1].pop("action_anchor")
    before, _ = build_actions(without, {})
    assert f"{CAP25}#AG/25/1" in {a["action_id"] for a in before}
    after, _ = build_actions(anchored_records(
        plan_rows=[font_row("AG/25/1", LATO_HEAVY)], annex_rows=[annex_row("AG/25/1")]), {})
    assert f"{CAP25}#AG/25/1" in {a["action_id"] for a in after}
    assert f"{CAP25_PLAN}#AG/25/1" not in {a["action_id"] for a in after}


def test_an_anchored_plan_action_is_not_in_the_annex_and_the_annex_action_is():
    actions, _ = build_actions(anchored_records(
        plan_rows=[font_row("AG/25/1", LATO_HEAVY), font_row("AG/25/6", LATO_SEMI)],
        annex_rows=[annex_row("AG/25/1")]), {})
    by_id = {a["action_id"]: a for a in actions}
    assert (by_id[f"{CAP25}#AG/25/1"]["in_annex"],
            by_id[f"{CAP25}#AG/25/1"]["in_annex_source"]) == (True, "annex-document")
    assert (by_id[f"{CAP25_PLAN}#AG/25/6"]["in_annex"],
            by_id[f"{CAP25_PLAN}#AG/25/6"]["in_annex_source"]) == (False, "annex-document")


def test_marker_and_anchor_that_agree_log_nothing():
    _, errors = build_actions(anchored_records(
        plan_rows=[font_row("AG/25/1", LATO_HEAVY), font_row("AG/25/6", LATO_SEMI)],
        annex_rows=[annex_row("AG/25/1")]), {})
    assert not [e for e in errors if e["error_type"] == "AnnexMembershipDisagreement"]


def test_a_marked_row_the_anchor_lacks_is_logged_and_the_anchor_decides():
    actions, errors = build_actions(anchored_records(
        plan_rows=[font_row("AG/25/1", LATO_HEAVY), font_row("AG/25/6", LATO_HEAVY)],
        annex_rows=[annex_row("AG/25/1")]), {})
    (error,) = [e for e in errors if e["error_type"] == "AnnexMembershipDisagreement"]
    assert error["context"]["action_number"] == "AG/25/6"
    by_id = {a["action_id"]: a for a in actions}
    assert by_id[f"{CAP25_PLAN}#AG/25/6"]["in_annex"] is False


def test_an_anchored_row_the_marker_does_not_flag_is_logged_too():
    _, errors = build_actions(anchored_records(
        plan_rows=[font_row("AG/25/1", LATO_SEMI), font_row("AG/25/6", LATO_SEMI)],
        annex_rows=[annex_row("AG/25/1")]), {})
    (error,) = [e for e in errors if e["error_type"] == "AnnexMembershipDisagreement"]
    assert error["context"]["action_number"] == "AG/25/1"


def test_a_plan_without_an_anchor_uses_its_marker_font():
    plan = plan_record([font_row("TR/26/1", "Arial-BoldMT"), font_row("TR/26/4", "ArialMT")],
                       slug="climate-action-plan-2026-2027")
    plan["annex_marker_font"] = "Arial-BoldMT"
    actions, errors = build_actions([plan], {})
    assert [(a["in_annex"], a["in_annex_source"]) for a in actions] == [
        (True, "bold-marker"), (False, "bold-marker")]
    assert errors == []


@pytest.mark.parametrize("fonts", [["Arial-BoldMT", "Arial-BoldMT"], ["ArialMT", "ArialMT"]])
def test_a_marker_that_marks_all_or_none_of_the_rows_is_unusable(fonts):
    plan = plan_record([font_row("TR/26/1", fonts[0]), font_row("TR/26/2", fonts[1])],
                       slug="climate-action-plan-2026-2027")
    plan["annex_marker_font"] = "Arial-BoldMT"
    actions, errors = build_actions([plan], {})
    assert [a["in_annex"] for a in actions] == [None, None]
    assert {a["in_annex_source"] for a in actions} == {"bold-marker"}
    (error,) = [e for e in errors if e["error_type"] == "AnnexMarkerUnusable"]
    assert error["context"]["plan_slug"] == "climate-action-plan-2026-2027"


def test_a_plan_with_no_annex_concept_is_not_applicable():
    actions, _ = build_actions([plan_record([plan_action("1. Do a thing")])], {})
    assert (actions[0]["in_annex"], actions[0]["in_annex_source"]) == (None, "not-applicable")


def test_an_annex_document_action_is_in_the_annex_by_its_document():
    actions, _ = build(CAP23, [coded_action("EL/23/1")])
    assert (actions[0]["in_annex"], actions[0]["in_annex_source"]) == (True, "annex-document")


def test_a_later_annex_anchored_to_the_plan_decides_the_plan_actions_membership():
    plan = plan_record([font_row("EL/26/1", "Arial-BoldMT"), font_row("EL/26/2", "Arial-BoldMT"),
                        font_row("EL/26/3", "ArialMT")], slug="climate-action-plan-2026-2027")
    plan["annex_marker_font"] = "Arial-BoldMT"
    annex = plan_record([annex_row("EL/26/1"), annex_row("EL/26/9")],
                        slug="climate-action-plan-2026-2027-annex-of-actions")
    annex["action_anchor"] = "climate-action-plan-2026-2027"
    extras = {}
    actions, errors = build_actions([plan, annex], {}, extras)
    by_id = {a["action_id"]: a for a in actions}
    plan_id = "climate-action-plan-2026-2027#EL/26/"
    assert by_id[plan_id + "1"]["in_annex"] is True
    assert by_id[plan_id + "1"]["in_annex_source"] == "annex-document"
    assert by_id[plan_id + "2"]["in_annex"] is False   # the marker said true; the annex omits it
    assert by_id[plan_id + "3"]["in_annex"] is False
    # The annex mints only what the Plan does not declare.
    assert "climate-action-plan-2026-2027-annex-of-actions#EL/26/9" in by_id
    assert "climate-action-plan-2026-2027-annex-of-actions#EL/26/1" not in by_id
    assert [e["context"]["action_number"] for e in errors
            if e["error_type"] == "AnnexMembershipDisagreement"] == ["EL/26/2"]


def test_a_missing_anchor_document_is_logged_and_nothing_is_joined():
    plan = plan_record([font_row("AG/25/1", LATO_HEAVY)], slug=CAP25_PLAN)
    plan["action_anchor"] = CAP25
    actions, errors = build_actions([plan], {})
    assert [a["action_id"] for a in actions] == [f"{CAP25_PLAN}#AG/25/1"]
    assert [e["error_type"] for e in errors if e["error_type"] == "AnchorNotPublished"]


def test_anchor_and_marker_come_from_the_documents_metadata_too():
    records = anchored_records(plan_rows=[font_row("AG/25/1", LATO_HEAVY)],
                               annex_rows=[annex_row("AG/25/1")], marker=None)
    records[1].pop("action_anchor")
    extras = {}
    build_actions(records, {CAP25_PLAN: {"action_anchor": CAP25}}, extras)
    assert len(extras["joined_rows"]) == 1


def test_a_joined_row_with_different_wording_is_logged_but_not_blocking():
    _, errors = build_actions(anchored_records(
        plan_rows=[font_row("AG/25/1", LATO_HEAVY, text="Support farmers")],
        annex_rows=[annex_row("AG/25/1", text="Support all farmers")]), {})
    (error,) = [e for e in errors if e["error_type"] == "JoinedRowTextMismatch"]
    assert error["context"]["action_id"] == f"{CAP25}#AG/25/1"
    assert error["context"]["joined_text"] == "Support farmers"
    assert error["context"]["anchor_text"] == "Support all farmers"


def test_a_joined_row_differing_only_in_punctuation_spacing_or_case_is_not_logged():
    _, errors = build_actions(anchored_records(
        plan_rows=[font_row("AG/25/1", LATO_HEAVY, text="Support farmers, now.")],
        annex_rows=[annex_row("AG/25/1", text="support  FARMERS now")]), {})
    assert not [e for e in errors if e["error_type"] == "JoinedRowTextMismatch"]


@pytest.mark.parametrize("plan_text,annex_text", [
    ("Support Ireland", "Support reland"),
    ("Support GPP", "Support Green Public Procurement"),
    ("Support café", "Support cafe"),
    ("Deliver 2 reports", "Deliver 3 reports"),
])
def test_a_joined_row_that_changes_letters_or_digits_is_still_logged(plan_text, annex_text):
    _, errors = build_actions(anchored_records(
        plan_rows=[font_row("AG/25/1", LATO_HEAVY, text=plan_text)],
        annex_rows=[annex_row("AG/25/1", text=annex_text)]), {})
    assert [e["error_type"] for e in errors if e["error_type"] == "JoinedRowTextMismatch"] \
        == ["JoinedRowTextMismatch"]


# --- id variants ---------------------------------------------------------------

def test_id_variants_list_every_printed_spelling_when_more_than_one():
    from steps.resolve_action_identity.process import apply_id_variants
    actions, _ = build(CAP25, [coded_action("EL/25/10")])
    apply_id_variants(actions, {actions[0]["action_id"]: {"EL/25/10", "EL/25/ 10"}})
    assert actions[0]["id_variants"] == ["EL/25/ 10", "EL/25/10"]


def test_id_variants_are_empty_when_one_spelling_is_printed():
    from steps.resolve_action_identity.process import apply_id_variants
    actions, _ = build(CAP25, [coded_action("EL/25/10")])
    apply_id_variants(actions, {})
    assert actions[0]["id_variants"] == []


def test_an_annex_observation_with_another_spelling_adds_a_variant():
    from steps.resolve_action_identity.process import apply_id_variants
    cap23 = "climate-action-plan-2023-annex-of-actions"
    actions = cap_actions((cap23, ["EL/23/10/B"]))
    forms = {actions[0]["action_id"]: {"EL/23/10/B"}}
    build_observations([annex_report([annex_obs("EL/23/10B", raw_reference="EL/23/10B")],
                                     [cap23])], actions, forms)
    apply_id_variants(actions, forms)
    assert actions[0]["id_variants"] == ["EL/23/10/B", "EL/23/10B"]


# --- legacy reprints state a due date ----------------------------------------------

def test_a_reprint_with_a_different_due_date_is_kept_apart_and_the_disagreement_is_listed():
    extras = {}
    cap24 = "climate-action-plan-2024-annex-of-actions"
    original = plan_record([coded_action("EL/24/3", timeline="Q3 2024")], slug=cap24)
    reprint = plan_record([coded_action("EL/24/3", timeline="Q2 2024", page=3)], slug=CAP25)
    actions, errors = build_actions([original, reprint], {}, extras)
    assert [a["action_id"] for a in actions] == [f"{cap24}#EL/24/3"]
    assert actions[0]["original_deadline_label"] == "Q3 2024"
    (record,) = extras["reprints"]
    assert (record["action_id"], record["stated_due_label"], record["stated_due_end"]) == (
        f"{cap24}#EL/24/3", "Q2 2024", "2024-06-30")
    (error,) = [e for e in errors if e["error_type"] == "DueDateDisagreement"]
    assert error["context"]["original_due"] == "Q3 2024"
    assert error["context"]["stated_due"] == "Q2 2024"


def test_a_reprint_with_the_same_due_date_is_recorded_without_a_disagreement():
    extras = {}
    cap24 = "climate-action-plan-2024-annex-of-actions"
    original = plan_record([coded_action("EL/24/3", timeline="Q3 2024")], slug=cap24)
    reprint = plan_record([coded_action("EL/24/3", timeline="Q3 2024", page=3)], slug=CAP25)
    _, errors = build_actions([original, reprint], {}, extras)
    assert len(extras["reprints"]) == 1
    assert not [e for e in errors if e["error_type"] == "DueDateDisagreement"]


def test_a_reprint_prefers_the_edition_matching_its_reference_year():
    extras = {}
    cap24 = "climate-action-plan-2024-annex-of-actions"
    forward = plan_record([coded_action("RE/24/1", timeline="Q4 2024", page=13)], slug=CAP23)
    original = plan_record([coded_action("RE/24/1", timeline="Q4 2024", page=10)], slug=cap24)
    reprint = plan_record([coded_action("RE/24/1", timeline="Q4 2024", page=80)], slug=CAP25)
    actions, errors = build_actions([forward, original, reprint], {}, extras)
    assert [a["action_id"] for a in actions] == [
        f"{CAP23}#RE/24/1", f"{cap24}#RE/24/1"]
    (record,) = extras["reprints"]
    assert record["action_id"] == f"{cap24}#RE/24/1"
    assert [e["error_type"] for e in errors] == ["OutOfEditionReference"]


def test_an_ambiguous_reprint_target_is_skipped_and_logged():
    extras = {}
    plan = plan_record([coded_action("EL/24/3", timeline="Q3 2024")],
                       slug="climate-action-plan-2024")
    annex = plan_record([coded_action("EL/24/3", timeline="Q3 2024")],
                        slug="climate-action-plan-2024-annex-of-actions")
    reprint = plan_record([coded_action("EL/24/3", timeline="Q2 2024", page=3)], slug=CAP25)
    actions, errors = build_actions([plan, annex, reprint], {}, extras)
    assert len(actions) == 2 and extras["reprints"] == []
    (error,) = [e for e in errors if e["error_type"] == "AmbiguousReprintTarget"]
    assert error["context"]["raw_reference"] == "EL/24/3"
    assert error["context"]["candidates"] == [
        "climate-action-plan-2024#EL/24/3",
        "climate-action-plan-2024-annex-of-actions#EL/24/3"]


def test_a_reprint_with_no_target_action_is_logged_not_silently_dropped():
    extras = {}
    reprint = plan_record([coded_action("EL/24/9", timeline="Q4 2024", page=3)], slug=CAP25)
    _, errors = build_actions([reprint], {}, extras)
    assert extras["reprints"] == []
    (error,) = [e for e in errors if e["error_type"] == "UnresolvedReprintTarget"]
    assert error["context"]["raw_reference"] == "EL/24/9"
    assert error["context"]["source_page"] == 3


# --- provenance of the input ---------------------------------------------------

def test_metadata_records_the_sha256_of_the_extract_actions_input():
    import hashlib
    from steps.resolve_action_identity.process import build_metadata
    data = b'{"results": []}'
    metadata = build_metadata([], [], [], data)
    assert metadata["extract_actions_sha256"] == hashlib.sha256(data).hexdigest()
    assert metadata["joined_row_count"] == 0
