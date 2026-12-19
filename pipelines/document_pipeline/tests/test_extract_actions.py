import json
from pathlib import Path

import pytest

from steps.extract_actions import process as extract_actions_process
from steps.extract_actions.process import (
    ACTION_KEYWORDS,
    DATE_KEYWORDS,
    classify_table,
    extract_document,
    extract_table,
    parse_date,
    process,
)


def table_block(rows, index=0):
    return {"number": 1, "blocks": [{"type": "table", "index": index, "text": rows,
                                     "y": 100.0}]}


def clean_record(pages, doc_slug="fixture-doc"):
    return {"doc_slug": doc_slug, "body_size": 10.0, "pages": pages}


def dated_rows():
    return [
        ["ACTION", "LEAD", "SUPPORT", "DEADLINE", "OUTPUT"],
        ["Build the road", "DoT", "NTA, TII", "Q4 2027", "Road built"],
        ["Ship the buses", "NTA", "DoT", "2030", "Fleet delivered"],
    ]


# --- keyword vocabularies --------------------------------------------------

def test_action_and_date_keywords_are_normalized_lowercase():
    assert "action" in ACTION_KEYWORDS
    assert "action(s)" in ACTION_KEYWORDS
    assert "strategic action" in ACTION_KEYWORDS
    assert "deadline" in DATE_KEYWORDS
    assert "target date" in DATE_KEYWORDS
    assert "quarter" in DATE_KEYWORDS


# --- header detection -------------------------------------------------------

def test_a_table_with_action_and_deadline_columns_is_a_dated_action_table():
    verdict = classify_table(dated_rows())
    assert verdict.is_action_table
    assert verdict.dated
    assert verdict.action_col == 0
    assert verdict.date_col == 3


def test_a_table_with_action_but_no_date_column_is_undated():
    rows = [
        ["Action", "Lead", "Support Partner(s)"],
        ["Expand the network", "NTA", "Local Authorities"],
    ]
    verdict = classify_table(rows)
    assert verdict.is_action_table
    assert not verdict.dated
    assert verdict.date_col is None


def test_a_progress_tracker_without_an_action_column_is_excluded():
    rows = [
        ["Quarter", "Complete", "Delayed", "Total"],
        ["Q1", "3", "1", "4"],
    ]
    verdict = classify_table(rows)
    assert not verdict.is_action_table
    assert verdict.error_type is None


def test_a_plain_data_table_without_an_action_column_is_excluded():
    rows = [
        ["Mode", "Share"],
        ["Walk", "25%"],
    ]
    assert not classify_table(rows).is_action_table


def test_an_empty_table_is_excluded():
    assert not classify_table([]).is_action_table
    assert not classify_table([["", ""]]).is_action_table


def test_headers_match_case_insensitively_and_across_normalized_whitespace():
    rows = [
        ["Action(s)", "Lead", "Target Date"],
        ["Build", "DoT", "2026"],
    ]
    verdict = classify_table(rows)
    assert verdict.is_action_table and verdict.dated


def test_a_title_only_row_above_the_real_header_is_skipped():
    """A section-title row (e.g. "CORE ACTIONS") merged in above the real
    ACTION/OWNER/... header — as seen in the SMP 2022-2025 action plan PDF
    — must not be mistaken for the header itself."""
    rows = [
        ["CORE ACTIONS", "", "", ""],
        ["ACTION", "OWNER", "SUPPORT", "TIMELINE & OUTPUT"],
        ["Build the road", "DoT", "NTA, TII", "2027"],
    ]
    verdict = classify_table(rows)
    assert verdict.is_action_table
    assert verdict.header_index == 1
    assert verdict.action_col == 0


def test_a_table_of_only_title_shaped_rows_falls_back_to_the_first_row():
    """If every row looks title-shaped (single populated cell, not a known
    keyword), there is no real header to land on — fall back to the first
    non-empty row rather than raising or returning no verdict."""
    rows = [
        ["Notes"],
        ["See appendix for detail"],
    ]
    verdict = classify_table(rows)
    assert verdict.header_index == 0
    assert not verdict.is_action_table


# --- fail-closed error paths -----------------------------------------------

def test_a_table_with_an_action_column_but_an_empty_data_action_cell_is_unclassified():
    rows = [
        ["Action", "Deadline"],
        ["Build the thing", "2030"],
        ["", "2031"],
    ]
    verdict = classify_table(rows)
    assert not verdict.is_action_table
    assert verdict.error_type == "UnclassifiedTable"


def test_a_header_with_two_action_columns_is_ambiguous():
    rows = [
        ["Action", "Action", "Deadline"],
        ["Build", "x", "2030"],
    ]
    assert classify_table(rows).error_type == "ActionHeaderAmbiguous"


def test_a_header_with_two_date_columns_is_ambiguous():
    rows = [
        ["Action", "Deadline", "Delivery Date"],
        ["Build", "2030", "2031"],
    ]
    assert classify_table(rows).error_type == "ActionHeaderAmbiguous"


# --- date parsing -----------------------------------------------------------

def test_parse_date_bare_year():
    parsed = parse_date("2030")
    assert parsed["precision"] == "year"
    assert parsed["year"] == 2030
    assert parsed["quarter"] is None
    assert parsed["start"] == "2030-01-01"
    assert parsed["end"] == "2030-12-31"


def test_parse_date_quarter():
    parsed = parse_date("Q2 2027")
    assert parsed["precision"] == "quarter"
    assert parsed["year"] == 2027
    assert parsed["quarter"] == 2
    assert parsed["start"] == "2027-04-01"
    assert parsed["end"] == "2027-06-30"


def test_parse_date_quarter_range():
    parsed = parse_date("Q1 2026 – Q4 2027")
    assert parsed["precision"] == "range"
    assert parsed["year"] is None
    assert parsed["start"] == "2026-01-01"
    assert parsed["end"] == "2027-12-31"


def test_parse_date_year_range():
    parsed = parse_date("2026–2030")
    assert parsed["precision"] == "range"
    assert parsed["start"] == "2026-01-01"
    assert parsed["end"] == "2030-12-31"


def test_parse_date_month():
    parsed = parse_date("January 2026")
    assert parsed["precision"] == "month"
    assert parsed["year"] == 2026
    assert parsed["month"] == 1
    assert parsed["start"] == "2026-01-01"
    assert parsed["end"] == "2026-01-31"


def test_parse_date_day_month_year():
    parsed = parse_date("15 January 2026")
    assert parsed["precision"] == "day"
    assert (parsed["year"], parsed["month"], parsed["day"]) == (2026, 1, 15)
    assert parsed["start"] == "2026-01-15"
    assert parsed["end"] == "2026-01-15"


def test_parse_date_iso():
    parsed = parse_date("2026-01-15")
    assert parsed["precision"] == "day"
    assert parsed["start"] == "2026-01-15"
    assert parsed["end"] == "2026-01-15"


def test_parse_date_empty_or_unparseable_returns_none():
    assert parse_date("") is None
    assert parse_date("As soon as practicable") is None
    assert parse_date("31 February 2026") is None   # invalid date
    assert parse_date("Notadate") is None


def test_parse_date_open_ended_cells_have_a_precision_but_no_bounds():
    assert parse_date("Ongoing")["precision"] == "ongoing"
    assert parse_date("Annual")["precision"] == "annual"
    assert parse_date("Ongoing")["start"] is None
    assert parse_date("Annual")["end"] is None


# --- row extraction ---------------------------------------------------------

def test_extract_table_builds_stable_ids_structured_dates_and_columns():
    rows = dated_rows()
    verdict = classify_table(rows)
    actions = extract_table(rows, page_number=10, table_index=0, verdict=verdict,
                            doc_slug="fixture-doc", errors=[])

    assert [a["action_id"] for a in actions] == ["p010-t01-r01", "p010-t01-r02"]
    first, second = actions
    assert first["action"] == "Build the road"
    assert first["raw_date"] == "Q4 2027"
    assert first["precision"] == "quarter"
    assert first["source_page"] == 10
    assert first["source_table"] == 0
    assert first["columns"] == {"LEAD": "DoT", "SUPPORT": "NTA, TII",
                                "OUTPUT": "Road built"}
    assert second["precision"] == "year"
    assert second["start"] == "2030-01-01"


def test_extract_table_normalizes_multiline_cells():
    rows = [
        ["ACTION", "DEADLINE"],
        ["1. Establish a\nTransport\nSecurity Force", "2029"],
    ]
    verdict = classify_table(rows)
    (action,) = extract_table(rows, 9, 0, verdict, "fixture-doc", [])
    assert action["action"] == "1. Establish a Transport Security Force"
    assert action["raw_date"] == "2029"


def test_extract_table_skips_empty_rows_and_numbers_only_data_rows():
    rows = [
        ["ACTION", "DEADLINE"],
        ["First", "2030"],
        ["", ""],
        ["Second", "2031"],
    ]
    verdict = classify_table(rows)
    actions = extract_table(rows, 1, 0, verdict, "fixture-doc", [])
    assert [a["action_id"] for a in actions] == ["p001-t01-r01", "p001-t01-r02"]
    assert [a["action"] for a in actions] == ["First", "Second"]


def test_extract_table_skips_a_mid_table_title_and_repeated_header_row():
    """A table block that clean_text didn't split at a subsection boundary
    can contain a second title row and a second, repeated header row
    partway through — as seen in the SMP 2022-2025 action plan PDF (e.g.
    "COMPLEMENTARY ACTION IN HOUSING FOR ALL" followed by a second
    ACTION/OWNER/... header). Neither should be extracted as a data row."""
    rows = [
        ["ACTION", "OWNER", "SUPPORT", "TIMELINE & OUTPUT"],
        ["1. Build the road", "DoT", "NTA, TII", "2027"],
        ["COMPLEMENTARY ACTION IN HOUSING FOR ALL", "", "", ""],
        ["ACTION", "OWNER", "SUPPORT", "TIMELINE & OUTPUT"],
        ["2. Ship the buses", "NTA", "DoT", "2030"],
    ]
    verdict = classify_table(rows)
    actions = extract_table(rows, 1, 0, verdict, "fixture-doc", [])
    assert len(actions) == 2
    assert [a["action"] for a in actions] == ["1. Build the road", "2. Ship the buses"]
    assert [a["action_id"] for a in actions] == ["p001-t01-r01", "p001-t01-r02"]


def test_a_genuine_action_row_matching_a_keyword_text_is_kept():
    """The repeated-header skip must match the whole row against the
    header, not just the action cell against ACTION_KEYWORDS — a genuine
    action row whose action-column text happens to equal a keyword (e.g.
    "Measures") is not a repeated header row as long as its other cells
    differ from the header's, and must not be silently dropped."""
    rows = [
        ["ACTION", "OWNER", "SUPPORT", "TIMELINE & OUTPUT"],
        ["Measures", "DoT", "NTA", "2028"],
    ]
    verdict = classify_table(rows)
    actions = extract_table(rows, 1, 0, verdict, "fixture-doc", [])
    assert len(actions) == 1
    assert actions[0]["action"] == "Measures"


def test_an_undated_table_emits_actions_with_empty_dates():
    rows = [
        ["Action", "Lead"],
        ["Do a thing", "DoT"],
    ]
    verdict = classify_table(rows)
    (action,) = extract_table(rows, 3, 0, verdict, "fixture-doc", [])
    assert action["raw_date"] == ""
    assert action["precision"] is None
    assert action["year"] is None


def test_an_unparseable_date_is_kept_raw_and_logged():
    rows = [
        ["ACTION", "DEADLINE"],
        ["Build", "As soon as practicable"],
    ]
    verdict = classify_table(rows)
    errors = []
    actions = extract_table(rows, 1, 0, verdict, "fixture-doc", errors)
    (action,) = actions
    assert action["raw_date"] == "As soon as practicable"
    assert action["precision"] is None
    assert action["start"] is None
    assert len(errors) == 1
    assert errors[0]["error_type"] == "DateParseError"
    assert errors[0]["context"]["doc_slug"] == "fixture-doc"
    assert errors[0]["context"]["raw_date"] == "As soon as practicable"


def test_an_open_ended_deadline_is_not_an_error():
    rows = [
        ["ACTION", "DEADLINE"],
        ["Build", "Ongoing"],
    ]
    verdict = classify_table(rows)
    errors = []
    (action,) = extract_table(rows, 1, 0, verdict, "fixture-doc", errors)
    assert action["raw_date"] == "Ongoing"
    assert action["precision"] == "ongoing"
    assert action["start"] is None
    assert errors == []


@pytest.mark.parametrize("raw_date", [
    "-", "\u2013", "\u2014",
    "Q3 2023 Delayed", "Q4 2023 Delayed", "Q1 2023,",
    "Q2 2023; Q4 2023", "Q1 2023 Q4 2023", "Q3 2023 Q4 2023",
])
def test_quiet_date_cells_are_kept_raw_without_a_parse_error(raw_date):
    rows = [
        ["ACTION", "DEADLINE"],
        ["Build", raw_date],
    ]
    verdict = classify_table(rows)
    errors = []
    (action,) = extract_table(rows, 1, 0, verdict, "fixture-doc", errors)
    assert errors == []
    assert action["raw_date"] == raw_date
    assert action["year"] is None
    assert action["quarter"] is None
    assert action["precision"] is None
    assert action["start"] is None
    assert action["end"] is None


@pytest.mark.parametrize("raw_date", ["Q4", "Q3 2023 subject to funding"])
def test_a_bare_quarter_or_qualified_quarter_is_still_logged(raw_date):
    rows = [
        ["ACTION", "DEADLINE"],
        ["Build", raw_date],
    ]
    verdict = classify_table(rows)
    errors = []
    (action,) = extract_table(rows, 1, 0, verdict, "fixture-doc", errors)
    (error,) = errors
    assert error["error_type"] == "DateParseError"
    assert error["context"]["raw_date"] == raw_date
    assert action["raw_date"] == raw_date
    assert action["precision"] is None


# --- document-level classification ------------------------------------------

def test_extract_document_categorises_dated_actions():
    record = clean_record([table_block(dated_rows())])
    category, dated, undated, actions, errors = extract_document(record, "fixture-doc")
    assert category == "dated-actions"
    assert dated == 1
    assert undated == 0
    assert len(actions) == 2
    assert errors == []


def test_extract_document_categorises_undated_actions():
    record = clean_record([table_block([
        ["Action", "Lead"],
        ["Do a thing", "DoT"],
    ])])
    category, dated, undated, actions, _ = extract_document(record, "fixture-doc")
    assert category == "undated-actions"
    assert dated == 0 and undated == 1
    assert len(actions) == 1


def test_extract_document_categorises_no_action_tables():
    record = clean_record([table_block([
        ["Quarter", "Complete", "Delayed", "Total"],
        ["Q1", "3", "1", "4"],
    ])])
    category, dated, undated, actions, _ = extract_document(record, "fixture-doc")
    assert category == "no-action-tables"
    assert dated == 0 and undated == 0
    assert actions == []


def test_a_mixed_document_prefers_dated_and_counts_both_kinds():
    record = clean_record([
        table_block([["ACTION", "DEADLINE"], ["A", "2030"]], index=0),
        table_block([["ACTION"], ["B"]], index=1),
    ])
    category, dated, undated, actions, _ = extract_document(record, "fixture-doc")
    assert category == "dated-actions"
    assert dated == 1 and undated == 1
    assert len(actions) == 2


def test_unclassified_tables_are_reported_but_not_extracted():
    record = clean_record([table_block([
        ["Action", "Deadline"],
        ["Build", "2030"],
        ["", "2031"],
    ])])
    category, dated, undated, actions, errors = extract_document(record, "fixture-doc")
    assert category == "no-action-tables"
    assert actions == []
    assert [e["error_type"] for e in errors] == ["UnclassifiedTable"]


# --- published side artifact removal ----------------------------------------

def test_the_step_no_longer_publishes_a_flat_actions_file(tmp_path, make_writer):
    """public/documents/actions.json is superseded by the public-body-actions
    dataset, which carries public_body_id, stable identities and status
    history that the flat file never had."""
    from steps.extract_actions import process as module
    assert not hasattr(module, "write_public_actions")
    assert not hasattr(module, "flatten_actions")


# --- end-to-end step behaviour ----------------------------------------------

def test_process_writes_a_record_and_isolates_a_malformed_document(tmp_path):
    good = {"doc_slug": "good-doc", "body_size": 10.0, "pages": [
        {"number": 1, "blocks": [{"type": "table", "index": 0, "y": 1.0,
                                  "text": [["ACTION", "DEADLINE"], ["A", "2030"]]}]}]}
    bad = {"doc_slug": "bad-doc", "body_size": 10.0, "pages": ["garbage"]}
    records = [good, bad]

    step_dir = tmp_path / "extract_actions"
    step_dir.mkdir()
    writer = extract_actions_process.IncrementalWriter(
        step_dir / "output.json", "extract_actions", key_field="doc_slug", force=True)
    meta = {"good-doc": {"doc_title": "Good", "source_url": "https://x",
                         "public_body_id": 1, "publisher": None, "published_date": None}}

    process(records, meta, step_dir, writer)
    writer.finalize()

    results = json.loads((step_dir / "output.json").read_text())["results"]
    (record,) = results
    assert record["doc_slug"] == "good-doc"
    assert record["category"] == "dated-actions"
    assert record["action_count"] == 1
    assert record["doc_title"] == "Good"

    errors = json.loads((step_dir / "errors.json").read_text())
    failed = [e for e in errors if e["error_type"] == "ExtractActionsFailed"]
    assert [e["context"]["doc_slug"] for e in failed] == ["bad-doc"]
    # Not marked processed, so a later run retries it.
    assert "bad-doc" not in writer.processed_keys


def report_meta(slug):
    return {slug: {"doc_title": slug, "source_url": "", "publisher": None,
                   "published_date": None, "public_body_id": 1213,
                   "role": "report"}}


def plan_meta(slug):
    meta = report_meta(slug)
    meta[slug]["role"] = "plan"
    return meta


def test_a_report_document_yields_no_actions(tmp_path, make_writer):
    writer = make_writer("extract_actions")
    records = [clean_record([table_block(dated_rows())], doc_slug="a-report")]
    process(records, report_meta("a-report"), tmp_path, writer)
    writer.finalize()
    assert json.loads((tmp_path / "output.json").read_text())["results"] == []


def test_a_document_with_no_role_is_still_treated_as_a_plan(tmp_path, make_writer):
    writer = make_writer("extract_actions")
    records = [clean_record([table_block(dated_rows())], doc_slug="legacy-doc")]
    process(records, {"legacy-doc": {}}, tmp_path, writer)
    writer.finalize()
    results = json.loads((tmp_path / "output.json").read_text())["results"]
    assert len(results) == 1
    assert results[0]["action_count"] > 0


def test_an_explicit_plan_document_still_yields_actions(tmp_path, make_writer):
    writer = make_writer("extract_actions")
    records = [clean_record([table_block(dated_rows())], doc_slug="a-plan")]
    process(records, plan_meta("a-plan"), tmp_path, writer)
    writer.finalize()
    results = json.loads((tmp_path / "output.json").read_text())["results"]
    assert len(results) == 1


def test_a_primary_policy_document_yields_no_actions(tmp_path, make_writer):
    writer = make_writer("extract_actions")
    records = [clean_record([table_block(dated_rows())], doc_slug="a-strategy")]
    meta = plan_meta("a-strategy")
    meta["a-strategy"]["policy_role"] = "primary"
    process(records, meta, tmp_path, writer)
    writer.finalize()
    assert json.loads((tmp_path / "output.json").read_text())["results"] == []


def test_an_action_plan_policy_role_still_yields_actions(tmp_path, make_writer):
    writer = make_writer("extract_actions")
    records = [clean_record([table_block(dated_rows())], doc_slug="an-action-plan")]
    meta = plan_meta("an-action-plan")
    meta["an-action-plan"]["policy_role"] = "action-plan"
    process(records, meta, tmp_path, writer)
    writer.finalize()
    results = json.loads((tmp_path / "output.json").read_text())["results"]
    assert len(results) == 1 and results[0]["action_count"] > 0


# --- action_table_layout (opt-in, D7) ---------------------------------------------

HEADER = ["Action\nNumber", "Actions", "Steps", "Output", "Timeline", "Lead"]
LAYOUT = ("action_number_header", "carry_header")


def annex_rows():
    return [
        ["Key Heading: Research and Innovation", "", "", "", "", ""],
        ["Actions", "", "", "", "", ""],
        HEADER,
        ["RE/24/1", "Develop a framework", "As per", "Agreed", "Q4 2024", "DECC"],
        ["RE/24/2", "Establish a unit", "Appoint", "Unit", "Q2 2024", "EPA"],
    ]


def themed_rows():
    return [
        ["Theme:\nAccelerate", "", "", "2025 KPI:\n50%", "", "2025 Abatement:\n1.3", ""],
        ["Measure: Accelerate Renewable Electricity", "", "", "", "", "", ""],
        ["Actions", "", "", "", "", "", ""],
        HEADER + ["Stakeholders"],
        ["EL/24/1", "Accelerate", "As per", "Published", "Q2 2024", "DECC", "DHLGH"],
    ]


def test_without_the_flag_a_lone_actions_row_is_still_the_header():
    verdict = classify_table(annex_rows())
    assert verdict.header_index == 1 and verdict.action_col == 0


def test_action_number_header_skips_a_lone_actions_subtitle_row():
    verdict = classify_table(annex_rows(), action_number_header=True)
    assert verdict.is_action_table
    assert (verdict.header_index, verdict.action_col, verdict.date_col) == (2, 1, 4)
    errors = []
    actions = extract_table(annex_rows(), 10, 0, verdict, "doc", errors)
    assert [a["action"] for a in actions] == ["Develop a framework", "Establish a unit"]
    assert actions[0]["columns"]["Action Number"] == "RE/24/1"


def test_action_number_header_skips_theme_kpi_measure_and_actions_rows():
    verdict = classify_table(themed_rows(), action_number_header=True)
    assert verdict.is_action_table
    assert (verdict.header_index, verdict.action_col) == (3, 1)
    actions = extract_table(themed_rows(), 30, 0, verdict, "doc", [])
    assert [a["columns"]["Action Number"] for a in actions] == ["EL/24/1"]


def test_a_split_action_number_header_keeps_reference_cells_in_both_columns():
    # PDF table extraction can split the merged Action Number cell across
    # two physical columns; references then land in either column per row.
    rows = [
        ["Action\nNumber", "", "Actions", "Steps", "Output", "Timeline", "Lead"],
        ["AD/24/2", "", "Complete review", "s", "o", "Q4 2024", "OPW"],
        ["", "AD/24/5", "Improve water", "s", "o", "Q4 2024", "Uisce Éireann"],
        ["", "AG/24/7", "Review allowances", "s", "o", "Q1 2024", "DHLGH"],
    ]
    verdict = classify_table(rows, action_number_header=True)
    assert verdict.is_action_table
    actions = extract_table(rows, 67, 0, verdict, "doc", [])
    assert [a["columns"]["Action Number"] for a in actions] == [
        "AD/24/2", "AD/24/5", "AG/24/7"]


def test_a_table_without_an_action_number_row_is_not_an_action_table_with_the_flag():
    rows = [["RE/24/4", "Establish centres", "Launch", "List", "Q4 2024", "SFI"]]
    verdict = classify_table(rows, action_number_header=True)
    assert not verdict.is_action_table and verdict.error_type is None
    # an "Actions" header with no Action Number cell is not trusted either
    assert not classify_table([["Actions", "Lead"], ["Do it", "DoT"]],
                              action_number_header=True).is_action_table


def continuation(rows):
    return {"number": 11, "blocks": [{"type": "table", "index": 0, "text": rows, "y": 1.0}]}


def headed_page(number=10):
    page = table_block(annex_rows())
    page["number"] = number
    return page


CONT_ROW = ["RE/24/4", "Establish centres", "Launch", "List", "Q4 2024", "SFI"]


def test_carry_header_reads_a_headerless_continuation_table():
    record = clean_record([headed_page(), continuation([CONT_ROW])])
    _, dated, _, actions, _ = extract_document(record, "doc", layout=LAYOUT)
    assert [a["action"] for a in actions] == [
        "Develop a framework", "Establish a unit", "Establish centres"]
    assert actions[2]["columns"]["Action Number"] == "RE/24/4"
    assert actions[2]["raw_date"] == "Q4 2024"
    assert actions[2]["action_id"] == "p011-t01-r01"


def test_a_headerless_table_is_ignored_without_carry_header():
    _, _, _, actions, _ = extract_document(
        clean_record([headed_page(), continuation([CONT_ROW])]), "doc",
        layout=("action_number_header",))
    assert len(actions) == 2


def test_carry_header_does_not_inherit_across_a_gap_or_a_width_change():
    far = continuation([CONT_ROW])
    far["number"] = 14
    narrow = continuation([["x", "y"]])
    for page in (far, narrow):
        _, _, _, actions, _ = extract_document(
            clean_record([headed_page(), page]), "doc", layout=LAYOUT)
        assert len(actions) == 2


def test_default_layout_output_is_unchanged_by_the_new_parameter():
    record = clean_record([table_block(dated_rows())])
    assert extract_document(record, "doc") == extract_document(record, "doc", layout=())


# --- UnreadActionTable (3.2g) -----------------------------------------------------

def test_a_reference_bearing_table_that_is_not_read_is_logged():
    far = continuation([CONT_ROW, ["RE/24/5"] + CONT_ROW[1:]])
    far["number"] = 14
    _, _, _, actions, errors = extract_document(
        clean_record([headed_page(), far]), "doc", layout=LAYOUT)
    unread = [e for e in errors if e["error_type"] == "UnreadActionTable"]
    assert len(unread) == 1
    assert unread[0]["context"] == {"doc_slug": "doc", "page": 14, "table": 0,
                                    "first_reference": "RE/24/4", "rows": 2}


def test_a_read_table_and_an_undeclared_document_log_no_unread_tables():
    _, _, _, _, errors = extract_document(
        clean_record([headed_page(), continuation([CONT_ROW])]), "doc", layout=LAYOUT)
    assert not [e for e in errors if e["error_type"] == "UnreadActionTable"]
    _, _, _, _, errors = extract_document(
        clean_record([continuation([CONT_ROW])]), "doc")
    assert errors == []


# --- spacer columns (3.2h, D7 second revision) --------------------------------------

SPACER_HEADER = ["Action\nNumber", "Actions", "", "Steps", "Output", "Timeline", "Lead"]


def spacer_page(extra_cell=""):
    rows = [["Theme: Decarbon", "", "2025 KPI: 50%", "", "", "", ""],
            SPACER_HEADER,
            ["BE/23/34", "Expansion", "", "As per", "", "", "DFHERIS"],
            ["BE/23/34/A", "-", extra_cell, "Develop", "Applied", "Q4 2023", "DFHERIS"]]
    page = table_block(rows)
    page["number"] = 55
    return page


def fragment(width_rows):
    return {"number": 56, "blocks": [{"type": "table", "index": 0, "text": width_rows,
                                      "y": 1.0}]}


FRAGMENT = [["BE/23/34/B", "-", "Model", "Retrofits", "Q4 2023", "SEAI"],
            ["BE/23/34/C", "-", "Progress", "Delivery", "Q4 2023", "HEA"]]


def test_carry_header_ignores_a_header_column_that_is_empty_in_every_row():
    _, _, _, actions, errors = extract_document(
        clean_record([spacer_page(), fragment(FRAGMENT)]), "doc", layout=LAYOUT)
    refs = [a["columns"]["Action Number"] for a in actions]
    assert refs == ["BE/23/34", "BE/23/34/A", "BE/23/34/B", "BE/23/34/C"]
    last = actions[-1]
    assert last["columns"]["Steps"] == "Progress" and last["columns"]["Lead"] == "HEA"
    assert last["raw_date"] == "Q4 2023"
    assert not [e for e in errors if e["error_type"] == "UnreadActionTable"]


def test_carry_header_still_refuses_when_a_non_empty_column_differs():
    # the "spacer" holds content in one row, so it is a real column: 6 != 7
    _, _, _, actions, errors = extract_document(
        clean_record([spacer_page("x"), fragment(FRAGMENT)]), "doc", layout=LAYOUT)
    assert len(actions) == 2  # only the header table's rows
    assert [e["error_type"] for e in errors] == ["UnreadActionTable"]


# --- "-" action cell inherits the parent's text (3.2j, D9) --------------------------

def test_a_dash_action_cell_takes_the_parent_rows_text_including_across_a_carried_page():
    _, _, _, actions, _ = extract_document(
        clean_record([spacer_page(), fragment(FRAGMENT)]), "doc", layout=LAYOUT)
    assert [a["action"] for a in actions] == ["Expansion"] * 4


def test_a_dash_row_with_no_parent_is_excluded_and_logged():
    rows = [HEADER, ["X/24/1", "-", "s", "o", "Q1 2024", "L"],
            ["X/24/2", "Real", "s", "o", "Q1 2024", "L"],
            ["X/24/2/A", "-", "s", "o", "Q1 2024", "L"]]
    _, _, _, actions, errors = extract_document(
        clean_record([table_block(rows)]), "doc", layout=LAYOUT)
    assert [a["action"] for a in actions] == ["Real", "Real"]
    (error,) = [e for e in errors if e["error_type"] == "DashActionWithoutParent"]
    assert error["context"]["reference"] == "X/24/1"


def test_a_new_header_table_does_not_inherit_the_previous_tables_parent():
    page2 = table_block([HEADER, ["X/24/9", "-", "s", "o", "Q1 2024", "L"]])
    page2["number"] = 2
    _, _, _, actions, errors = extract_document(
        clean_record([headed_page(1), page2]), "doc", layout=LAYOUT)
    assert len(actions) == 2
    assert [e["error_type"] for e in errors] == ["DashActionWithoutParent"]


def test_default_layout_keeps_a_dash_action_cell_unchanged():
    rows = [["ACTION", "DEADLINE"], ["Parent", "2030"], ["-", "2030"]]
    _, _, _, actions, errors = extract_document(clean_record([table_block(rows)]), "doc")
    assert [a["action"] for a in actions] == ["Parent", "-"] and errors == []


# --- reference_corrections (3.2i, D8) -----------------------------------------------

def misprint_page():
    rows = [HEADER, ["BE/23/36", "Climate maps", "s", "o", "Q1 2023", "L"],
            ["BE/23/37", "Heritage", "s", "o", "Q4 2023", "L"],
            ["BE/23/36", "Training template", "s", "o", "Q4 2023", "L"]]
    page = table_block(rows)
    page["number"] = 57
    return page


CORRECTION = {"page": 57, "printed": "BE/23/36", "corrected": "BE/23/38",
              "text_starts": "Training  template", "evidence": "XLSX Q4 sheet"}


def test_a_correction_marks_the_matching_row_and_keeps_the_printed_cell():
    _, _, _, actions, _ = extract_document(
        clean_record([misprint_page()]), "doc", layout=LAYOUT, corrections=[CORRECTION])
    assert "reference_correction" not in actions[0]
    assert actions[2]["reference_correction"] == {"printed": "BE/23/36",
                                                   "corrected": "BE/23/38"}
    assert actions[2]["columns"]["Action Number"] == "BE/23/36"


def test_a_correction_not_found_on_its_page_is_fatal():
    import pytest
    from steps.extract_actions.process import ReferenceCorrectionNotFound
    wrong_page = {**CORRECTION, "page": 58}
    with pytest.raises(ReferenceCorrectionNotFound, match="page 58"):
        extract_document(clean_record([misprint_page()]), "doc", layout=LAYOUT,
                        corrections=[wrong_page])


def _fatal(rows_page, correction=CORRECTION):
    import pytest
    from steps.extract_actions.process import ReferenceCorrectionNotFound
    with pytest.raises(ReferenceCorrectionNotFound, match="matches"):
        extract_document(clean_record([rows_page]), "doc", layout=LAYOUT,
                         corrections=[correction])


def test_a_correction_is_fatal_when_only_the_genuine_row_is_present():
    # a reissued PDF fixed the typo: the genuine BE/23/36 must not be renamed
    page = table_block([HEADER, ["BE/23/36", "Climate maps", "s", "o", "Q1 2023", "L"]])
    page["number"] = 57
    _fatal(page)


def test_a_correction_is_fatal_when_two_rows_match():
    page = table_block([HEADER,
                        ["BE/23/36", "Training template", "s", "o", "Q4 2023", "L"],
                        ["BE/23/36", "training TEMPLATE two", "s", "o", "Q4 2023", "L"]])
    page["number"] = 57
    _fatal(page)


def test_a_document_with_table_format_rss_primary_actions_uses_the_pdf_parser(
        tmp_path, monkeypatch):
    calls = []

    def fake_parser(pdf_path, doc_slug):
        calls.append((pdf_path, doc_slug))
        return ([{"action_id": "p012-t01-r01", "action_number": "1A",
                  "action": "Do a thing", "raw_date": "", "year": None,
                  "quarter": None, "month": None, "day": None, "precision": None,
                  "start": None, "end": None, "source_page": 12,
                  "source_table": 1, "columns": {"No.": "1", "Sub": "A"}}],
                [{"step": "extract_actions", "error_type": "RssUnexpectedActionCount",
                  "error_message": "x", "context": {"doc_slug": doc_slug}}])

    monkeypatch.setattr(extract_actions_process, "extract_primary_actions", fake_parser)
    # The generic table on page 1 must be ignored for a table_format document.
    record = {"doc_slug": "rss", "body_size": 10.0, "pages": [
        {"number": 1, "blocks": [{"type": "table", "index": 0, "y": 1.0,
                                  "text": [["ACTION", "DEADLINE"], ["A", "2030"]]}]}]}
    step_dir = tmp_path / "extract_actions"
    step_dir.mkdir()
    writer = extract_actions_process.IncrementalWriter(
        step_dir / "output.json", "extract_actions", key_field="doc_slug", force=True)
    meta = {"rss": {"doc_title": "RSS", "source_url": "https://x", "public_body_id": 1,
                    "publisher": None, "published_date": None,
                    "table_format": "rss-primary-actions",
                    "pdf_path": "/abs/rss.pdf"}}

    process([record], meta, step_dir, writer)
    writer.finalize()

    assert calls == [("/abs/rss.pdf", "rss")]
    (result,) = json.loads((step_dir / "output.json").read_text())["results"]
    assert result["category"] == "undated-actions"
    assert [a["action_number"] for a in result["actions"]] == ["1A"]
    errors = json.loads((step_dir / "errors.json").read_text())
    assert [e["error_type"] for e in errors] == ["RssUnexpectedActionCount"]


def test_a_document_with_table_format_cap_further_actions_uses_the_pdf_parser(
        tmp_path, monkeypatch):
    calls = []

    def fake_parser(pdf_path, doc_slug):
        calls.append((pdf_path, doc_slug))
        return ([{"action_id": "p051-t01-r01",
                  "action": "Deliver RESS aligned to EU State Aid Decision",
                  "raw_date": "", "year": None, "quarter": None, "month": None,
                  "day": None, "precision": None, "start": None, "end": None,
                  "source_page": 51, "source_table": 0,
                  "columns": {"Action Number": "EL/26/1"}}], [])

    monkeypatch.setattr(extract_actions_process,
                        "extract_cap_further_actions", fake_parser)
    record = {"doc_slug": "cap", "body_size": 10.0, "pages": [
        {"number": 1, "blocks": [{"type": "table", "index": 0, "y": 1.0,
                                  "text": [["ACTION", "DEADLINE"], ["A", "2030"]]}]}]}
    step_dir = tmp_path / "extract_actions"
    step_dir.mkdir()
    writer = extract_actions_process.IncrementalWriter(
        step_dir / "output.json", "extract_actions", key_field="doc_slug", force=True)
    meta = {"cap": {"doc_title": "CAP", "source_url": "https://x",
                    "public_body_id": 1198, "publisher": None, "published_date": None,
                    "table_format": "cap-further-actions",
                    "pdf_path": "/abs/cap.pdf"}}

    process([record], meta, step_dir, writer)
    writer.finalize()

    assert calls == [("/abs/cap.pdf", "cap")]
    (result,) = json.loads((step_dir / "output.json").read_text())["results"]
    assert result["category"] == "undated-actions"
    assert [a["columns"]["Action Number"] for a in result["actions"]] == ["EL/26/1"]
    assert json.loads((step_dir / "errors.json").read_text()) == []


def test_a_primary_plan_with_a_table_format_is_an_action_source(tmp_path, monkeypatch):
    monkeypatch.setattr(extract_actions_process, "extract_cap_further_actions",
                        lambda pdf_path, doc_slug: ([{
                            "action_id": "p051-t01-r01", "action": "Do it",
                            "raw_date": "", "year": None, "quarter": None, "month": None,
                            "day": None, "precision": None, "start": None, "end": None,
                            "source_page": 51, "source_table": 0,
                            "columns": {"Action Number": "EL/25/1",
                                        "Reference Font": "Lato-Heavy"}}], []))
    step_dir = tmp_path / "extract_actions"
    step_dir.mkdir()
    writer = extract_actions_process.IncrementalWriter(
        step_dir / "output.json", "extract_actions", key_field="doc_slug", force=True)
    records = [{"doc_slug": "cap", "body_size": 10.0, "pages": []},
               {"doc_slug": "strategy", "body_size": 10.0, "pages": []}]
    base = {"doc_title": "T", "source_url": "https://x", "public_body_id": 1198,
            "publisher": None, "published_date": None, "policy_role": "primary",
            "pdf_path": "/abs/cap.pdf"}
    meta = {"cap": {**base, "table_format": "cap-further-actions",
                    "action_anchor": "cap-annex", "annex_marker_font": "Lato-Heavy"},
            "strategy": dict(base)}

    process(records, meta, step_dir, writer)
    writer.finalize()

    (result,) = json.loads((step_dir / "output.json").read_text())["results"]
    assert result["doc_slug"] == "cap"
    assert result["action_anchor"] == "cap-annex"
    assert result["annex_marker_font"] == "Lato-Heavy"
    assert result["policy_role"] == "primary"
