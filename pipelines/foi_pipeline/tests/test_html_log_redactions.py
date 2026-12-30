"""html_logs.json ``decisions`` and ``redactions``: per-body wordings, and names in descriptions.

Every name here is invented.
"""
import hashlib
import json
from pathlib import Path

import pytest

from lib.html_log_tables import HtmlLogConfigError, extract_page, load_html_logs
from lib.status_map import canonicalize_status
from lib.redaction_key import fingerprint
from steps.transform_disclosure_files.html_pages import apply_decisions, redact_html_rows, withhold_decisions
from tests.test_html_log_transform import (  # noqa: F401  (run is a fixture)
    BODY, DECISION, DESC, FIXTURES, OTHER_URL, URL, cells, entry, key_of, page, run, types,
)

NAME = "Zebedee Quill"
MINE = ("F4", "04/02/2024", "Other", f"Records about {NAME} and staff", "Granted")
PLAIN = ("F1", "01/02/2024", "Journalist", "Minutes of council meetings", "Granted")
CLEAN = "Records about [name removed] and staff"


def sha(text):
    return fingerprint(hashlib.sha256(text.encode("utf-8")).hexdigest())


def redaction(run, row=MINE, url=URL, name=NAME, **extra):
    """A correct entry for ``row``; the key is read from a run without redactions."""
    out, _ = run({url: page(row)}, urls=[url])
    text = " ".join(row[3].split())
    start = text.index(name)
    return {"page_url": url, "row_key": out[url]["row_keys"][1], "text_fingerprint": sha(text),
            "spans": [[start, start + len(name)]], "reason": "name", **extra}


def held_reason(errors):
    return " ".join(e["context"]["reason"] for e in errors if e["error_type"] == "HtmlLogHeld")


def leaks(*things):
    return "Zebedee" in json.dumps(things) or "Quill" in json.dumps(things)


# decisions ------------------------------------------------------------------

@pytest.mark.parametrize("value", ["all sent", "  All   SENT "])
def test_listed_wording_is_stored_as_its_status(run, value):
    config = entry(decisions={"All sent": "Part-Granted"})
    out, errors = run({URL: page((*PLAIN[:4], value))}, config)
    assert cells(out[URL], DECISION) == ["Part-Granted"]
    assert "withheld_decision_keys" not in out[URL] and errors == []


@pytest.mark.parametrize("value", ["all sent 12/3", "sent", "44522"])
def test_wording_is_matched_on_the_whole_cell_only(run, value):
    config = entry(decisions={"All sent": "Part-Granted"})
    out, errors = run({URL: page((*PLAIN[:4], value))}, config)
    assert cells(out[URL], DECISION) == [None] and "HtmlDecisionWithheld" in types(errors)


def load(tmp_path, **extra):
    path = tmp_path / "html_logs.json"
    path.write_text(json.dumps({str(BODY): entry(**extra)}))
    return load_html_logs(path, {BODY})


@pytest.mark.parametrize("decisions", [
    {"full": "Given"}, {"full": "granted"}, {"full": None}, {" ": "Granted"},
    {"Full": "Granted", " full ": "Refused"}, ["full"],
])
def test_bad_decisions_stop_the_run(tmp_path, decisions):
    with pytest.raises(HtmlLogConfigError, match=str(BODY)):
        load(tmp_path, decisions=decisions)


GOOD = {"page_url": URL, "row_key": "content:x", "text_fingerprint": "a" * 64,
        "spans": [[0, 3]], "reason": "name"}


@pytest.mark.parametrize("redactions", [
    {}, ["x"], [{**GOOD, "extra": 1}], [{k: v for k, v in GOOD.items() if k != "reason"}],
    [{**GOOD, "text_fingerprint": "abc"}], [{**GOOD, "spans": []}], [{**GOOD, "spans": [[1]]}],
    [{**GOOD, "spans": [["0", "3"]]}], [{**GOOD, "row_key": ""}], [{**GOOD, "field": "x"}],
])
def test_bad_redaction_shape_stops_the_run(tmp_path, redactions):
    with pytest.raises(HtmlLogConfigError, match=str(BODY)):
        load(tmp_path, redactions=redactions)


def test_committed_list_loads_and_leaves_only_unclear_decisions():
    """The wordings in the committed list, on the saved pages."""
    steps = Path(__file__).parents[1] / "steps"
    raw = json.loads((steps / "find_disclosure_files" / "html_logs.json").read_text())
    config = load_html_logs(steps / "find_disclosure_files" / "html_logs.json",
                            {int(k) for k in raw})
    counts = {}
    for body, name in ((1238, "dcu.html"), (1152, "crr.html"), (1349, "gni.html")):
        extract = extract_page((FIXTURES / name).read_text(encoding="utf-8"), config[body])
        rows = redact_html_rows(extract.header, extract.rows, [])
        apply_decisions(extract.header, rows, config[body].get("decisions", {}))
        counts[body] = len(withhold_decisions(extract.header, rows))
    assert counts == {1238: 42, 1152: 0, 1349: 1}
    assert canonicalize_status("No records") == "Refused"


# redactions -----------------------------------------------------------------

def test_name_is_removed_and_the_key_does_not_change(run):
    item = redaction(run)
    plain, _ = run({URL: page(PLAIN, MINE)})
    out, errors = run({URL: page(PLAIN, MINE)}, entry(redactions=[item]), previous=[])
    assert out[URL]["row_keys"] == plain[URL]["row_keys"]
    assert sorted(cells(out[URL], DESC)) == ["Minutes of council meetings", CLEAN]
    assert errors == [] and not leaks(out, errors)


def test_adding_a_redaction_to_a_published_row_keeps_its_id(run):
    item = redaction(run)
    previous = run({URL: page(PLAIN, MINE)})[0][URL]
    out, errors = run({URL: page(PLAIN, MINE)}, entry(redactions=[item]), previous=[previous])
    assert out[URL]["row_keys"] == previous["row_keys"] and "held" not in out[URL]
    again, errors = run({URL: page(PLAIN, MINE)}, entry(redactions=[item]), previous=[out[URL]])
    assert again[URL] == out[URL] and errors == []


def test_one_span_over_everything_withholds_the_description(run):
    text = MINE[3]
    out, errors = run({URL: page(MINE)}, entry(redactions=[redaction(run, spans=[[0, len(text)]])]))
    assert cells(out[URL], DESC) == ["[withheld]"] and "HtmlLogHeld" not in types(errors)


def test_several_spans_and_possessive(run):
    row = (*MINE[:3], "Mail from Zebedee to   Quill's office", "Granted")
    text = " ".join(row[3].split())
    out, _ = run({URL: page(row)})
    item = {**GOOD, "row_key": out[URL]["row_keys"][1], "text_fingerprint": sha(text),
            "spans": [[10, 17], [21, 26]]}
    out, _ = run({URL: page(row)}, entry(redactions=[item]))
    assert cells(out[URL], DESC) == ["Mail from [name removed] to [name removed]'s office"]


@pytest.mark.parametrize("change", [
    {"row_key": "content:nothing"}, {"text_fingerprint": "0" * 64}, {"spans": [[0, 999]]},
    {"spans": [[5, 5]]}, {"spans": [[-1, 3]]}, {"spans": [[0, 5], [4, 8]]},
    {"spans": [[6, 8], [0, 3]]}, {"page_url": OTHER_URL},
])
def test_entry_that_does_not_fit_holds_the_page(run, change):
    item = {**redaction(run), **change}
    out, errors = run({URL: page(PLAIN, MINE)}, entry(redactions=[item]))
    assert out == {} and "HtmlLogHeld" in types(errors)
    assert item["row_key"] in held_reason(errors) and item["page_url"] in held_reason(errors)
    assert not leaks(errors)


def test_two_entries_for_one_row_hold_the_page(run):
    item = redaction(run)
    out, errors = run({URL: page(MINE)}, entry(redactions=[item, item]))
    assert out == {} and "HtmlLogHeld" in types(errors)


def test_edited_description_keeps_the_stored_record_without_the_name(run):
    """Reference row: the key survives an edit, the hash does not."""
    item = redaction(run)
    config = entry(identity="reference", redactions=[])
    previous = run({URL: page(PLAIN, MINE)}, config)[0][URL]
    item["row_key"] = "ref:f4"
    edited = (*MINE[:3], f"All records about {NAME}", "Granted")
    out, errors = run({URL: page(PLAIN, edited)},
                      entry(identity="reference", redactions=[item]), previous=[previous])
    assert out[URL]["held"] is True and out[URL]["row_keys"] == previous["row_keys"]
    assert sorted(cells(out[URL], DESC)) == ["Minutes of council meetings", CLEAN]
    assert not leaks(out, errors)


@pytest.mark.parametrize("html", [None, "<p>moved</p>", page(PLAIN)])
def test_held_page_applies_a_new_redaction_to_the_stored_record(run, html):
    item = redaction(run)
    previous = run({URL: page(PLAIN, MINE)})[0][URL]
    config = entry(redactions=[item])
    out, errors = run({URL: html}, config, previous=[previous])
    assert out[URL]["held"] is True and sorted(cells(out[URL], DESC))[1] == CLEAN
    assert not leaks(out, errors)
    again, errors = run({URL: html}, config, previous=[out[URL]])
    assert again[URL] == out[URL] and not leaks(errors)


def test_stored_text_that_does_not_match_is_withheld_whole(run):
    item = {**redaction(run), "text_fingerprint": "0" * 64}
    previous = run({URL: page(PLAIN, MINE)})[0][URL]
    out, errors = run({URL: page(PLAIN, MINE)}, entry(redactions=[item]), previous=[previous])
    assert sorted(cells(out[URL], DESC)) == ["Minutes of council meetings", "[name removed]"]
    assert "HtmlRedactionWithheldCell" in types(errors) and not leaks(out, errors)


def test_page_missing_from_input_is_scrubbed_too(run):
    item = redaction(run)
    previous = run({URL: page(PLAIN, MINE)})[0][URL]
    out, errors = run({}, entry(redactions=[item]), previous=[previous], items=[])
    assert sorted(cells(out[URL], DESC))[1] == CLEAN and not leaks(out, errors)


def test_stored_row_under_another_key_is_reported(run):
    """A reworded row without a reference: the old wording cannot be found."""
    previous = run({URL: page(PLAIN, MINE)})[0][URL]
    reworded = (*MINE[:3], f"Records about {NAME} only", "Granted")
    item = redaction(run, reworded)
    out, errors = run({URL: page(PLAIN, reworded)}, entry(redactions=[item]), previous=[previous])
    assert out[URL]["held"] is True
    assert "HtmlRedactionNotInStoredRecord" in types(errors) and not leaks(errors)


@pytest.mark.parametrize("rows, config, error", [
    ([MINE, ("F4", "04/02/2024", "Other", f"Records about {NAME}  and staff", "Granted")],
     {}, "DuplicateHtmlRow"),
    ([MINE], {"identity": "reference"}, None),
    ([("", *MINE[1:])], {"identity": "reference"}, "MissingReference"),
    ([MINE, ("F9", "05/02/2024", f"Records about {NAME} and all of the other staff there")],
     {}, "RowLengthMismatch"),
])
def test_no_error_carries_row_text_when_the_body_has_redactions(run, rows, config, error):
    out, _ = run({URL: page(rows[0])}, entry(**config))
    item = {**GOOD, "row_key": out[URL]["row_keys"][1], "text_fingerprint": sha(rows[0][3]),
            "spans": [[14, 27]]}
    out, errors = run({URL: page(*rows)}, entry(redactions=[item], **config))
    assert error is None or error in types(errors)
    assert cells(out[URL], DESC) == [CLEAN] and not leaks(out, errors)


def test_held_descriptions_are_left_out_of_the_log(run):
    previous = run({URL: page(PLAIN, MINE)})[0][URL]
    out, errors = run({URL: page(("F5", "06/02/2024", "Other", f"Letters to {NAME}", "Granted"))},
                      entry(redactions=[redaction(run)]), previous=[previous])
    [held] = [e for e in errors if e["error_type"] == "HtmlLogHeld"]
    assert held["context"]["missing"] and held["context"]["new"]
    assert not leaks(out, errors)


# repeats across pages -------------------------------------------------------

def both(run, first, second, config, **kwargs):
    return run({URL: page(first), OTHER_URL: page(second)}, config, **kwargs)


def test_repeat_of_a_redacted_row_is_not_published_twice_or_unredacted(run):
    item = redaction(run)
    out, errors = both(run, MINE, MINE, entry(redactions=[item]))
    assert cells(out[URL], DESC) + cells(out[OTHER_URL], DESC) == [CLEAN]
    assert not leaks(out, errors)


@pytest.mark.parametrize("twin", [MINE, (*MINE[:3], MINE[3].upper(), "Granted")])
def test_entry_on_the_later_page_also_covers_the_page_that_keeps_the_row(run, twin):
    item = redaction(run, url=OTHER_URL)
    out, errors = both(run, twin, MINE, entry(redactions=[item]))
    assert "zebedee" not in json.dumps([out, errors]).lower()
    assert len(out[URL]["rows"]) + len(out[OTHER_URL]["rows"]) == 3


def test_exact_twin_is_redacted_when_the_listed_page_cannot_be_read(run):
    item = redaction(run)
    out, errors = run({URL: None, OTHER_URL: page(MINE)}, entry(redactions=[item]))
    assert cells(out[OTHER_URL], DESC) == [CLEAN] and not leaks(out, errors)


def test_requests_that_differ_only_in_the_name_are_both_kept(run):
    other = (*MINE[:3], "Records about Ottoline Brack and staff", "Granted")
    items = [redaction(run), redaction(run, other, OTHER_URL, "Ottoline Brack")]
    out, errors = both(run, MINE, other, entry(redactions=items))
    assert cells(out[URL], DESC) == [CLEAN] == cells(out[OTHER_URL], DESC)
    assert "DuplicateAcrossHtmlPages" not in types(errors)
    again, errors = run({URL: page(MINE), OTHER_URL: page(other)}, entry(redactions=items),
                        previous=list(out.values()))
    assert again == out and errors == []


def test_rows_that_would_become_identical_hold_the_page(run):
    """extract_disclosures_deduplicate would drop one of them."""
    other = (*MINE[:3], "Records about Ottoline Brack and staff", "Granted")
    items = [redaction(run), redaction(run, other, URL, "Ottoline Brack")]
    out, errors = run({URL: page(MINE, other)}, entry(redactions=items))
    assert out == {} and "identical" in held_reason(errors) and not leaks(errors)
