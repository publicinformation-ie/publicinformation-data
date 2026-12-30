import hashlib
import io
import json

import openpyxl
import pytest

from steps.extract_disclosures_canonicalize.process import add_log_periods, canonicalize_file
from steps.transform_disclosure_files.process import (
    LOG_PERIOD_HEADER, _extract_xlsx, _load_sheet_overrides, _remove_named_people)

FIRST = [["Ref", "Received", "Requester", "Details", "Decision"],
         ["A/1", "2016-05-16", "Journalist", "First request", "Granted"]]
LATER = [["Title of the log"], ["Reference", "Who", "Details", "Outcome", "Extra"],
         ["B/1", "Individual", "Later request", "Refused", "reason"],
         ["Reference", "Who", "Details", "Outcome", "Extra"]]
SPEC = {"reason": "checked", "period_from_sheet_name": True, "sheets": [{
    "name": "2018", "columns": {"Reference": "Ref", "Who": "Requester", "Details": "Details",
                                "Outcome": "Decision", "Extra": None}}]}


def _book(**sheets):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_mapped_sheet_follows_the_first_sheet_with_its_year():
    name, rows, _, unread = _extract_xlsx(_book(**{"2016": FIRST, "2018": LATER}), [], SPEC)
    assert name == "2016, 2018" and not unread
    assert rows[0] == FIRST[0] + [LOG_PERIOD_HEADER]
    assert rows[1] == FIRST[1] + ["2016"]
    assert rows[2:] == [["B/1", None, "Individual", "Later request", "Refused", "2018"]]


def test_sheet_not_in_the_mapping_is_reported():
    not_read = []
    _extract_xlsx(_book(**{"2016": FIRST, "2018": LATER, "Other": LATER}), not_read, SPEC)
    assert [n for n, _ in not_read] == ["Other"]


@pytest.mark.parametrize("sheets", [
    {"2016": FIRST},
    {"2016": FIRST, "2018": [["Reference", "Who", "Details", "Result", "Extra"]]},
    {"2016": FIRST, "2018": [*LATER, ["B/2", "x", "y", "z", "w", "beyond"]]},
])
def test_a_layout_that_changed_fails_the_file(sheets):
    with pytest.raises(ValueError):
        _extract_xlsx(_book(**sheets), [], SPEC)


@pytest.mark.parametrize("entry", [{"sheets": []}, {"reason": " ", "sheets": [1]}, {"reason": "r"}])
def test_bad_override_entry_stops_the_step(tmp_path, entry):
    (tmp_path / "sheet_overrides.json").write_text(json.dumps({"https://x/a.xlsx": entry}))
    with pytest.raises(ValueError):
        _load_sheet_overrides(tmp_path)


def _item(rows):
    return {"public_body_id": 1, "name": "B", "file_url": "https://x/log.xlsx",
            "file_type": "xlsx", "header_row_idx": 0, "rows": rows}


def test_sheet_year_becomes_log_period_of_undated_rows_only():
    item = _item([["Reference", "Date Received", "Description", LOG_PERIOD_HEADER],
                  ["A/1", "2016-05-16", "First request", "2016"],
                  ["B/1", None, "Later request", "2018"]])
    records, errors, _ = canonicalize_file(item)
    add_log_periods(records, [item])
    assert not errors
    assert [r.get("log_period") for r in records] == [None, "2018"]


def test_a_three_word_name_is_removed_once():
    hashes = frozenset(hashlib.sha256(n).hexdigest() for n in (b"mary ann", b"ann example"))
    assert _remove_named_people("From Mary Ann Example today", hashes) == \
        "From [name removed] today"


def test_named_people_match_initials_and_mc_surnames():
    hashes = frozenset({hashlib.sha256(b"pj mcexample").hexdigest()})
    assert _remove_named_people("and PJ McExample today", hashes) == \
        "and [name removed] today"
