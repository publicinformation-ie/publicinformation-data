"""transform_disclosure_files on HTML pages: names, held pages, aliases and repeats."""
import json
from pathlib import Path

import pytest

from lib.file_utils import IncrementalWriter
from lib.html_log_tables import FIELD_LABELS, html_row_id, key_rows, page_cache_path
from steps.transform_disclosure_files.process import process

FIXTURES = Path(__file__).parent / "fixtures" / "html_logs"
BODY = 1643
URL = "https://phecc.ie/log/"
OTHER_URL = "https://phecc.ie/log-2026/"

REF, RECEIVED, REQUESTER, DECISION, DESC = (FIELD_LABELS[f] for f in (
    "foi_reference_id", "date_received", "requester_type", "decision_status", "request_description"))

HEAD = ("Ref No", "Date Received", "Requester", "Description", "Decision")
ROWS = [
    ("F1", "01/02/2024", "Journalist", "Minutes of council meetings", "Granted"),
    ("F2", "02/02/2024", "Other", "Copies of supplier contracts", "Refused"),
    ("F3", "03/02/2024", "Journalist", "Correspondence with the Department", "Granted"),
]


def page(*rows, head=HEAD):
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in (head, *rows))
    return f"<html><body><table>{body}</table></body></html>"


def entry(**extra):
    return {"action": "extract", "page_url": URL, "identity": "content", **extra}


def record(url=URL, body=BODY):
    return {"public_body_id": body, "name": "PHECC", "disclosure_page_url": URL, "file_url": url,
            "file_type": "html", "link_text": "", "verification_status": "verified",
            "verification_signal": "html_listed"}


@pytest.fixture
def run(tmp_path):
    """Run the step once: ``pages`` maps URL to HTML (None: no cached copy)."""
    step_dir = tmp_path / "transform_disclosure_files"
    cache = tmp_path / "verify_disclosure_files" / "cache"
    step_dir.mkdir()
    cache.mkdir(parents=True)

    def _run(pages, config=None, previous=(), force=True, urls=None, items=None):
        for url, html in pages.items():
            path = page_cache_path(cache, url)
            if html is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(html, encoding="utf-8")
        items = [record(u) for u in (urls or pages)] if items is None else items
        writer = IncrementalWriter(step_dir / "output.json", "transform_disclosure_files",
                                   key_field="file_url", force=force, record_completed_at=False)
        process({"results": items}, step_dir, writer,
                html_logs={BODY: config or entry()}, previous=list(previous))
        writer.finalize()
        out = json.loads((step_dir / "output.json").read_text())["results"]
        errors = json.loads((step_dir / "errors.json").read_text())
        return {r["file_url"]: r for r in out}, errors

    return _run


def types(errors):
    return [e["error_type"] for e in errors]


def cells(rec, label):
    i = rec["rows"][0].index(label)
    return [row[i] for row in rec["rows"][1:]]


def key_of(rec, description):
    return rec["row_keys"][1 + cells(rec, DESC).index(description)]


# 4.1 names ----------------------------------------------------------------

def test_record_has_header_rows_and_parallel_keys(run):
    out, errors = run({URL: page(*ROWS)})
    rec = out[URL]
    assert len(rec["rows"]) == 4 and len(rec["row_keys"]) == 4
    assert rec["row_keys"][0] is None and rec["row_keys"][1:] == sorted(rec["row_keys"][1:])
    assert rec["verification_signal"] == "html_listed" and "held" not in rec
    assert errors == []


def test_unknown_requester_is_withheld_and_category_stays(run):
    out, errors = run({URL: page(*ROWS, ("F4", "04/02/2024", "Joe Bloggs", "Payroll records", "Granted"))})
    assert sorted(cells(out[URL], REQUESTER)) == ["Journalist", "Journalist", "Other", "[name removed]"]
    assert "Joe Bloggs" not in json.dumps([out, errors])


def test_allowed_value_stays(run):
    rows = [("F4", "04/02/2024", "Political  Assistant", "Payroll records", "Granted")]
    out, _ = run({URL: page(*rows)}, entry(requester_keep=["Political Assistant"]))
    assert cells(out[URL], REQUESTER) == ["Political Assistant"]


def test_keys_are_computed_after_redaction(run):
    """With identity 'content' and two rows alike but for the name, the key cannot test a guess."""
    header = [RECEIVED, REQUESTER, DECISION, DESC]  # the extractor's fixed column order
    named = ["04/02/2024", "Joe Bloggs", "Granted", "Payroll records"]
    twin = ["04/02/2024", "Other", "Granted", "Payroll records"]
    head = ("Date Received", "Requester", "Decision", "Description")
    out, _ = run({URL: page(named, twin, head=head)})
    rec = out[URL]
    redacted = [[c if c != "Joe Bloggs" else "[name removed]" for c in r] for r in (named, twin)]
    as_stored = {tuple(r) for r in rec["rows"][1:]}
    assert as_stored == {tuple(r) for r in redacted}
    assert rec["rows"][0] == header
    assert rec["row_keys"][1:] == key_rows(header, redacted, "content")[1]


def test_short_row_error_does_not_carry_the_name(run):
    out, errors = run({URL: page(*ROWS, ("F9", "05/02/2024", "Joe Bloggs", "Short row"))})
    [error] = [e for e in errors if e["error_type"] == "RowLengthMismatch"]
    assert "F9" in error["context"]["cells"] and "05/02/2024" in error["context"]["cells"]
    assert "Joe Bloggs" not in json.dumps([out, errors])


def test_real_fixture_withholds_unusual_values(run):
    out, errors = run({URL: (FIXTURES / "phecc.html").read_text()})
    requesters = cells(out[URL], REQUESTER)
    assert requesters.count("[name removed]") == 4  # "Client*" and "Bus/Int Group", twice each
    assert set(requesters) == {"Other", "Client", "Journalist", "[name removed]"}


@pytest.mark.parametrize("value", [
    "Journalist / Joe Bloggs", "Joe Bloggs / Journalist", "Journalist/", "Other / Joe Bloggs Non-Personal",
])
def test_category_with_anything_else_is_withheld(run, value):
    out, errors = run({URL: page(*ROWS, ("F4", "04/02/2024", value, "Payroll records", "Granted"))})
    assert "[name removed]" in cells(out[URL], REQUESTER)
    assert value not in json.dumps([out, errors])


@pytest.mark.parametrize("value", [
    "Member of Business/Interest Group", "Business / Interest Group", "Journalist / Iriseoir",
    "Journalist / Media", "Journalist.", "Journalist Non-Personal",
])
def test_wholly_known_value_stays(run, value):
    out, _ = run({URL: page(("F4", "04/02/2024", value, "Payroll records", "Granted"))})
    assert cells(out[URL], REQUESTER) == [value]


def test_short_row_error_withholds_category_with_a_name(run):
    out, errors = run({URL: page(*ROWS, ("F9", "05/02/2024", "Journalist / Joe Bloggs", "Short row"))})
    assert "RowLengthMismatch" in types(errors)
    assert "Joe Bloggs" not in json.dumps([out, errors])


# 4.2 holds ----------------------------------------------------------------

def first(run, *rows, **kwargs):
    out, errors = run({URL: page(*(rows or ROWS))}, **kwargs)
    return out[URL]


def assert_held(out, errors, previous):
    assert out[URL] == {**previous, "held": True}
    [held] = [e for e in errors if e["error_type"] == "HtmlLogHeld"]
    assert held["context"]["public_body_id"] == BODY and held["context"]["file_url"] == URL
    return held["context"]


def test_first_run_without_previous_record_is_not_held(run):
    out, errors = run({URL: page(*ROWS)})
    assert len(out[URL]["rows"]) == 4 and "HtmlLogHeld" not in types(errors)


def test_removed_row_holds_the_page(run):
    previous = first(run)
    new = ("F4", "04/02/2024", "Other", "A new request", "Granted")
    out, errors = run({URL: page(ROWS[0], ROWS[1], new)}, previous=[previous])
    context = assert_held(out, errors, previous)
    [missing] = context["missing"]
    assert missing["key"] == key_of(previous, "Correspondence with the Department")
    assert missing["description"] == "Correspondence with the Department"
    assert [r["description"] for r in context["new"]] == ["A new request"]


@pytest.mark.parametrize("force", [False, True])
@pytest.mark.parametrize("saved", [False, True], ids=["before_append", "after_append"])
def test_hold_survives_a_crash_and_resume(run, tmp_path, monkeypatch, force, saved):
    """main() compares with output.json, which a crashed run leaves as it was."""
    import sys
    from steps.transform_disclosure_files import process as step
    previous = first(run)
    output = tmp_path / "transform_disclosure_files" / "output.json"
    published = output.read_bytes()
    page_cache_path(tmp_path / "verify_disclosure_files" / "cache", URL).write_text(
        page(*ROWS[:2]), encoding="utf-8")
    source = tmp_path / "input.json"
    source.write_text(json.dumps({"results": [record()]}))
    (tmp_path / "dirty_ids.json").write_text(json.dumps([BODY]))
    monkeypatch.setattr(step, "__file__", str(output.parent / "process.py"))
    monkeypatch.setattr(step, "load_pipeline_html_logs", lambda _: {BODY: entry()})
    real = IncrementalWriter.append

    def crash(self, records):
        if saved:
            real(self, records)
        raise KeyboardInterrupt

    argv = ["process.py", "--input", str(source), "--output", str(output)]
    monkeypatch.setattr(sys, "argv", argv + (["--force"] if force else []))
    with monkeypatch.context() as patch:
        patch.setattr(IncrementalWriter, "append", crash)
        with pytest.raises(KeyboardInterrupt):
            step.main()
    assert output.read_bytes() == published

    monkeypatch.setattr(sys, "argv", argv)
    step.main()
    out = {r["file_url"]: r for r in json.loads(output.read_text())["results"]}
    assert_held(out, json.loads((output.parent / "errors.json").read_text()), previous)


def test_reworded_description_holds_the_page(run):
    previous = first(run)
    reworded = (*ROWS[2][:3], "Correspondence with the Department of Health", ROWS[2][4])
    out, errors = run({URL: page(ROWS[0], ROWS[1], reworded)}, previous=[previous])
    assert_held(out, errors, previous)


def test_added_row_and_new_decision_are_not_held(run):
    previous = first(run)
    decided = (*ROWS[1][:4], "Part Granted")
    new = ("F4", "04/02/2024", "Other", "A new request", "Granted")
    out, errors = run({URL: page(ROWS[0], decided, ROWS[2], new)}, previous=[previous])
    assert "held" not in out[URL] and len(out[URL]["rows"]) == 5
    assert set(previous["row_keys"]) <= set(out[URL]["row_keys"])


def test_missing_cached_page_holds(run):
    previous = first(run)
    out, errors = run({URL: None}, previous=[previous])
    assert_held(out, errors, previous)
    assert "CachedPageMissing" in out_reason(errors)


def out_reason(errors):
    return " ".join(e["context"].get("reason", "") for e in errors)


def test_no_log_table_holds(run):
    previous = first(run)
    out, errors = run({URL: "<html><body><p>Moved</p></body></html>"}, previous=[previous])
    assert_held(out, errors, previous)
    assert "NoLogTable" in types(errors)


def test_merged_cells_hold(run):
    previous = first(run)
    merged = page(*ROWS).replace("<td>Granted</td>", '<td rowspan="2">Granted</td>', 1)
    out, errors = run({URL: merged}, previous=[previous])
    assert_held(out, errors, previous)


def test_forced_run_still_compares_with_previous(run):
    previous = first(run)
    out, errors = run({URL: page(ROWS[0])}, previous=[previous], force=True)
    assert_held(out, errors, previous)


def test_hold_with_nothing_published_emits_no_record(run):
    out, errors = run({URL: None})
    assert out == {} and "HtmlLogHeld" in types(errors)


def test_held_page_stays_held_and_logs_once_per_run(run):
    previous = first(run)
    out, _ = run({URL: page(ROWS[0])}, previous=[previous])
    again, errors = run({URL: page(ROWS[0])}, previous=[out[URL]], config=entry())
    assert again[URL] == out[URL]
    assert types(errors).count("HtmlLogHeld") == 1


def test_previous_page_missing_from_input_is_kept(run):
    previous = first(run)
    out, errors = run({}, previous=[previous], items=[])
    assert out[URL] == previous and "HtmlLogPageMissing" in types(errors)


def test_retired_page_is_dropped_not_held(run):
    previous = first(run)
    out, errors = run({}, entry(retired_pages=[URL]), previous=[previous], items=[])
    assert out == {} and "HtmlLogHeld" not in types(errors)


def test_delisted_body_is_not_carried_over(run, tmp_path):
    previous = {**first(run), "public_body_id": 999}
    out, _ = run({}, previous=[previous], items=[])
    assert out == {}


def test_scoped_run_leaves_other_bodies_alone(tmp_path, run):
    previous = first(run)
    other = {**previous, "public_body_id": 1349, "file_url": OTHER_URL}
    step_dir = tmp_path / "transform_disclosure_files"
    (step_dir / "output.json").write_text(json.dumps({"results": [other, previous]}))
    writer = IncrementalWriter(step_dir / "output.json", "transform_disclosure_files",
                               key_field="file_url", force=True, target_public_body=BODY,
                               record_completed_at=False)
    page_cache_path(tmp_path / "verify_disclosure_files" / "cache", URL).write_text(page(*ROWS))
    process({"results": [record()]}, step_dir, writer,
            html_logs={BODY: entry(), 1349: entry()}, previous=[previous])
    writer.finalize()
    out = json.loads((step_dir / "output.json").read_text())["results"]
    assert out[0] == other and [r["public_body_id"] for r in out] == [1349, BODY]


def test_second_run_is_unchanged(run):
    previous = first(run)
    out, errors = run({URL: page(*ROWS)}, previous=[previous])
    assert out[URL] == previous and "HtmlLogHeld" not in types(errors)


# 4.3 aliases and removals --------------------------------------------------

REWORDED = (*ROWS[2][:3], "Correspondence with the Department of Health", ROWS[2][4])


def new_key(run, row):
    out, _ = run({URL: page(row)})
    return out[URL]["row_keys"][1]


def test_alias_keeps_the_old_id_with_the_new_text(run):
    previous = first(run)
    old = key_of(previous, ROWS[2][3])
    config = entry(row_aliases={new_key(run, REWORDED): old})
    out, errors = run({URL: page(ROWS[0], ROWS[1], REWORDED)}, config, previous=[previous])
    rec = out[URL]
    assert "held" not in rec and key_of(rec, REWORDED[3]) == old
    assert html_row_id(URL, key_of(rec, REWORDED[3])) == html_row_id(URL, old)
    assert errors == []
    # and the next run, with the same list, changes nothing
    again, errors = run({URL: page(ROWS[0], ROWS[1], REWORDED)}, config, previous=[rec])
    assert again[URL] == rec and errors == []


def test_removed_row_is_released(run):
    previous = first(run)
    config = entry(removed_rows=[key_of(previous, ROWS[2][3])])
    out, errors = run({URL: page(ROWS[0], ROWS[1])}, config, previous=[previous])
    rec = out[URL]
    assert "held" not in rec and len(rec["rows"]) == 3 and errors == []
    again, errors = run({URL: page(ROWS[0], ROWS[1])}, config, previous=[rec])
    assert again[URL] == rec and errors == []  # the applied entry is not "unmatched" later


@pytest.mark.parametrize("setting, error", [
    ({"removed_rows": ["content:nothing"]}, "HtmlRemovedRowUnmatched"),
    ({"row_aliases": {"content:nothing": "content:alsonothing"}}, "HtmlRowAliasUnmatched"),
])
def test_entry_that_matches_nothing_is_an_error(run, setting, error):
    previous = first(run)
    out, errors = run({URL: page(*ROWS)}, entry(**setting), previous=[previous])
    assert error in types(errors)


def test_alias_to_an_unknown_old_key_is_not_applied(run):
    previous = first(run)
    config = entry(row_aliases={new_key(run, REWORDED): "content:typo"})
    out, errors = run({URL: page(ROWS[0], ROWS[1], REWORDED)}, config, previous=[previous])
    assert_held(out, errors, previous)
    assert "HtmlRowAliasUnmatched" in types(errors)


def test_alias_that_would_give_two_rows_one_key_holds(run):
    previous = first(run)
    config = entry(row_aliases={new_key(run, REWORDED): key_of(previous, ROWS[2][3])})
    out, errors = run({URL: page(*ROWS, REWORDED)}, config, previous=[previous])
    assert_held(out, errors, previous)


def test_good_alias_is_not_reported_when_the_page_is_held_for_another_row(run):
    previous = first(run)
    config = entry(row_aliases={new_key(run, REWORDED): key_of(previous, ROWS[2][3])})
    out, errors = run({URL: page(ROWS[0], REWORDED)}, config, previous=[previous])
    assert_held(out, errors, previous)
    assert "HtmlRowAliasUnmatched" not in types(errors)


# 4.4 repeats across pages --------------------------------------------------

def test_ccpc_request_on_a_new_url_is_published_once(run):
    html = (FIXTURES / "ccpc_2025.html").read_text()
    old_url, new_url = "https://phecc.ie/z-2025", "https://phecc.ie/a-2025-q4"
    out, _ = run({old_url: html})
    previous = out[old_url]
    # The new URL sorts first: the page that had the rows first still keeps them
    out, errors = run({old_url: html, new_url: html}, previous=[previous], config=entry())
    assert out[old_url] == previous
    assert out[new_url]["rows"][1:] == [] and out[new_url]["row_keys"] == [None]
    assert types(errors).count("DuplicateAcrossHtmlPages") == len(previous["rows"]) - 1


def test_first_run_keeps_repeats_on_one_page_only(run):
    out, errors = run({URL: page(*ROWS), OTHER_URL: page(ROWS[0])})
    assert len(out[URL]["rows"]) + len(out[OTHER_URL]["rows"]) == 3 + 2
    assert types(errors) == ["DuplicateAcrossHtmlPages"]


def test_same_reference_number_for_another_request_is_kept(run):
    """Fiosrú numbers each year's page 1, 2, 3."""
    a = ("1", "10/01/2024", "Other", "Information relating to a file", "Granted")
    b = ("1", "09/01/2025", "Other", "Information relating to a file", "Granted")
    out, errors = run({URL: page(a), OTHER_URL: page(b)}, entry(identity="reference"))
    assert len(out[URL]["rows"]) == len(out[OTHER_URL]["rows"]) == 2
    assert errors == []


# Rollback -------------------------------------------------------------------

def scoped_main(tmp_path, monkeypatch, committed, listing):
    """main() for one body that no longer has any input record."""
    from steps.transform_disclosure_files import process as step

    step_dir = tmp_path / "transform_disclosure_files"
    step_dir.mkdir()
    (tmp_path / "find_disclosure_files").mkdir()
    (tmp_path / "find_disclosure_files" / "html_logs.json").write_text(json.dumps(listing))
    (tmp_path / "find_public_bodies").mkdir()
    (tmp_path / "find_public_bodies" / "output.json").write_text(
        json.dumps({"public_bodies": [{"public_body_id": BODY}]}))
    output = step_dir / "output.json"
    output.write_text(json.dumps({"metadata": {}, "results": committed}))
    source = tmp_path / "input.json"
    source.write_text(json.dumps({"results": [record(OTHER_URL, body=1)]}))
    monkeypatch.setattr(step, "__file__", str(step_dir / "process.py"))
    monkeypatch.setattr("sys.argv", ["process.py", "--input", str(source), "--output", str(output),
                                     "--force", "--public-body", str(BODY)])
    try:
        step.main()
    except SystemExit as stop:
        assert stop.code == 0
    return json.loads(output.read_text())["results"]


IGNORED = {str(BODY): {"action": "ignore", "reason": "rolled back"}}
PAGE_RECORD = {**record(), "rows": [["Request Description"], ["x"]], "row_keys": [None, "content:x"]}
OTHER_RECORD = {**record(OTHER_URL, body=1), "rows": [], "row_keys": []}


def test_ignored_body_with_no_input_loses_its_page_records(tmp_path, monkeypatch):
    out = scoped_main(tmp_path, monkeypatch, [PAGE_RECORD, OTHER_RECORD], IGNORED)
    assert out == [OTHER_RECORD]


@pytest.mark.parametrize("committed, listing", [
    ([PAGE_RECORD], {str(BODY): entry()}),  # still listed: nothing may be lost
    ([{**PAGE_RECORD, "file_type": "pdf"}], IGNORED),  # files: as before
])
def test_no_input_otherwise_changes_nothing(tmp_path, monkeypatch, committed, listing):
    assert scoped_main(tmp_path, monkeypatch, committed, listing) == committed


# decision text --------------------------------------------------------------

UNKNOWN = ["sent to Joe for comment 10/03/21, stats from Ann 12/3/21", "12/03/2021", "44267"]


@pytest.mark.parametrize("value", UNKNOWN)
def test_unrecognised_decision_is_withheld_and_recorded(run, value):
    out, errors = run({URL: page(*ROWS, ("F4", "04/02/2024", "Other", "Payroll records", value))},
                      entry(identity="reference"))
    rec = out[URL]
    assert sorted(cells(rec, DECISION), key=str) == ["Granted", "Granted", None, "Refused"]
    key = key_of(rec, "Payroll records")
    assert rec["withheld_decision_keys"] == [key]
    [error] = [e for e in errors if e["error_type"] == "HtmlDecisionWithheld"]
    assert error["context"]["key"] == key and error["context"]["reference"] == "F4"
    assert error["context"]["file_url"] == URL
    assert value not in json.dumps([out, errors])


def test_blank_and_recognised_decisions_are_unchanged(run):
    out, errors = run({URL: page(*ROWS, ("F4", "04/02/2024", "Other", "Payroll records", ""))})
    assert sorted(cells(out[URL], DECISION), key=str) == ["Granted", "Granted", None, "Refused"]
    assert "withheld_decision_keys" not in out[URL] and errors == []


def test_changed_withheld_text_changes_no_key_and_does_not_hold(run):
    """Two rows alike but for the decision are keyed by the whole stored row."""
    twins = lambda text: [("F4", "04/02/2024", "Other", "Payroll records", "Granted"),
                          ("F4", "04/02/2024", "Other", "Payroll records", text)]
    previous = run({URL: page(*twins("sent to Joe"))}, entry(identity="reference"))[0][URL]
    out, errors = run({URL: page(*twins("sent to Ann"))}, entry(identity="reference"),
                      previous=[previous])
    assert out[URL]["row_keys"] == previous["row_keys"] and "HtmlLogHeld" not in types(errors)
