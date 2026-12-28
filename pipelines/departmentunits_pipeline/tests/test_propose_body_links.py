import pytest

from steps.propose_body_links.process import propose

TUSLA, EPA, PRISON, HOUSING, DEPT, POBAL, NTA = 10, 11, 12, 13, 14, 15, 16


def body(body_id, name, department=None):
    return {"public_body_id": body_id, "name": name, "government_department_id": department}


BODIES = [body(TUSLA, "Child and Family Agency (Tusla)", 1), body(EPA, "Environmental Protection Agency  (EPA)", 2),
          body(PRISON, "Irish Prison Service", 1), body(HOUSING, "The Housing Agency", 1),
          body(DEPT, "Department of Transport"), body(POBAL, "Pobal", 1), body(NTA, "National Transport Authority", 1)]
SHORT = {"Tusla": TUSLA, "EPA": EPA}
TRANSPORT = ("The Division has responsibility for agency corporate governance including State boards "
             "and CEO appointments.")


def unit(name, urls=()):
    return {"unit_key": f"1/{name}", "department_id": 1, "name": name, "parent_keys": [],
            "role_titles": [f"Principal Officer, {name}"], "role_urls": list(urls),
            "source_url": "page", "retrieved": "2026-12-28"}


def links(proposals):
    return [(x["public_body_id"], x["link_type"]) for x in proposals if x["kind"] == "link"]


@pytest.mark.parametrize("name,body_id,link_type", [
    ("Tusla Governance and Performance Oversight Unit", TUSLA, "oversees"),
    ("Air, Noise and EPA Licencing", EPA, "names"),
    ("Irish Prison Service", PRISON, "same_as"),
    ("Housing Agency", HOUSING, "same_as"),
    ("National Transport Authority Liaison", NTA, "names"),
])
def test_link_types(name, body_id, link_type):
    p, errors = propose([unit(name)], BODIES, SHORT, {})
    assert links(p) == [(body_id, link_type)] and errors == []
    assert p[0]["proposal_key"] == f"1/{name}|{body_id}|{link_type}"
    assert p[0]["evidence"] == f"Principal Officer, {name}" and p[0]["evidence_url"] == "page"


@pytest.mark.parametrize("name", [
    "Airports Division", "SEPARATE Payments", "Social Housing", "Corporate Governance",
    "Department of Transport Liaison", "pobal funding",
])
def test_no_proposal(name):
    assert propose([unit(name)], BODIES, SHORT, {})[0] == []


def test_general_remit_from_name():
    p, _ = propose([unit("State Body Oversight & Governance Unit")], BODIES, SHORT, {})
    assert [(x["kind"], x["public_body_id"], x["link_type"]) for x in p] == [("general_remit", None, None)]
    assert p[0]["proposal_key"] == "1/State Body Oversight & Governance Unit|general_remit"


def test_general_remit_and_oversight_from_role_sentences():
    pages = {"r": {"role_url": "r", "retrieved": "2026-12-29", "sentences": [
        TRANSPORT, "It is responsible for Tusla.", "Tusla is mentioned again."]}}
    p, _ = propose([unit("Governance Division", ["r"])], BODIES, SHORT, pages)
    assert [x["kind"] for x in p] == ["general_remit", "link"] or [x["kind"] for x in p] == ["link", "general_remit"]
    assert links(p) == [(TUSLA, "oversees")]
    remit = next(x for x in p if x["kind"] == "general_remit")
    assert (remit["evidence"], remit["evidence_url"], remit["retrieved"]) == (TRANSPORT, "r", "2026-12-29")


def test_cross_department_is_flagged():
    p, _ = propose([unit("EPA Liaison"), unit("Tusla Liaison")], BODIES, SHORT, {})
    assert [x["cross_department"] for x in p] == [True, False]


@pytest.mark.parametrize("short,bodies", [
    ({"EPA": [EPA, PRISON]}, BODIES),
    ({}, BODIES + [body(99, "Pobal", 1)]),
])
def test_ambiguous_name_is_an_error_not_a_proposal(short, bodies):
    name = "EPA Liaison" if short else "Pobal Liaison"
    p, errors = propose([unit(name)], bodies, short, {})
    assert p == [] and [e["error_type"] for e in errors] == ["ambiguous_short_name"]


def test_apostrophe_style_does_not_hide_a_body():
    bodies = BODIES + [body(20, "Ombudsman for Children’s Office", 1)]
    p, _ = propose([unit("Ombudsman for Children's Office Liaison")], bodies, SHORT, {})
    assert links(p) == [(20, "names")]
