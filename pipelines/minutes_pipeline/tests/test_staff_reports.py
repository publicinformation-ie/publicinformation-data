"""Extracts are from real Cork City Council minutes. "An Chomhairle" is the council.
The first five cases are the rulings made on 14 December 2026."""
import pytest

from steps.canonicalize_motions.process import canonicalize_records
from steps.canonicalize_motions.staff_reports import report_status

APPROVED = ("9.5 INSTALL SIGNS\nAn Chomhairle considered and approved the report of the A/Director of Services dated 1st\n"
            "October, 2015 on the following motion which was referred to the Committee by An\nChomhairle.\n")
CONSIDERED = ("7.7.1 PLANNING\nAn Chomhairle considered the report of the Director of Services, Corporate and External\n"
              "Affairs dated 12th April 2018 on the following motion referred to the Group by An\nChomhairle:-\n")
MOTION = "That Cork City Council would design & install signs in public areas, parks & walkways."


def _item(intro, after):
    return f"{intro}‘{MOTION}’\n(Proposer: Cllr. N. O’Keeffe 15/204)\n{after}\n9.6 NEXT ITEM\nAn Chomhairle agreed that the motion be withdrawn.\n"


@pytest.mark.parametrize("intro, after, want", [
    (APPROVED, "The report stated that existing signs are being reviewed.", "carried"),
    (APPROVED, "The report of the Director of Services stated that it is currently not feasible.", "carried"),
    (APPROVED, "The requested crossings are outside the scope of the current Contract.", "carried"),
    (CONSIDERED, "On the proposal of Comhairleoir T. Brosnan, An Chomhairle agreed that the motion would\n"
                 "be referred back to the Corporate Policy Group.", "deferred"),
    (CONSIDERED, "On the proposal of Comhairleoir O. Moran, seconded by Comhairleoir K. O’Flynn,\nAn Chomhairle "
                 "agreed to add “Cork City Council will write to the Minister for\nHousing on this matter” to this motion.",
     "carried_as_amended"),
    # Approved, then something else.
    (APPROVED, "An Chomhairle further agreed to refer the motion back to the Housing Strategic Policy\nCommittee for further consideration.", "deferred"),
    (APPROVED, "An Chomhairle further agreed to refer the motion to the Women’s Caucus for information.", "carried"),
    (APPROVED, "An Chomhairle further agreed to forward the motion to the Minister for Climate.", "carried"),
    (APPROVED, "On the proposal of Comhairleoir D. Forde, An Chomhairle agreed that the motion be withdrawn.", "withdrawn"),
    (APPROVED, "SUSPENSION OF STANDING ORDERS\nAn Chomhairle agreed to defer the item on the motion.", "carried"),
    (APPROVED, "The report stated that this motion has been deferred.", "deferred"),
    (APPROVED, "The Report stated that, this motion has been referred to the Strategic Planning\nFunctional Committee.", "deferred"),
    (APPROVED, "The Report stated that this motion is not for the Environment Division and should be\nreferred to the Functional Committee.", "deferred"),
    (APPROVED, "The report stated that a request is sought to defer Motion 3.", "deferred"),
    (APPROVED, "The report stated that the matter will be referred to the Waste Enforcement section.", "carried"),
    (CONSIDERED, "As An Chomhairle unanimously agreed to reject the report of the Director of Services, An\ntArd-Mhéara "
                 "declared the report rejected and the motion carried.", "carried"),
    # Only considered or noted.
    (CONSIDERED, "The report stated that works are planned.", "not_recorded"),
    (CONSIDERED, "Following this discussion An Chomhairle approved the Report of the Director of Services.", "carried"),
    (CONSIDERED, "An Chomhairle rejected the report of the Director of Services and approved the relevant motion.", "carried"),
    (CONSIDERED, "An Chomhairle agreed to hold this motion in Committee.", "deferred"),
    (CONSIDERED, "Following discussion, An Chomhairle referred the Motion to Party Whips for consideration.", "deferred"),
    (CONSIDERED, "It was agreed refer this Motion back to the Roads & Transportation Functional Committee.", "deferred"),
    # Votes on the report.
    (CONSIDERED, "a vote was called for, for or against the report of the Chief Financial Officer:- FOR: Comhairleoirí M.R. Desmond. (1)\n"
                 "An tArdmhéara declared the vote carried, and the report of the Chief Financial Officer approved.", "carried"),
    (CONSIDERED, "A vote was called for on the Report. An tArd-Mhéara declared the vote defeated and the Report not approved.", "not_recorded"),
])
def test_status_of_a_motion_with_a_staff_report(intro, after, want):
    assert report_status(_item(intro, after), MOTION) == want


def test_one_report_on_several_motions_covers_each_of_them():
    text = ("5.5 MOTIONS\nAn Chomhairle considered and unanimously approved the reports of the Director of\nServices, on the "
            "following motions\nwhich were referred to the committee by an Chomhairle:\n5.5.1 PLAN FOR ROSEVILLE\n‘That a plan be drafted for the estate.’\n"
            "(Proposer: Cllr J. Kavanagh 13/354)\nThe area consists of public housing.\n5.5.2 LIGHTS\n‘" + MOTION + "’\n(Proposer: Cllr X)\nNoted above.\n"
            "6 CORRESPONDENCE\n‘That a later motion is not part of the list at all.’\n")
    assert report_status(text, "That a plan be drafted for the estate.") == "carried"
    assert report_status(text, MOTION) == "carried"
    assert report_status(text, "That a later motion is not part of the list at all.") is None


def test_other_motions_are_left_alone():
    plain = f"18.1 SIGNS\nAn Chomhairle considered and approved the following motion:-\n‘{MOTION}’\n(Proposer: Cllr X)\n"
    assert report_status(plain, MOTION) is None
    assert report_status(APPROVED, "That this is not in the file.") is None
    assert report_status(None, MOTION) is None
    # The intro belongs to the motion right after it, not to the next item.
    after = _item(APPROVED, "Noted.") + "9.7 OTHER\n‘That a quite different thing be done soon.’\n"
    assert report_status(after, "That a quite different thing be done soon.") is None


def test_a_committee_recommending_a_report_is_not_a_council_decision():
    text = _item("5.4.1 SIGNS\nMembers considered Report of Director of Services dated 30th October, 2014 on the following\n"
                 "motion which was referred to the Committee by An Chomhairle.\n",
                 "Committee Decision\nIt was agreed to accept the Report and recommend it to An Chomhairle for approval.")
    assert report_status(text, MOTION) is None
    approved = _item("12.6 MOTIONS\nMembers considered and approved the reports of the Director of Services on the\n"
                     "following motions which were referred to the Committee by An Chomhairle;\n12.6.1 SIGNS\n", "Noted.")
    assert report_status(approved, MOTION) == "carried"


def test_a_decision_stated_before_the_motion_counts():
    back = ("3.1 SERVICES\nAn Chomhairle considered the Report of the Director of Services dated 17th September\n2018 "
            "and agreed to refer this Motion back to the Corporate Policy Group for further consideration:-\n")
    assert report_status(_item(back, "The Report stated that services continue."), MOTION) == "deferred"
    amended = (APPROVED.replace("motion which was", "motions which were") + "‘That an older wording be used here for now.’\n(Proposer: Cllr X)\nOn the proposal "
               "of Comhairleoir K. McCarthy, An Chomhairle further agreed to amend the motions revised\nto read as follows:-\n")
    assert report_status(_item(amended, "The report stated that works are planned."), MOTION) == "carried_as_amended"


def test_council_minutes_that_skip_the_word_approved():
    text = _item(APPROVED.replace("considered and approved", "considered and unanimously"), "It will be examined.")
    assert report_status(text, MOTION) == "carried"


def test_no_decision_does_not_remove_a_later_step_the_extraction_found():
    record = {"public_body_id": 1162, "municipal_district": None, "meeting_scope": "council",
              "meeting_date": "2015-10-12", "file_url": "https://x.ie/m.pdf", "text": _item(CONSIDERED, "Noted."),
              "motions": [{"motion_text": MOTION, "proposer": None, "seconder": None, "status_label": "deferred"}]}
    [m], _ = canonicalize_records([record], {"1162": {"slug": "cork-city", "name": "Cork City"}})
    assert m["status"] == "deferred"


def test_the_ruling_covers_cork_city_only():
    record = {"public_body_id": 1873, "municipal_district": None, "meeting_scope": "council",
              "meeting_date": "2015-10-12", "file_url": "https://x.ie/m.pdf", "text": _item(CONSIDERED, "Noted."),
              "motions": [{"motion_text": MOTION, "proposer": None, "seconder": None, "status_label": "carried"}]}
    [m], _ = canonicalize_records([record], {"1873": {"slug": "wexford", "name": "Wexford"}})
    assert m["status"] == "carried"


def test_canonical_status_follows_the_report():
    record = {"public_body_id": 1162, "municipal_district": None, "meeting_scope": "council",
              "meeting_date": "2015-10-12", "file_url": "https://x.ie/m.pdf", "text": _item(APPROVED, "Outside scope."),
              "motions": [{"motion_text": MOTION, "proposer": None, "seconder": None, "status_label": "not_carried"}]}
    notes = []
    [m], errors = canonicalize_records([record], {"1162": {"slug": "cork-city", "name": "Cork City"}}, reports_out=notes)
    assert (m["status"], errors) == ("carried", [])
    assert notes == [{"motion_id": "cork-city/2015-10-12/m001", "extracted_status": "not_carried",
                      "status": "carried", "file_url": "https://x.ie/m.pdf"}]
