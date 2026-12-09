"""Headings and file names below are taken from real minutes files."""
from steps.classify_meeting_scope.process import classify_records
from steps.classify_meeting_scope.scope import classify, committee_name, district_name


def _rec(link_text="", file_url="https://x.ie/m.pdf", text="", district=None, body=1085):
    return {"public_body_id": body, "file_url": file_url, "link_text": link_text,
            "text": text, "municipal_district": district, "motions": []}


# --- scope ----------------------------------------------------------------

def test_full_council_minutes_default_to_council():
    r = _rec("Minutes Carlow County Council July 2026.pdf(PDF,1.2MB)",
             text="Minutes of July Meeting of Carlow County Council held in the Council Chamber")
    assert classify(r) == {"scope": "council", "via": "default",
                           "municipal_district": None, "committee": None}


def test_page_district_is_kept():
    r = _rec("Minutes - Navan Municipal District Meeting May 2026", district="Navan")
    assert classify(r)["scope"] == "municipal_district"
    assert classify(r)["via"] == "page"
    assert classify(r)["municipal_district"] == "Navan"


def test_district_from_link_text():
    r = _rec("Minutes Municipal District of Tullow AGM 2026.pdf(PDF,152.47KB)")
    got = classify(r)
    assert (got["scope"], got["via"], got["municipal_district"]) == (
        "municipal_district", "link_text", "Tullow")


def test_district_named_before_the_words():
    r = _rec("Minutes Muinebheag Municipal District June 2026.pdf(PDF,180KB)")
    assert classify(r)["municipal_district"] == "Muinebheag"


def test_md_abbreviation():
    r = _rec("Loughrea MD Minutes 13.04.2026.pdf(PDF,192.86KB)", body=1342)
    got = classify(r)
    assert (got["scope"], got["municipal_district"]) == ("municipal_district", "Loughrea")


def test_district_from_heading_wins_by_votes_over_member_names():
    # Offaly: the link text is only a month, and the heading lists members.
    text = ("Municipal District of Edenderry Bardasach Duiche Eadan Doire MINUTES "
            "Meeting: Main Committee Present: Cathaoirleach Cllr Liam Quinn Edenderry "
            "Municipal District Cllr Noel Cribbin Edenderry Municipal District")
    got = classify(_rec("February", text=text, body=1590))
    assert (got["scope"], got["via"], got["municipal_district"]) == (
        "municipal_district", "heading", "Edenderry")


def test_county_council_letterhead_is_not_a_district_name():
    text = ("COMHAIRLE CONTAE CHEATHARLACH CARLOW COUNTY COUNCIL Minutes of Meeting of "
            "the Carlow Municipal District held on 12 May 2026")
    assert district_name([text]) == "Carlow"


def test_committee_from_heading():
    text = ("Minutes of Meeting of the Environmental Protection and Agriculture Strategic "
            "Policy Committee held on 23 April 2026")
    got = classify(_rec("Minutes 23.04.2026.pdf(PDF,250.12KB)", text=text, body=1342))
    assert (got["scope"], got["via"]) == ("committee", "heading")
    assert got["committee"] == "Environmental Protection and Agriculture Strategic Policy Committee"


def test_spc_abbreviation_and_capitals_are_normalized():
    text = "MINUTES OF THE PHYSICAL DEVELOPMENT, TRANSPORTATION & EMERGENCY SERVICES SPC HYBRID MEETING"
    assert committee_name(text) == (
        "Physical Development, Transportation & Emergency Services Strategic Policy Committee")


def test_committee_from_file_name():
    text = ("Dublin City Council Local Traveller Accommodation Consultative Committee (LTACC) "
            "Date: Friday 26 March 2021")
    got = classify(_rec("Download PDF (0.5MB)",
                        file_url="https://dublincity.ie/ltacc-meeting-minutes-26.03.21.pdf",
                        text=text, body=1235))
    assert (got["scope"], got["via"]) == ("committee", "file_name")
    assert got["committee"] == "Local Traveller Accommodation Consultative Committee"


def test_full_council_heading_with_committee_word_stays_council():
    text = "Minutes Full Council meeting, including reports of the Corporate Policy Group"
    assert classify(_rec("Minutes March", text=text, body=1456))["scope"] == "council"


def test_committee_word_deep_in_the_text_is_ignored():
    text = "Minutes of the Meeting of Monaghan County Council. " + "x " * 300 + "Audit Committee report"
    assert classify(_rec("Minutes Meeting 9th June 2025 (PDF)", text=text, body=1525))["scope"] == "council"


def test_words_containing_md_are_not_districts():
    r = _rec("Minutes AMDENDED Schedule", file_url="https://x.ie/cmd-report.pdf")
    assert classify(r)["scope"] == "council"


# --- step -----------------------------------------------------------------

def test_records_gain_scope_fields_and_keep_the_rest():
    r = _rec("Minutes Municipal District of Carlow April 2026.pdf")
    r["motions"] = [{"motion_text": "m"}]
    [out], errors = classify_records([r])
    assert out["meeting_scope"] == "municipal_district"
    assert out["meeting_scope_via"] == "link_text"
    assert out["municipal_district"] == "Carlow"
    assert out["committee"] is None
    assert out["motions"] == [{"motion_text": "m"}]
    assert errors == []


def test_unnamed_scope_is_reported_and_record_kept():
    r = _rec("Minutes of the Municipal District meeting")
    labeled, errors = classify_records([r])
    assert labeled[0]["meeting_scope"] == "municipal_district"
    assert labeled[0]["municipal_district"] is None
    assert errors[0]["error_type"] == "UnnamedMeetingScope"


def test_body_scope():
    a, b = _rec(body=1), _rec(body=2)
    labeled, _ = classify_records([a, b], body_id=2)
    assert [r["public_body_id"] for r in labeled] == [2]
