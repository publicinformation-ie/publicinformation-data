"""Explicit continuation rows and source-verified row overrides."""
from steps.extract_disclosures_canonicalize.row_repairs import (
    apply_row_overrides,
    merge_marked_continuations,
)

URL = "https://example.ie/log.pdf"


def rec(row_id, ref, desc, **fields):
    base = {
        "public_body_id": 1, "file_url": URL, "row_id": row_id, "foi_reference_id": ref,
        "date_received": None, "decision_date": None, "requester_type": None,
        "decision_status": None, "review_status": None, "related_request": None,
        "request_description": desc, "known_issues": [],
    }
    return {**base, **fields}


def test_marked_continuations_join_the_request_and_keep_its_id():
    records = [
        rec("a", "FOI/P1/2026", "First part.", date_received="2026-01-02"),
        rec("b", "FOI/P1/2026 - cont", "Second part.", date_received="2026-01-02",
            decision_status="Part Grant"),
        rec("c", "FOI/P1/2026 - cont", "Third part.", date_received=""),
        rec("d", "FOI/P2/2026", "Other."),
    ]
    out, errors = merge_marked_continuations(records)
    assert [r["row_id"] for r in out] == ["a", "d"]
    assert out[0]["request_description"] == "First part. Second part. Third part."
    assert out[0]["decision_status"] == "Part Grant"
    assert out[0]["foi_reference_id"] == "FOI/P1/2026"
    assert errors == []


def test_marker_spellings():
    for marked in ("FOI 3/19 cont’d", "FOI 3/19 Continued", "FOI 3/19 (CONTINUED)",
                   "FOI 3/19 -cont", "FOI 3/19 contd."):
        out, _ = merge_marked_continuations([rec("a", "FOI 3/19", "x"), rec("b", marked, "y")])
        assert len(out) == 1, marked


def test_conflicting_values_are_left_and_logged():
    records = [rec("a", "R1", "x", decision_status="Granted"),
               rec("b", "R1 cont", "y", decision_status="Refused")]
    out, errors = merge_marked_continuations(records)
    assert [r["row_id"] for r in out] == ["a", "b"]
    assert errors[0]["error_type"] == "ContinuationConflict"


def test_continuation_without_its_request_is_left_and_logged():
    records = [rec("a", "R1", "x"), rec("b", "R2 cont", "y")]
    out, errors = merge_marked_continuations(records)
    assert len(out) == 2
    assert errors[0]["error_type"] == "OrphanContinuation"


def test_reference_merely_containing_cont_is_not_a_marker():
    records = [rec("a", "FI-1", "x"), rec("b", "FI-1 Internal Content", "y")]
    out, errors = merge_marked_continuations(records)
    assert len(out) == 2 and errors == []


def override(action, **extra):
    return {"file_url": URL, "action": action, "reason": "checked", "expect": "y", **extra}


def test_append_override_joins_fragment_to_target():
    records = [rec("a", "R1", "x"), rec("b", None, "y more")]
    out, errors = apply_row_overrides(records, {"b": override("append_to", target="a")})
    assert [r["row_id"] for r in out] == ["a"]
    assert out[0]["request_description"] == "x y more"
    assert errors == []


def test_exclude_override_drops_the_row_and_logs_it():
    out, errors = apply_row_overrides([rec("b", "R1", "y")], {"b": override("exclude")})
    assert out == []
    assert errors[0]["error_type"] == "ExcludedRow"


def test_duplicate_override_needs_the_kept_row():
    entries = {"b": override("duplicate_of", target="a")}
    out, errors = apply_row_overrides([rec("b", "R1", "y")], entries)
    assert len(out) == 1
    assert errors[0]["error_type"] == "RowOverrideMismatch"

    other = rec("a", "R1", "x", file_url="https://example.ie/q3.pdf")
    out, errors = apply_row_overrides([other, rec("b", "R1", "y")], entries)
    assert [r["row_id"] for r in out] == ["a"]
    assert errors[0]["error_type"] == "DuplicateAcrossFiles"


def test_set_override_replaces_fields_and_clears_their_known_issues():
    record = rec("b", "R1", "y", decision_status="f govR",
                 known_issues=[{"field": "decision_status"}, {"field": "date_received"}])
    out, errors = apply_row_overrides(
        [record], {"b": override("set", fields={"decision_status": "Refused"})})
    assert out[0]["decision_status"] == "Refused"
    assert out[0]["known_issues"] == [{"field": "date_received"}]
    assert errors == []


def test_log_override_keeps_the_row_as_it_is_and_logs_it():
    record = rec("b", "R1", "y", decision_date="2003-03-03")
    out, errors = apply_row_overrides(
        [record], {"b": override("log", error_type="ImplausibleDate", reason="typo in the log")})
    assert out[0]["decision_date"] == "2003-03-03"
    assert out[0]["known_issues"] == []
    assert [e["error_type"] for e in errors] == ["ImplausibleDate"]


def test_override_is_not_applied_when_the_row_has_changed():
    out, errors = apply_row_overrides([rec("b", "R1", "different")], {"b": override("exclude")})
    assert len(out) == 1
    assert errors[0]["error_type"] == "RowOverrideMismatch"


def test_override_for_a_missing_row_of_a_present_file_is_logged():
    _, errors = apply_row_overrides([rec("a", "R1", "x")], {"zz": override("exclude")})
    assert errors[0]["error_type"] == "RowOverrideMismatch"


def test_override_for_an_absent_file_is_silent():
    other = rec("a", "R1", "x", file_url="https://example.ie/other.pdf")
    out, errors = apply_row_overrides([other], {"zz": override("exclude")})
    assert len(out) == 1 and errors == []


def test_set_override_can_record_why_a_value_was_emptied():
    note = {"field": "decision_status", "issue_type": "UnrecognizedDecisionStatus",
            "raw_value": "29/03/2016"}
    record = rec("b", "R1", "y", decision_status="29/03/2016")
    out, errors = apply_row_overrides([record], {"b": override(
        "set", fields={"decision_status": None}, known_issues=[note])})

    assert out[0]["decision_status"] is None
    assert out[0]["known_issues"] == [note]
    assert [e["error_type"] for e in errors] == ["UnrecognizedDecisionStatus"]
