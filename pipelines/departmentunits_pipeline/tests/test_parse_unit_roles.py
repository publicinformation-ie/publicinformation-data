import json
from pathlib import Path

import pytest

from steps.parse_unit_roles.process import parse_department, split_title

GRADES = json.loads((Path(__file__).parents[1] / "steps/parse_unit_roles/grades.json").read_text())


@pytest.mark.parametrize("title,expected", [
    ("Principal Officer, Airports Division", ("Principal Officer", "Airports Division")),
    ("A/Principal Officer - International", ("Principal Officer", "International")),
    ("Principal Officer- Procurement & Acquisitions", ("Principal Officer", "Procurement & Acquisitions")),
    ("Principal Officer: Horse and Greyhound Racing", ("Principal Officer", "Horse and Greyhound Racing")),
    ("Principal Officer for Child Benefit", ("Principal Officer", "Child Benefit")),
    ("Principal Officer Animal Welfare Division", ("Principal Officer", "Animal Welfare Division")),
    ("Assistant Secretary with responsibility for the Culture Division", ("Assistant Secretary", "Culture Division")),
    ("Assistant Secretary (Acting) in IRG Implementation Division", ("Assistant Secretary", "IRG Implementation Division")),
    ("Head of Legal Unit", ("Head", "Legal Unit")),
    ("Head of Unit, Shareholding Division", ("Head of Unit", "Shareholding Division")),
    ("Head of Internal Audit (Principal)", ("Head", "Internal Audit")),
    ("Director General of the Irish Prison Service", ("Director General", "Irish Prison Service")),
    ("Principal Officer (PO) at the Permanent Representation", ("Principal Officer", "Permanent Representation")),
    ("Assistant Chief Inspector", ("Assistant Chief Inspector", None)),
    ("NPT/NICC", (None, None)),
    ("Directorate of Things", (None, None)),
    ("Chief Information Officer and Payments", (None, None)),
])
def test_split_title(title, expected):
    assert split_title(title, GRADES) == expected


def heading(text, level=2):
    return {"kind": "heading", "level": level, "text": text}


def role(title):
    return {"kind": "role", "title": title, "role_url": "https://www.gov.ie/en/x/roles/r/"}


MARK = {"kind": "direct_reports"}


def capture(*blocks, held_back=()):
    return {"page_url": "https://www.gov.ie/en/x/who/", "source_updated": "2026-11-26",
            "retrieved": "2026-12-28", "blocks": list(blocks), "held_back": list(held_back)}


BANKING = capture(
    heading("Assistant Secretary, Banking Division"),
    role("Assistant Secretary General with responsibility for Banking"),
    MARK,
    role("Principal Officer, Banking Policy"),
)


def positions(roles):
    return [(r["position"], r["unit_name"], r["section"]) for r in roles]


def test_head_takes_section_name_whatever_its_wording():
    roles, errors = parse_department(BANKING, 1, GRADES)
    assert errors == []
    assert positions(roles) == [
        ("head", "Banking Division", "Banking Division"),
        ("report", "Banking Policy", "Banking Division"),
    ]
    assert roles[0]["role_key"] == "1:1" and roles[0]["source_url"].endswith("/who/")


def test_secretary_general_is_excluded_and_reports_are_top_level():
    c = capture(heading("Deputy Secretary General"), role("Deputy Secretary General"), MARK,
                role("Counsellor, Trade"))
    roles, errors = parse_department(c, 1, GRADES)
    assert errors == []
    assert positions(roles) == [("department", None, ""), ("report", "Trade", "")]


def test_deputy_secretary_with_a_division_is_a_unit():
    c = capture(heading("Deputy Secretary, Criminal Justice"), role("Deputy Secretary, Criminal Justice"),
                MARK, role("Principal Officer, Policing"))
    roles, _ = parse_department(c, 1, GRADES)
    assert positions(roles)[0] == ("head", "Criminal Justice", "Criminal Justice")
    assert positions(roles)[1] == ("report", "Policing", "Criminal Justice")


def test_without_marker_grouped_roles_are_reports():
    c = capture(heading("Economic Division"), role("Assistant Secretary, Economy"),
                role("Principal Officer, Trade"))
    roles, errors = parse_department(c, 1, GRADES)
    assert errors == []
    assert positions(roles) == [("head", "Economic Division", "Economic Division"),
                                ("report", "Trade", "Economic Division")]


def test_bare_grade_subheading_keeps_section_and_agencies_splits_it():
    c = capture(heading("Heritage Division"), heading("Assistant Secretary", 3),
                role("Assistant Secretary"), MARK, role("Principal Officer, Nature"),
                heading("Agencies"), heading("Irish Prison Service", 4),
                role("Director General of the Irish Prison Service"), role("Principal Officer, Estates"))
    roles, errors = parse_department(c, 1, GRADES)
    assert errors == []
    assert [r["section"] for r in roles] == ["Heritage Division"] * 2 + ["Irish Prison Service"] * 2
    assert positions(roles)[3] == ("report", "Estates", "Irish Prison Service")


@pytest.mark.parametrize("blocks,error_type,title", [
    ([heading("Planning Division"), role("Assistant Secretary"), MARK, role("Assistant Chief Inspector")],
     "no_unit_in_title", "Assistant Chief Inspector"),
    ([heading("Planning Division"), role("Assistant Secretary"), MARK, role("NPT/NICC")],
     "unknown_grade", "NPT/NICC"),
    ([heading("Chief Veterinary Officer"), role("Chief Veterinary Officer")],
     "heading_names_no_unit", "Chief Veterinary Officer"),
    ([heading("Planning Division"), heading("Special Projects", 3), role("Principal Officer, Sites")],
     "nested_heading", "Principal Officer, Sites"),
])
def test_error_types(blocks, error_type, title):
    _, errors = parse_department(capture(*blocks), 1, GRADES)
    assert [(e["error_type"], e["context"]["title"]) for e in errors] == [(error_type, title)]
    assert errors[0]["context"]["public_body_id"] == 1


def test_held_back_entries_become_errors():
    c = capture(heading("Planning Division"), role("Principal Officer, Sites"),
                held_back=[{"reason": "names_official", "role_url": "u"},
                           {"reason": "no_role_title", "role_url": None}])
    _, errors = parse_department(c, 1, GRADES)
    assert [e["error_type"] for e in errors] == ["names_official", "no_role_title"]


def test_every_role_is_accounted_for():
    mixed = capture(heading("Secretary General"), role("Secretary General"),
                    heading("Planning Division"), role("Assistant Secretary"), MARK,
                    role("NPT/NICC"), role("Principal Officer, Sites"), role("Assistant Chief Inspector"),
                    heading("Chief Veterinary Officer"), role("Chief Veterinary Officer"), MARK,
                    role("Principal Officer, Animals"))
    roles, errors = parse_department(mixed, 1, GRADES)
    assert len(roles) + len(errors) == sum(b["kind"] == "role" for b in mixed["blocks"])


def test_unparsed_roles_are_passed_on_not_logged_as_errors(tmp_path, monkeypatch):
    """resolve_units logs what no override settles; logging here would count them twice."""
    from steps.parse_unit_roles import process

    logged = []
    monkeypatch.setattr(process, "append_errors", lambda step_dir, errors: logged.extend(errors), raising=False)
    monkeypatch.setattr(process, "write_status", lambda *a: None)
    monkeypatch.setattr("sys.argv", ["process.py", "--output", str(tmp_path / "output.json"), "--force"])
    process.main()
    assert logged == []
    assert json.loads((tmp_path / "output.json").read_text())["unresolved"]


@pytest.mark.parametrize("title,expected", [
    ("Deputy Head of Unit, Shareholding Division", ("Deputy Head of Unit", "Shareholding Division")),
    ("Principal Officer Principal Officer, Child Protection", ("Principal Officer", "Child Protection")),
    ("Principal Officer, Head ICT", ("Principal Officer", "ICT")),
    ("Principal Officer, Head of Human Resources", ("Principal Officer", "Human Resources")),
])
def test_grades_are_not_left_in_unit_names(title, expected):
    assert split_title(title, GRADES) == expected


def test_second_post_above_the_marker_keeps_its_own_unit():
    c = capture(heading("Head of Laboratories, One Health"), role("Head of Legislation, One Health"),
                role("Head of Laboratories, One Health"), MARK, role("Principal Officer, Virology"))
    roles, errors = parse_department(c, 1, GRADES)
    assert errors == []
    assert positions(roles)[:2] == [("report", "Legislation, One Health", "Laboratories, One Health"),
                                    ("head", "Laboratories, One Health", "Laboratories, One Health")]


def test_a_shared_holders_post_from_another_section_gains_no_parent():
    c = capture(heading("Deputy Secretary, Civil Justice"), role("Deputy Secretary, Civil Justice"),
                role("Head of European Affairs"), MARK, role("Principal Officer, Courts"),
                heading("Head of European Affairs"), role("Deputy Secretary, Civil Justice"),
                role("Head of European Affairs"), MARK, role("Principal Officer, EU"))
    roles, _ = parse_department(c, 1, GRADES)
    heads = [(r["position"], r["unit_name"], r["section"]) for r in roles if r["position"] != "report"]
    assert heads == [("head", "Civil Justice", "Civil Justice"), ("head", "European Affairs", "European Affairs"),
                     ("head", "Civil Justice", "Civil Justice"), ("head", "European Affairs", "European Affairs")]


def test_unmarked_list_first_post_with_its_own_unit_is_not_swallowed():
    c = capture(heading("Office of Procurement"), role("Assistant Secretary, Sourcing, Office of Procurement"),
                role("Principal Officer, Policy"))
    roles, _ = parse_department(c, 1, GRADES)
    assert positions(roles)[0] == ("report", "Sourcing, Office of Procurement", "Office of Procurement")
