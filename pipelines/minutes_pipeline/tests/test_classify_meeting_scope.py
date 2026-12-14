"""Headings and file names below are taken from real minutes files."""
from steps.classify_meeting_scope.process import classify_records
from steps.classify_meeting_scope.scope import classify, committee_name


def _rec(link_text="", file_url="https://x.ie/m.pdf", text="", district=None, body=1085):
    return {"public_body_id": body, "file_url": file_url, "link_text": link_text,
            "text": text, "municipal_district": district, "motions": []}


# --- scope ----------------------------------------------------------------

def test_full_council_minutes_default_to_council():
    r = _rec("Minutes Carlow County Council July 2026.pdf(PDF,1.2MB)",
             text="Minutes of July Meeting of Carlow County Council held in the Council Chamber")
    assert classify(r) == {"scope": "council", "via": "heading",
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
    assert classify(_rec(text=text))["municipal_district"] == "Carlow"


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


# --- meetings that only mention a district or committee ---

def test_council_heading_wins_over_places_and_committees_named_after_it():
    for text in (
        "Minutes of January Meeting of Westmeath County Council (Hybrid Meeting) held immediately "
        "upon the rising of the Finance Committee Meeting on Monday 30 January 2023",
        "MINUTES OF PROCEEDINGS OF SPECIAL MEETING OF TIPPERARY COUNTY COUNCIL HELD BY VIDEO "
        "CONFERENCE CIVIC OFFICES, NENAGH, THURLES MUNICIPAL DISTRICT",
        "WATERFORD CITY AND COUNTY COUNCIL No. 1c SPECIAL COUNCIL MEETING HELD ON 9th March, 2020 "
        "IN THE CONFERENCE ROOM, CIVIC OFFICES, AND COMMITTEE ROOM, CITY HALL",
    ):
        got = classify(_rec("Minutes", text=text, body=1817))
        assert (got["scope"], got["municipal_district"], got["committee"]) == ("council", None, None)


def test_committee_of_the_council_is_not_a_council_meeting():
    text = ("Minutes of Meeting of Galway County Council Environmental Protection and "
            "Agriculture Strategic Policy Committee held on 23 April 2026")
    assert classify(_rec(text=text, body=1342))["scope"] == "committee"


# --- names ---

def test_lcdc_has_one_name_however_it_is_written():
    for link, text in (
        ("LCDC Minutes 8thFebruary 2018", "Minutes of the L.C.D.C meeting on Thursday"),
        ("", "Minutes of the L.C.D.C meeting on Thursday, 26th July 2018"),
        ("Minutes_LCDC_Meeting_MAR_2015.pdf", "Minutes of fifth Meeting of Tipperary Local "
         "Community and Development Committee"),
        ("", "Coiste um Fhorbairt Pobail Aitiail Cork City Local Community Development Committee"),
    ):
        got = classify(_rec(link, text=text, body=1162))
        assert (got["scope"], got["committee"]) == (
            "committee", "Local Community Development Committee")


def test_community_safety_partnership_is_a_committee():
    got = classify(_rec("Minutes of Kerry LCSP Meeting", body=1449,
                        text="Corca Dhuibhne Municipal District"))
    assert (got["scope"], got["committee"]) == ("committee", "Local Community Safety Partnership")


def test_spc_name_drops_the_word_minutes():
    got = classify(_rec("Minutes Enterprise, Economic Development and Tourism SPC June 2026.pdf"))
    assert got["committee"] == "Enterprise, Economic Development and Tourism Strategic Policy Committee"


def test_spc_name_can_follow_the_committee_words():
    for text, want in (
        ("Minutes of Strategic Policy Committee Meeting on Enterprise and Economic Development Date: 22 February, 2018",
         "Enterprise and Economic Development Strategic Policy Committee"),
        ("MINUTES OF STRATEGIC POLICY COMMITTEE MEETING ON HOUSING, SOCIAL INCLUSION & CORPORATE SERVICES on 9 December 2022 at 11.30 a.m.",
         "Housing, Social Inclusion & Corporate Services Strategic Policy Committee"),
        ("MINUTES OF STRATEGIC POLICY COMMITTEE MEETING ON ECONOMIC DEVELOPMENT Council Chamber Cavan Co Council 20 September 2016",
         "Economic Development Strategic Policy Committee"),
        ("Strategic Policy Committee — Housing, Regeneration & Planning Minutes of Meeting Held on the 03 June 2026",
         "Housing, Regeneration & Planning Strategic Policy Committee"),
        ("Minutes from Meeting of Climate Action Plan - Joint SPC: Friday, 26th June 2023",
         "Climate Action Plan - Joint Strategic Policy Committee"),
        ("Minutes from Climate and Biodiversity Action & Environment SPC Tuesday 25 February 2020",
         "Climate and Biodiversity Action & Environment Strategic Policy Committee"),
    ):
        assert committee_name(text) == want, text


def test_space_before_a_comma_is_an_extraction_artifact():
    assert committee_name(
        "Minutes of Economic Development , Enterprise & Planning Strategic Policy Committee Meeting") == (
        "Economic Development, Enterprise & Planning Strategic Policy Committee")


def test_text_that_is_not_a_committee_name_is_refused():
    for text in ("Climate-Action-Community-SPC-Minutes-April 2026", "Draft SPC Standing Orders",
                 "a Up County Council Policy Committee", "Strategic Policy Committee Standing Orders",
                 "held immediately upon the rising of the Finance Committee",
                 "Mary Farrell, Chair of Environment SPC"):
        assert committee_name(text) is None


def test_district_gets_its_listed_name_in_any_spelling():
    for body, link, text, want in (
        (1470, "Minutes Borris In Ossory Mountmellick MD July 2026.pdf", "", "Borris-in-Ossory-Mountmellick"),
        (1470, "Minutes Graiguecullen Portarlington MD April 2026.pdf", "", "Graiguecullen-Portarlington"),
        (1508, "Minutes - 27th April 2022", "MINUTES OF MEETING OF CASTLEBAR MUNICIPAL DISTRICT HELD", "Castlebar"),
        (1817, "8th July CBD", "MEETING OF THE CLONMEL BOROUGH DISTRICT MONTHLY MEETING", "Clonmel"),
        (1085, "Minutes Muinebheag Municipal Distrct AGM June 2026.pdf", "", "Muinebheag"),
    ):
        assert classify(_rec(link, text=text, body=body))["municipal_district"] == want


def test_district_not_on_the_list_is_not_guessed():
    got = classify(_rec("Minutes Atlantis Municipal District 2026.pdf", body=1085))
    assert (got["scope"], got["municipal_district"]) == ("municipal_district", None)
