"""Headings and page lines follow Wexford County Council's year files."""
from steps.canonicalize_motions.process import canonicalize_records
from steps.dedupe_minutes_files.process import dedupe_records
from steps.resolve_meeting_date.process import resolve_records
from steps.resolve_meeting_date.yearbook import split_yearbook

DATES = [("10th January", "2011-01-10", "10.01.11"), ("14th February", "2011-02-14", "14.02.11"),
         ("14th March", "2011-03-14", "14.03.11"), ("11th April", "2011-04-11", "11.04.11"),
         ("9th May", "2011-05-09", "09.05.11")]
SAME = "That the report be noted by the members of the council today."


def _meeting(day, page, body, kind=""):
    return (f"County Council Meeting {page}\nMinutes of {kind}Meeting of Wexford County Council\n"
            f"Held on Monday, {day}, 2011 at 2.30 p.m.\n{body}\n")


def _record(bodies, motions, dates=DATES):
    text = "".join(_meeting(d[0], d[2], b) for d, b in zip(dates, bodies))
    return {"public_body_id": 1873, "file_url": "https://w.ie/CouncilMinutes2011.pdf",
            "link_text": "Council Minutes 2011", "meeting_date": None, "stated_date": "2011-05-09",
            "municipal_district": None, "text": text,
            "motions": [{"motion_text": m, "proposer": None, "seconder": None,
                         "status_label": "carried"} for m in motions]}


BODIES = [f"That motion number {w} be adopted by all members present." for w in
          ("one", "two", "three", "four", "five")]


def _by_date(parts):
    return {p["meeting_date"]: [m["motion_text"] for m in p["motions"]] for p in parts}


def test_each_meeting_becomes_its_own_record():
    parts, errors = split_yearbook(_record(BODIES, BODIES))
    assert errors == []
    assert _by_date(parts) == {d[1]: [b] for d, b in zip(DATES, BODIES)}
    assert all("2011" in p["text"] for p in parts)
    assert len({p["meeting_part"] for p in parts}) == 5


def test_a_file_for_one_meeting_is_not_split():
    record = _record(BODIES[:2], BODIES[:2])   # e.g. it also names last month's minutes
    assert split_yearbook(record) == ([record], [])


def test_repeated_wording_is_placed_by_the_motions_around_it():
    bodies = [b + "\n" + SAME for b in BODIES]
    parts, errors = split_yearbook(_record(bodies, [*BODIES[:2], SAME, *BODIES[2:], SAME]))
    assert errors == []
    assert _by_date(parts)["2011-02-14"] == [BODIES[1], SAME]
    assert _by_date(parts)["2011-05-09"] == [BODIES[4], SAME]


def test_repeated_wording_that_fits_two_meetings_is_not_guessed():
    bodies = [b + "\n" + SAME for b in BODIES]
    parts, errors = split_yearbook(_record(bodies, [BODIES[0], SAME, *BODIES[2:]]))
    assert [e["error_type"] for e in errors] == ["UnplacedMotion"]
    assert SAME not in sum(_by_date(parts).values(), [])


def test_motion_not_found_is_placed_only_inside_one_meeting():
    two = "That a second motion in this meeting also be adopted by members."
    bodies = [BODIES[0] + "\n" + two, *BODIES[1:]]
    lost = "Words that are not in the file."
    inside, errors = split_yearbook(_record(bodies, [BODIES[0], lost, two, *BODIES[1:]]))
    assert errors == [] and _by_date(inside)["2011-01-10"] == [BODIES[0], lost, two]
    _, errors = split_yearbook(_record(bodies, [BODIES[0], two, lost, *BODIES[1:]]))
    assert [e["error_type"] for e in errors] == ["UnplacedMotion"]


def test_meeting_whose_page_lines_show_another_date_is_held():
    bodies = list(BODIES)
    bodies[1] += "\nCounty Council Meeting 18.02.11\nmore text"
    parts, errors = split_yearbook(_record(bodies, BODIES))
    assert "2011-02-14" not in _by_date(parts) and len(parts) == 4
    assert [e["error_type"] for e in errors] == ["MissedMeetingHeading"]


def test_unusual_headings_are_found():
    record = _record(BODIES, BODIES)
    record["text"] = record["text"].replace(
        "Minutes of Meeting of Wexford", "Minutes of adjourned Meeting of Wexford", 1).replace(
        "Minutes of Meeting of Wexford", "Minutes of Meeting of Annual Meeting of Wexford", 1)
    assert len(split_yearbook(record)[0]) == 5


def test_split_meetings_survive_the_later_steps_with_their_own_ids():
    resolved, errors = resolve_records([_record(BODIES, BODIES)])
    kept, dropped = dedupe_records(resolved)
    assert (errors, dropped, len(kept)) == ([], [], 5)
    motions, _ = canonicalize_records(kept, {"1873": {"slug": "wexford", "name": "Wexford"}})
    assert [m["motion_id"] for m in motions] == [f"wexford/{d[1]}/m001" for d in DATES]


def test_page_line_above_the_next_heading_belongs_to_the_next_meeting():
    record = _record(BODIES, BODIES)
    record["text"] = record["text"].replace("\nMinutes of Meeting", "\nWEXFORD COUNTY COUNCIL\nMinutes of Meeting")
    parts, errors = split_yearbook(record)
    assert (len(parts), errors) == (5, [])


def test_the_same_minutes_printed_twice_count_once():
    body = BODIES[1] + " " + " ".join(f"word{i}" for i in range(80))
    record = _record([BODIES[0], body, body, *BODIES[2:]], BODIES,
                     [DATES[0], DATES[1], DATES[1], *DATES[2:]])
    parts, errors = split_yearbook(record)
    assert errors == [] and [p["meeting_date"] for p in parts] == [d[1] for d in DATES]
    assert parts[1]["motions"][0]["motion_text"] == BODIES[1]
