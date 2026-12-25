import pytest

from steps.dedupe_minutes_files.process import dedupe_records

BODY = 1342
TEXT = ("Minutes of the Monthly Meeting of Galway County Council held on 22 June 2026. "
        "Present: the Cathaoirleach and members. ") * 20


def _rec(url, text=TEXT, motions=1, body=BODY):
    return {"public_body_id": body, "file_url": url, "text": text,
            "municipal_district": None, "motions": [{"motion_text": f"m{i}"} for i in range(motions)]}


def _urls(records):
    return [r["file_url"] for r in records]


def test_distinct_files_are_kept():
    a = _rec("https://x.ie/2026-07/a.pdf", text=TEXT)
    b = _rec("https://x.ie/2026-07/b.pdf", text="Something else entirely. " * 40)
    kept, dropped = dedupe_records([a, b])
    assert _urls(kept) == _urls([a, b])
    assert dropped == []


def test_same_url_keeps_the_fuller_extraction():
    a = _rec("https://x.ie/m.pdf", motions=10)
    b = _rec("https://x.ie/m.pdf", motions=14)
    kept, dropped = dedupe_records([a, b])
    assert kept == [b]
    assert dropped[0]["error_type"] == "DuplicateDocument"
    assert dropped[0]["context"]["kept_file_url"] == "https://x.ie/m.pdf"


def test_reupload_with_same_name_keeps_the_later_upload_month():
    old = _rec("https://www.galway.ie/sites/default/files/2026-07/Minutes%2022.06.2026.pdf")
    new = _rec("https://www.galway.ie/sites/default/files/2026-09/Minutes%2022.06.2026.pdf",
               text=TEXT + " Signed by the Cathaoirleach.")
    kept, dropped = dedupe_records([old, new])
    assert kept == [new]
    assert dropped[0]["context"]["file_url"] == old["file_url"]


def test_drupal_suffix_marks_the_later_upload():
    a = _rec("https://meath.ie/2019-07/03-2014%20-%20March%20Minutes.pdf")
    b = _rec("https://meath.ie/2019-07/03-2014%20-%20March%20Minutes_0.pdf")
    kept, _ = dedupe_records([b, a])
    assert kept == [b]


def test_same_name_with_different_text_is_not_a_duplicate():
    council = _rec("https://www.galway.ie/2026-06/Minutes%2015.06.2026.pdf")
    spc = _rec("https://www.galway.ie/2026-07/Minutes%2015.06.2026.pdf",
               text="MINUTES OF THE PHYSICAL DEVELOPMENT SPC HYBRID MEETING " * 30)
    kept, dropped = dedupe_records([council, spc])
    assert len(kept) == 2 and dropped == []


def test_identical_text_under_different_names_is_a_duplicate():
    a = _rec("https://agenda.mayo.ie/FilesUpLoaded/2023951224DraftMinutes.pdf")
    b = _rec("https://agenda.mayo.ie/FilesUpLoaded/2023951226DraftMinutes.pdf")
    kept, _ = dedupe_records([a, b])
    assert kept == [b]


def test_short_or_empty_text_never_matches_by_text():
    a = _rec("https://x.ie/a.pdf", text="")
    b = _rec("https://x.ie/b.pdf", text="")
    kept, _ = dedupe_records([a, b])
    assert len(kept) == 2


def test_duplicates_across_bodies_are_kept():
    a = _rec("https://x.ie/m.pdf", body=1)
    b = _rec("https://x.ie/m.pdf", body=2)
    kept, _ = dedupe_records([a, b])
    assert len(kept) == 2


def test_transitive_group_keeps_one():
    a = _rec("https://x.ie/2026-01/m.pdf", motions=1)
    b = _rec("https://x.ie/2026-01/m.pdf", motions=2)        # same URL as a
    c = _rec("https://x.ie/2026-03/other-name.pdf")           # same text as b
    kept, dropped = dedupe_records([a, b, c])
    assert kept == [c]
    assert len(dropped) == 2


def test_input_order_is_preserved_for_kept_records():
    recs = [_rec(f"https://x.ie/{i}.pdf", text=f"doc {i} " * 100) for i in range(5)]
    kept, _ = dedupe_records(list(reversed(recs)))
    assert _urls(kept) == _urls(list(reversed(recs)))


def test_body_scope_filters_other_bodies():
    a = _rec("https://x.ie/a.pdf", body=1)
    b = _rec("https://x.ie/b.pdf", body=2, text="other " * 100)
    kept, _ = dedupe_records([a, b], body_id=2)
    assert kept == [b]


def test_run_writes_duplicates_to_metadata_not_errors(tmp_path):
    import json
    from steps.dedupe_minutes_files.process import run
    src = tmp_path / "in.json"
    src.write_text(json.dumps({"metadata": {}, "results": [
        _rec("https://x.ie/m.pdf", motions=1), _rec("https://x.ie/m.pdf", motions=2)]}))
    out = tmp_path / "out.json"
    assert run(src, out, tmp_path) == (1, 1)
    meta = json.loads(out.read_text())["metadata"]
    assert meta["duplicates_dropped"] == 1
    assert meta["duplicates"][0]["error_type"] == "DuplicateDocument"
    assert json.loads((tmp_path / "errors.json").read_text()) == []


def test_meetings_split_from_one_file_are_never_copies_of_each_other():
    # Wexford's 2008 file repeats part of the March minutes in the April ones.
    text = " ".join(f"word{i}" for i in range(400))
    base = {"public_body_id": 1873, "file_url": "https://w.ie/CouncilMinutes2008.pdf", "motions": []}
    parts = [{**base, "text": text + " march", "meeting_part": 3},
             {**base, "text": text + " april", "meeting_part": 4}]
    assert dedupe_records(parts) == (parts, [])


@pytest.mark.parametrize("force,bodies", [(False, [1, 2]), (True, [2])])
def test_scoped_run_merges_notes_like_records(tmp_path, force, bodies):
    import json
    from steps.dedupe_minutes_files.process import run
    src = tmp_path / "in.json"
    src.write_text(json.dumps({"metadata": {}, "results": [
        _rec(f"https://x.ie/{body}.pdf", body=body, motions=n, text=f"body {body} " * 100)
        for body in (1, 2) for n in (1, 2)]}))
    out = tmp_path / "out.json"
    run(src, out, tmp_path)
    run(src, out, tmp_path, public_body=2, force=force)
    data = json.loads(out.read_text())
    notes = data["metadata"]["duplicates"]
    assert sorted(d["context"]["public_body_id"] for d in notes) == bodies
    assert sorted(r["public_body_id"] for r in data["results"]) == bodies
    assert data["metadata"]["duplicates_dropped"] == len(bodies)
