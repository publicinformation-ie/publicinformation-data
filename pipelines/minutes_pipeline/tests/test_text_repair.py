"""Garbled text below is from Sligo County Council's minutes pages."""
from steps.canonicalize_motions.process import canonicalize_records
from steps.canonicalize_motions.text_repair import repair


def test_utf8_read_as_latin1_is_decoded_again():
    assert repair("the manager\xe2\x80\x99s report \xe2\x80\x93 as read") == "the manager’s report – as read"
    assert repair("meetings of the D\xc3\xa1il, R. O\xe2\x80\x99Grady") == "meetings of the Dáil, R. O’Grady"


def test_good_text_is_not_touched():
    for text in ("Cllr. Seán Ó\xa0Muimhneacháin’s motion – “Áras”", "", None):
        assert repair(text) == text
    # Good and garbled text in one motion.
    assert repair("Seán “Ó” \xe2\x80\x93 Áras") == "Seán “Ó” – Áras"


def test_bytes_that_do_not_decode_are_left_for_review():
    assert repair("cost \x80 5") == "cost \x80 5"


def test_canonical_motion_uses_the_repaired_text():
    record = {"public_body_id": 1716, "municipal_district": None, "meeting_date": "2006-09-11",
              "file_url": "https://s.ie/m", "text": "", "motions": [{
                  "motion_text": "That the manager\xe2\x80\x99s report be noted",
                  "proposer": "Cllr. O\xe2\x80\x99Grady", "seconder": None, "status_label": "carried"}]}
    [m], _ = canonicalize_records([record], {"1716": {"slug": "sligo", "name": "Sligo"}})
    assert (m["motion_text"], m["proposer"]) == ("That the manager’s report be noted", "Cllr. O’Grady")
