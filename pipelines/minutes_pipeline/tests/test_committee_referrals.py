"""Extracts below are taken from real Cork City Council minutes."""
from steps.canonicalize_motions.process import canonicalize_records
from steps.canonicalize_motions.referrals import only_referred

BLOCK = """16. TRAINING
None received.
17. MOTIONS
An Chomhairle considered and approved the referral to the relevant Committee of the
following motions, due notice of which has been given:
17.1 PARKING AT WYCHERLEY PLACE
‘That Cork City Council regulate the
parking at Wycherley Place.’
(Proposer: Cllr. S. Martin 19/002)
Roads & Transportation Functional Committee
17.2 SUSPEND ST. PATRICK’S STREET CAR BAN
‘That Cork City Council suspend the car ban.’
(Proposer: Cllr. T. Brosnan 18/133)
On the proposal of Comhairleoir T. Brosnan An Chomhairle approved that this
motion be withdrawn.
18. MOTIONS
18.1 APPRENTICES
An Chomhairle considered and approved the following motion:-
‘That Cork City Council call on employers to employ apprentices.’
(Proposer: Cllr. T. Gould 17/60)
"""
PARKING = "That Cork City Council regulate the parking at Wycherley Place."
APPRENTICES = "That Cork City Council call on employers to employ apprentices."


def _canon(text, motion_text, status):
    record = {"public_body_id": 1162, "municipal_district": None, "meeting_scope": "council",
              "meeting_date": "2019-04-08", "file_url": "https://x.ie/m.pdf", "text": text,
              "motions": [{"motion_text": motion_text, "proposer": "Cllr. S. Martin",
                           "seconder": None, "status_label": status}]}
    referred = []
    motions, errors = canonicalize_records([record], {"1162": {"slug": "cork-city", "name": "Cork City"}},
                                           referred_out=referred)
    return motions[0]["status"], referred, errors


def test_motion_in_a_referral_list_is_only_referred():
    assert only_referred(BLOCK, PARKING)


def test_the_next_section_ends_the_referral_list():
    assert not only_referred(BLOCK, APPRENTICES)


def test_committee_line_after_the_proposer_marks_a_referral():
    text = "That a yellow box be painted at Pyne Valley.\n(Proposer: Cllr. P. Gosch 14/157)\nRoads & Transportation Functional Committee\n"
    assert only_referred(text, "That a yellow box be painted at Pyne Valley.")


def test_motion_not_found_or_found_in_both_places_is_not_referred():
    assert not only_referred(BLOCK, "That something else entirely be done.")
    twice = BLOCK + "18.2 AGAIN\nAn Chomhairle considered and approved the following motion:-\n‘" + PARKING + "’\n"
    assert not only_referred(twice, PARKING)
    assert not only_referred(None, PARKING)


def test_referred_motion_becomes_not_recorded_and_is_noted():
    for status in ("deferred", "carried"):
        got, referred, errors = _canon(BLOCK, PARKING, status)
        assert got == "not_recorded"
        assert referred == [{"motion_id": "cork-city/2019-04-08/m001", "extracted_status": status,
                             "file_url": "https://x.ie/m.pdf"}]
        assert errors == []


def test_withdrawn_and_decided_motions_keep_their_status():
    assert _canon(BLOCK, "That Cork City Council suspend the car ban.", "withdrawn")[0] == "withdrawn"
    assert _canon(BLOCK, APPRENTICES, "carried")[:2] == ("carried", [])
