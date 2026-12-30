import json
from pathlib import Path

from lib.file_utils import IncrementalWriter
from steps.assess_table_structure.process import process, STEP_NAME
from steps.filter_phantom_rows import process as phantom
from steps.normalize_disclosure_cells import process as normalize

GOOD_ROWS = [["Ref", "Date", "Status"]] + [
    [f"FOI-{i}", "2024-01-0%d" % (i % 9 + 1), "Granted"] for i in range(20)
]
# Ragged, fragmented: wildly varying widths
BAD_ROWS = [["a"], ["b", "c", "d", "e"], ["f", "g"], ["h"], ["i", "j", "k"], ["l", "m"]] * 4


def _rec(url, file_type, rows, body=7):
    return {"file_url": url, "file_type": file_type, "public_body_id": body,
            "name": "B", "pdf_extractor": "pdfplumber", "rows": rows}


def _run(tmp_path, records, force=True):
    step_dir = tmp_path / "step"
    step_dir.mkdir(exist_ok=True)
    writer = IncrementalWriter(step_dir / "output.json", STEP_NAME,
                               key_field="file_url", force=force)
    process({"results": records}, writer, step_dir=step_dir)
    writer.finalize()
    out = json.loads((step_dir / "output.json").read_text())["results"]
    errs_path = step_dir / "errors.json"
    errs = json.loads(errs_path.read_text()) if errs_path.exists() else []
    return out, errs


def test_passing_pdf_passes_through_unchanged_plus_score(tmp_path):
    out, errs = _run(tmp_path, [_rec("u1", "pdf", GOOD_ROWS)])
    assert errs == []
    rec = out[0]
    assert rec["rows"] == GOOD_ROWS
    assert "table_structure_unreliable" not in rec
    assert set(rec["table_structure"]) >= {"n_rows", "width_uniformity", "composite"}
    base = {k: v for k, v in rec.items() if k != "table_structure"}
    assert base == _rec("u1", "pdf", GOOD_ROWS)


def test_failing_pdf_emptied_flagged_and_one_error_logged(tmp_path):
    out, errs = _run(tmp_path, [_rec("u2", "pdf", BAD_ROWS)])
    rec = out[0]
    assert rec["rows"] == []
    assert rec["table_structure_unreliable"] is True
    assert "table_structure" in rec
    assert len(errs) == 1
    e = errs[0]
    assert e["step"] == "assess_table_structure"
    assert e["error_type"] == "TableStructureUnreliable"
    assert e["error_message"] == "no extractor produced a structurally reliable table"
    ctx = e["context"]
    assert ctx["public_body_id"] == 7 and ctx["file_url"] == "u2"
    assert ctx["pdf_extractor"] == "pdfplumber"
    assert ctx["failed_checks"] and "score" in ctx


def test_xlsx_never_gated_even_when_ragged(tmp_path):
    out, errs = _run(tmp_path, [_rec("u3", "xlsx", BAD_ROWS)])
    assert out[0]["rows"] == BAD_ROWS
    assert "table_structure" in out[0]
    assert "table_structure_unreliable" not in out[0]
    assert errs == []


def test_rerun_does_not_duplicate_error(tmp_path):
    recs = [_rec("u2", "pdf", BAD_ROWS)]
    _run(tmp_path, recs)
    out, errs = _run(tmp_path, recs, force=False)  # resume
    assert len(errs) == 1 and len(out) == 1
    out, errs = _run(tmp_path, recs, force=True)  # forced rebuild
    assert len(errs) == 1 and len(out) == 1


def test_downstream_handles_emptied_record(tmp_path):
    out, _ = _run(tmp_path, [_rec("u2", "pdf", BAD_ROWS)])
    d = tmp_path / "norm"
    d.mkdir()
    w = IncrementalWriter(d / "output.json", "normalize_disclosure_cells",
                          key_field="file_url", force=True)
    normalize.process({"results": out}, d, w)
    w.finalize()
    norm = json.loads((d / "output.json").read_text())["results"]
    w2 = IncrementalWriter(tmp_path / "p.json", "filter_phantom_rows",
                           key_field="file_url", force=True)
    phantom.process({"results": norm}, w2)
    w2.finalize()
    final = json.loads((tmp_path / "p.json").read_text())["results"]
    assert sum(len(r["rows"]) for r in final) == 0


def test_rows_none_passes_through_unscored(tmp_path):
    out, errs = _run(tmp_path, [_rec("u4", "pdf", None)])
    assert out[0] == _rec("u4", "pdf", None)
    assert errs == []


def test_empty_pdf_rows_pass_through_without_error(tmp_path):
    out, errs = _run(tmp_path, [_rec("u5", "pdf", [])])
    assert out[0] == _rec("u5", "pdf", [])
    assert "table_structure" not in out[0]
    assert "table_structure_unreliable" not in out[0]
    assert errs == []


def _run_with_overrides(tmp_path, records, overrides):
    """overrides: {url: column_mapping dict} (string index keys, as in the json)."""
    canon = tmp_path / "extract_disclosures_canonicalize"
    canon.mkdir(exist_ok=True)
    (canon / "column_mappings.json").write_text(json.dumps(
        {u: {"source_method": "manual", "overridden": True, "column_mapping": m}
         for u, m in overrides.items()}
    ))
    step_dir = tmp_path / "assess_table_structure"
    step_dir.mkdir(exist_ok=True)
    writer = IncrementalWriter(step_dir / "output.json", STEP_NAME, key_field="file_url", force=True)
    process({"results": records}, writer, step_dir=step_dir)
    writer.finalize()
    out = json.loads((step_dir / "output.json").read_text())["results"]
    errs_path = step_dir / "errors.json"
    return out, (json.loads(errs_path.read_text()) if errs_path.exists() else [])


FINGAL_2023_ROWS = json.loads(
    (Path(__file__).parent / "fixtures" / "table_structure" / "fingal_2023_shifted.json").read_text()
)
# Correct positions for FINGAL_2023_ROWS (data columns start at index 2).
FINGAL_2023_GOOD_MAPPING = {
    "2": "date_received", "3": "foi_reference_id", "4": "requester_type",
    "5": "request_description", "6": "decision_status", "7": "decision_date",
}
# Description and requester swapped: the shift the gate must catch.
FINGAL_2023_SHIFTED_MAPPING = {
    "2": "date_received", "3": "foi_reference_id", "4": "request_description",
    "5": "requester_type", "6": "decision_status", "7": "decision_date",
}


def test_override_file_is_gated_with_its_mapping(tmp_path):
    out, errs = _run_with_overrides(
        tmp_path, [_rec("ov", "pdf", FINGAL_2023_ROWS)], {"ov": FINGAL_2023_SHIFTED_MAPPING})
    rec = out[0]
    assert rec["rows"] == []
    assert rec["table_structure_unreliable"] is True
    assert "override_exempt" not in rec["table_structure"]
    assert len(errs) == 1
    assert "role_contamination" in errs[0]["context"]["failed_checks"]


def test_override_file_passing_kept(tmp_path):
    # A curated subset of non-contiguous fixture rows (header row 5, data rows
    # 9-23, before the page-2 shift), consistent with the good mapping.
    rows = [FINGAL_2023_ROWS[5]] + FINGAL_2023_ROWS[9:24]
    out, errs = _run_with_overrides(
        tmp_path, [_rec("ov", "pdf", rows)], {"ov": FINGAL_2023_GOOD_MAPPING})
    rec = out[0]
    assert rec["rows"] == rows
    assert "table_structure_unreliable" not in rec
    assert errs == []


def test_override_failing_shape_is_emptied_not_exempt(tmp_path):
    out, errs = _run_with_overrides(tmp_path, [_rec("ov", "pdf", BAD_ROWS)], {"ov": {}})
    assert out[0]["rows"] == []
    assert out[0]["table_structure_unreliable"] is True
    assert [e["context"]["file_url"] for e in errs] == ["ov"]


def test_non_override_failing_pdf_still_emptied_when_overrides_exist(tmp_path):
    out, errs = _run_with_overrides(
        tmp_path, [_rec("ov", "pdf", GOOD_ROWS), _rec("other", "pdf", BAD_ROWS)], {"ov": {}}
    )
    by_url = {r["file_url"]: r for r in out}
    assert by_url["ov"]["rows"] == GOOD_ROWS
    assert by_url["other"]["rows"] == [] and by_url["other"]["table_structure_unreliable"] is True
    assert [e["context"]["file_url"] for e in errs] == ["other"]


def test_fingal_2023_shaped_record_gated_on_role_contamination(tmp_path):
    fixture = Path(__file__).parent / "fixtures" / "table_structure" / "fingal_2023_shifted.json"
    rows = json.loads(fixture.read_text())
    out, errs = _run(tmp_path, [_rec("u3", "pdf", rows)])
    assert out[0]["rows"] == []
    assert out[0]["table_structure_unreliable"] is True
    assert len(errs) == 1
    assert "role_contamination" in errs[0]["context"]["failed_checks"]


def test_override_with_a_combined_column_does_not_crash_the_gate(tmp_path):
    from steps.assess_table_structure.process import _load_override_role_maps

    mappings = tmp_path / "extract_disclosures_canonicalize"
    mappings.mkdir()
    (mappings / "column_mappings.json").write_text(
        '{"u": {"column_mapping": {"0": ["date_received", "foi_reference_id"], '
        '"1": "requester_type", "2": null}}}'
    )

    assert _load_override_role_maps(tmp_path / "assess_table_structure") == {
        "u": {1: "requester_type"}
    }


def test_swapped_decision_and_date_cells_are_put_back():
    from lib.table_structure import unswap_cells

    header = ["FOI Req No", "Date Received", "Decision Date", "Decision"]
    rows = [
        header,
        ["F-1", "01/07/2025", "15/07/2025", "Granted"],
        ["F-2", "02/07/2025", "Refused", "16/07/2025"],
        ["F-3", "03/07/2025", "N/A", "Withdrawn"],
        ["F-4", "04/07/2025", "Refused", "Refused"],
    ]

    assert unswap_cells(rows) == [
        header, rows[1], ["F-2", "02/07/2025", "16/07/2025", "Refused"], rows[3], rows[4]]


def test_a_bare_year_in_the_status_column_is_not_swapped():
    from lib.table_structure import unswap_cells

    rows = [["FOI Req No", "Date Received", "Decision Date", "Decision"],
            ["F-1", "01/07/2025", "Refused", "2019"],
            ["F-2", "01/07/2025", "Refused", "July 2019"]]

    assert unswap_cells(rows) == rows


def test_swapped_cells_are_logged(tmp_path):
    from steps.assess_table_structure import process as step

    step._rebuild_errors(tmp_path, [{"file_url": "u", "public_body_id": 1,
                                     "swapped_decision_rows": [2, 5]}])

    (error,) = json.loads((tmp_path / "errors.json").read_text())
    assert error["error_type"] == "SwappedDecisionCells"
    assert error["context"] == {"public_body_id": 1, "file_url": "u", "row_indices": [2, 5]}


def _run_with_header_overrides(tmp_path, records, overrides):
    norm = tmp_path / "extract_disclosures_normalize_header"
    norm.mkdir(exist_ok=True)
    (norm / "header_overrides.json").write_text(json.dumps(overrides))
    step_dir = tmp_path / "assess_table_structure"
    step_dir.mkdir(exist_ok=True)
    writer = IncrementalWriter(step_dir / "output.json", STEP_NAME, key_field="file_url", force=True)
    process({"results": records}, writer, step_dir=step_dir)
    writer.finalize()
    return json.loads((step_dir / "output.json").read_text())["results"]


# The due-date column has no header of its own, so it inherits 'Type of Requester'
# from the merged cell on its left (Galway County Council Q1 2026).
MERGED_HEADER_ROWS = [
    ["Date Received", "Ref", "Details", "Type of Requester", None, "Decision Category", "Decision Date"]
] + [["06/01/2026", f"14{i:03d}", "Planning", "Other", "04/02/2026", "Part Grant", "07/01/2026"]
     for i in range(20)]
MERGED_HEADER_NAMES = ["Date Received", "Reference Number", "Description", "Requester Type",
                       "Date Due", "Decision", "Decision Date"]


def test_replaced_header_names_the_columns_for_the_gate(tmp_path):
    rec = _rec("u", "pdf", MERGED_HEADER_ROWS)
    assert _run_with_header_overrides(tmp_path, [rec], {})[0]["rows"] == []
    out = _run_with_header_overrides(
        tmp_path, [rec], {"u": {"action": "replace", "headers": MERGED_HEADER_NAMES, "reason": "r"}})
    assert out[0]["rows"] == MERGED_HEADER_ROWS
    assert "table_structure_unreliable" not in out[0]


def test_replaced_header_still_gates_a_shifted_table(tmp_path):
    shifted = [MERGED_HEADER_NAMES[1:4] + ["Date Received", "Date Due", "Decision", "Decision Date"],
               *MERGED_HEADER_ROWS[1:]]
    out = _run_with_header_overrides(
        tmp_path, [_rec("u", "pdf", shifted)],
        {"u": {"action": "replace", "headers": shifted[0], "reason": "r"}})
    assert out[0]["rows"] == []


def test_inserted_header_does_not_supply_roles(tmp_path):
    """A headerless table is scored as before: its first row is data, not a header."""
    rows = MERGED_HEADER_ROWS[1:]
    out = _run_with_header_overrides(
        tmp_path, [_rec("u", "pdf", rows)],
        {"u": {"action": "insert", "headers": MERGED_HEADER_NAMES, "reason": "r"}})
    assert out[0]["table_structure"]["roles_unmapped"] is True


def test_column_mapping_wins_over_a_replaced_header(tmp_path):
    canon = tmp_path / "extract_disclosures_canonicalize"
    canon.mkdir()
    (canon / "column_mappings.json").write_text(json.dumps(
        {"u": {"column_mapping": {"0": "date_received", "1": "foi_reference_id", "3": "requester_type"}}}))
    out = _run_with_header_overrides(
        tmp_path, [_rec("u", "pdf", MERGED_HEADER_ROWS)],
        {"u": {"action": "replace", "headers": ["Requester Type"] * 7, "reason": "r"}})
    assert out[0]["rows"] == MERGED_HEADER_ROWS


NIL_HEADER = ["Ref Number", "Category of\nRequester", "Request Date",
              "Request Summary", "Date Response Sent", "Decision"]


def _nil_rec(url, body_rows, sheet_name="page 1"):
    rows = [["List of Requests", None, None, None, None, None],
            ["Quarter 1 2026", None, None, None, None, None],
            NIL_HEADER, *body_rows]
    return {**_rec(url, "pdf", rows), "sheet_name": sheet_name}


def test_log_stating_no_requests_is_a_nil_log_not_an_error(tmp_path):
    statements = [
        "There were no Non-Personal Freedom of Information requests this quarter.",
        "There were no Non\u2010Personal Freedom of Information Requests this quarter",
    ]
    records = [_nil_rec(f"u{i}", [[s, None, None, None, None, None]])
               for i, s in enumerate(statements)]
    records.append(_nil_rec("na", [["N/A"] * 6]))
    out, errs = _run(tmp_path, records)
    assert errs == []
    for rec in out:
        assert rec["rows"] == []
        assert rec["nil_log"] is True
        assert "table_structure_unreliable" not in rec


def test_anything_beside_the_statement_keeps_the_error(tmp_path):
    statement = ["There were no FOI requests this quarter.", None, None, None, None, None]
    request = ["FOI-1", "Records", None, None, None, None]
    records = [
        _nil_rec("with-request", [statement, request]),
        _nil_rec("other-text", [["No requests were refused", None, None, None, None, None]]),
        _nil_rec("dashes", [["-"] * 6]),
        _nil_rec("two-pages", [statement], sheet_name="pages 1-2"),
    ]
    out, errs = _run(tmp_path, records)
    assert [e["context"]["file_url"] for e in errs] == [r["file_url"] for r in records]
    assert not any("nil_log" in rec for rec in out)


def test_hand_checked_table_is_not_emptied(tmp_path):
    ragged = [["Ref", "Request"], ["a"], ["b", "c", "d"], ["e"]]
    record = {**_rec("u", "pdf", ragged), "overridden": True}
    assert _run(tmp_path, [record])[0][0]["rows"] == []
    record["structure_checked_by_hand"] = True
    assert _run(tmp_path, [record])[0][0]["rows"] == ragged
