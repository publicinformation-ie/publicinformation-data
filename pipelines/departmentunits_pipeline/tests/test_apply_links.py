import pytest

from steps.apply_links.process import apply_review

TUSLA, EPA = 10, 11
U = {"unit_key": "1/u", "department_id": 1, "name": "U", "parent_keys": []}
P = {"proposal_key": "1/u|10|oversees", "unit_key": "1/u", "kind": "link", "public_body_id": TUSLA,
     "link_type": "oversees", "evidence": "q", "evidence_url": "url", "retrieved": "2026-12-28",
     "cross_department": False}
REMIT = {**P, "proposal_key": "1/u|general_remit", "kind": "general_remit", "public_body_id": None,
         "link_type": None, "evidence": "agencies"}
VALID = {TUSLA, EPA}


def review(*keys, confirmed=True, decision="accept", manual=(), **extra):
    return {"decisions": {k: {"decision": decision, "reason": "r", "confirmed_by_user": confirmed, **extra}
                          for k in keys}, "manual_links": list(manual)}


def manual(**changes):
    return {"unit_key": "1/u", "public_body_id": EPA, "link_type": "names", "evidence": "q",
            "evidence_url": "url", "retrieved": "2026-12-28", "reason": "r", "confirmed_by_user": True, **changes}


def test_unconfirmed_accept_is_not_published():
    units, links, errors = apply_review([U], [P], review(P["proposal_key"], confirmed=False), VALID)
    assert links == [] and units[0]["body_link_status"] == "none_found"
    assert errors[0]["error_type"] == "awaiting_user_confirmation"


def test_confirmed_accept_is_published():
    units, links, errors = apply_review([U], [P], review(P["proposal_key"]), VALID)
    assert links == [{"unit_key": "1/u", "public_body_id": TUSLA, "link_type": "oversees", "evidence": "q",
                      "evidence_url": "url", "retrieved": "2026-12-28"}]
    assert units[0]["body_link_status"] == "linked" and errors == []


def test_link_type_can_be_corrected():
    _, links, _ = apply_review([U], [P], review(P["proposal_key"], link_type="names"), VALID)
    assert links[0]["link_type"] == "names"


def test_general_remit_carries_its_quote():
    units, links, errors = apply_review([U], [REMIT], review(REMIT["proposal_key"]), VALID)
    assert links == [] and errors == []
    assert (units[0]["body_link_status"], units[0]["general_remit_evidence"],
            units[0]["general_remit_source_url"]) == ("general_remit", "agencies", "url")


def test_link_beats_general_remit():
    units, _, _ = apply_review([U], [P, REMIT], review(P["proposal_key"], REMIT["proposal_key"]), VALID)
    assert units[0]["body_link_status"] == "linked" and units[0]["general_remit_evidence"] == ""


def test_undecided_proposal_is_an_error():
    units, links, errors = apply_review([U], [P], review(), VALID)
    assert links == [] and [e["error_type"] for e in errors] == ["undecided_proposal"]


def test_confirmed_rejection_is_silent():
    _, links, errors = apply_review([U], [P], review(P["proposal_key"], decision="reject"), VALID)
    assert links == [] and errors == []


def test_stale_decision_is_fatal():
    with pytest.raises(ValueError, match="stale decision"):
        apply_review([], [], review(P["proposal_key"]), VALID)


def test_confirmed_manual_link_is_published():
    units, links, errors = apply_review([U], [], review(manual=[manual()]), VALID)
    assert [(x["public_body_id"], x["link_type"]) for x in links] == [(EPA, "names")] and errors == []
    assert units[0]["body_link_status"] == "linked"


def test_unconfirmed_manual_link_is_held():
    _, links, errors = apply_review([U], [], review(manual=[manual(confirmed_by_user=False)]), VALID)
    assert links == [] and errors[0]["error_type"] == "awaiting_user_confirmation"


@pytest.mark.parametrize("bad", [
    {"evidence": ""}, {"evidence_url": ""}, {"public_body_id": 99}, {"unit_key": "1/x"}, {"link_type": "owns"},
])
def test_bad_manual_link_is_fatal(bad):
    with pytest.raises(ValueError):
        apply_review([U], [], review(manual=[manual(**bad)]), VALID)


@pytest.mark.parametrize("bad", [{"decision": "maybe"}, {"link_type": "owns"}])
def test_bad_decision_is_fatal(bad):
    r = review(P["proposal_key"])
    r["decisions"][P["proposal_key"]].update(bad)
    with pytest.raises(ValueError):
        apply_review([U], [P], r, VALID)


def test_two_links_for_one_unit_and_body_are_fatal():
    with pytest.raises(ValueError, match="twice"):
        apply_review([U], [P], review(P["proposal_key"], manual=[manual(public_body_id=TUSLA)]), VALID)
