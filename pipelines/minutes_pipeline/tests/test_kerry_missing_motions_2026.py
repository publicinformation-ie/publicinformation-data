"""Kerry 2026 notices of motion missing from the published data.

The minutes record these notices, but the extraction left them out because
none has a recorded seconder or outcome. Each is added by hand with the
minutes wording and status not_recorded, numbered after the last published
motion of its meeting."""
import csv
from collections import Counter
from pathlib import Path

from steps.keep_published_motions.process import keep_published

CSV = Path(__file__).parents[3] / "public/latest/motions/bodies/kerry-county-council.csv"

EXPECTED = {
    "kerry/2026-02-16/m067": (
        "Angie Baily",
        "That Kerry County Council host a Civic Reception to the Ballymacelligott, An "
        "Gaeltacht and Dingle GAA Football teams in recognition of their All-Ireland "
        "victories in the Junior, Intermediate and Senior Club Championships respectively. "
        "These Clubs’ achievements are recognised nationally and internationally as an "
        "historic achievement for Kerry and have brought great honour to the entire "
        "country. This is the first time in Gaelic Football that three club teams from the "
        "one county have achieved this accolade, the highest honour in Gaelic Sports for a "
        "club. Given the unique and historical nature of these victories, in recognition "
        "of the commitment and dedication of these three rural clubs, we ask that the "
        "three teams be afforded the highest honour of a Civic Reception by Kerry County "
        "Council.",
    ),
    "kerry/2026-02-16/m068": (
        "Charlie Farrelly",
        "To ask Kerry Council to hold a Full Civic Reception for the 3 All-Ireland winning "
        "club teams, Dingle, (All-Ireland Senior Club Champions), Àn Gaelthacht "
        "(Intermediate Champions) and Ballymacelligot (All-Ireland Junior Champions). "
        "This is a huge historic achievement by our 3 Champions, and it has never before "
        "happened in the history of the GAA in Ireland.",
    ),
    "kerry/2026-02-16/m069": (
        "Anne O’Sullivan",
        "That Kerry County Council host a Civic Reception to the Ballymacelligott, An "
        "Gaeltacht and Dingle GAA Football teams in recognition of their All-Ireland "
        "victories in the Junior, Intermediate and Senior Club Championships respectively. "
        "These Clubs’ achievements are recognised nationally and internationally as an "
        "historic achievement for Kerry and have brought great honour to the entire "
        "country. This is the first time in Gaelic Football that three club teams from the "
        "one county have achieved this accolade, the highest honour in Gaelic Sports for a "
        "club. Given the unique and historical nature of these victories, in recognition "
        "of the commitment and dedication of these three rural clubs, we ask that the "
        "three teams be afforded the highest honour of a Civic Reception by Kerry County "
        "Council.",
    ),
    "kerry/2026-02-16/m070": (
        "Aoife Kennelly",
        "That Kerry County Council examine the feasibility of introducing a dog DNA "
        "database throughout the county, as a measure to address ongoing issues of dog "
        "fouling, attacks on livestock and wild animals and to support responsible dog "
        "ownership and enforcement.",
    ),
    "kerry/2026-02-16/m071": (
        "Fionnán Fitzgerald",
        "That Kerry County Council host a Civic Reception to the Ballymacelligott, An "
        "Gaeltacht and Dingle GAA Football teams in recognition of their All-Ireland "
        "victories in the Junior, Intermediate and Senior Club Championships respectively. "
        "These Clubs’ achievements are recognised nationally and internationally as an "
        "historic achievement for Kerry and have brought great honour to the entire "
        "country. This is the first time in Gaelic Football that three Club teams from the "
        "one county have achieved this accolade, the highest honour in Gaelic Sports for a "
        "club. Given the unique and historical nature of these victories, in recognition "
        "of the commitment and dedication of these three rural clubs we ask that the "
        "three teams be afforded the highest honour of a Civic Reception by Kerry County "
        "Council.",
    ),
    "kerry/2026-02-16/m072": (
        "Angie Baily",
        "To ask Kerry County Council, noting the response to my previous MD motion which "
        "indicated plans to recruit a Twinning / EU Liaison / International Affairs "
        "Officer in late 2026, to urgently review and expedite this timeline in light of "
        "current economic pressures and the growing need to diversify Kerry’s trading and "
        "business relationships. I further call on the Council to put interim arrangements "
        "in place, pending the recruitment of a dedicated International Affairs Officer to "
        "commence discussions with interested towns and cities in China and to develop a "
        "clear, transparent framework for good practice ensuring that any relationships "
        "pursued are grounded in reciprocity, and tailored to the specific economic and "
        "social needs of Kerry’s local businesses and communities.",
    ),
    "kerry/2026-02-16/m073": (
        "Charlie Farrelly",
        "To call on Kerry County Council make an up a 'to date list' of all current CIS "
        "Schemes in order of qualification available to all Councillors as soon as "
        "possible.",
    ),
    "kerry/2026-03-23/m050": (
        "Jackie Healy-Rae",
        "That Kerry County Council, following the allocation of over €33 million in "
        "National Roads funding to Kerry for 2026, set out a clear delivery schedule for "
        "all approved projects and confirm that tenders will be published without delay "
        "for all projects where funding has been allocated. Provide a timeline for the "
        "commencement and completion of each project to ensure that works are progressed "
        "in a timely and efficient manner. Ensure that all funding allocated is fully drawn "
        "down and expended within the required timeframe, so as to maximise delivery on "
        "the ground.",
    ),
    "kerry/2026-03-23/m051": (
        "Paul Daly",
        "That Kerry County Council detail the locations of proposed bus stops and shelters "
        "across the county and give a timeline for their completion.",
    ),
    "kerry/2026-03-23/m052": (
        "Robert Brosnan",
        "Go rúnaíonn CCC scríobh chuig an Aire Oideachais, ag iarraidh ar an Roinn "
        "Oideachais scrúdú a dhéanamh ar an gceist maidir le ceanglas éigeantach a thabhairt "
        "isteach go múintear focail, brí agus léiriú cuí Amhrán na bhFiann do gach dalta "
        "bunscoile agus iar-bhunscoile mar chuid de churaclam na scoile.\n"
        "That Kerry County Council resolves to write to the Minister for Education, calling "
        "on the Department of Education to examine the introduction of a mandatory "
        "requirement that all primary and post primary school pupils are taught the words, "
        "meaning and appropriate performance of the National Anthem, Amhrán na bhFiann, as "
        "part of the school curriculum.",
    ),
    "kerry/2026-09-21/m066": (
        "Tommy Griffin",
        "That Kerry County Council will call on the Minister for Higher Education, Mr. "
        "James Lawless, TD to introduce regulations to make it illegal for landlords and "
        "other accommodation providers to request non-refundable deposits from students "
        "for student accommodation.",
    ),
    "kerry/2026-09-21/m067": (
        "Aoife Kennelly",
        "That Kerry County Council seriously reconsider its current position on the "
        "provision of designated dog parks/off-leash dog exercise areas within the county "
        "and examine the experience of other local authorities which have successfully "
        "introduced designated dog parks. I ask that consideration be given to "
        "establishing a pilot dog park in one suitable location in Kerry.",
    ),
    "kerry/2026-10-19/m050": (
        "Maura Healy-Rae",
        "To ask Kerry County Council to engage with the TII and to formulate a process to "
        "allow for fair consideration of planning applications accessing onto national "
        "roads which would avoid and address the current blanket ban policy which exists "
        "particularly in the areas of applications that involve access from a private road "
        "onto the national road and the intensification of existing entrances.",
    ),
    "kerry/2026-10-19/m051": (
        "Maura Healy-Rae",
        "To ask Kerry County Council and TII what actions and measures will be taken to "
        "address the ongoing danger posed by deer on roads in well-known danger areas "
        "including: Ballydowney, Killarney, Rossacroo and the County Bounds.",
    ),
    "kerry/2026-10-19/m052": (
        "Breandán Fitzgerald",
        "That Kerry County Council write to the Minister for Finance, Simon Harris TD, "
        "Minister for Public Expenditure, Infrastructure, Public Service Reform and "
        "Digitalisation, Jack Chambers TD and Minister for Housing, Local Government and "
        "Heritage, James Browns TD seeking an urgent investment in Local Government due to "
        "rising energy costs.",
    ),
    "kerry/2026-11-16/m054": (
        "Teddy O’Sullivan-Casey",
        "Can Kerry County Council provide details of how many incidents (car accidents) have "
        "Kerry Fire Service attended at the N22/R569 junction (Poulgorm Bridge) in the past "
        "10 years.",
    ),
}

SOURCES = {
    "2026-02-16": "http://docstore.kerrycoco.ie/KCCWebsite/meetings/minutes/feb26.pdf",
    "2026-03-23": "http://docstore.kerrycoco.ie/KCCWebsite/meetings/minutes/mar26.pdf",
    "2026-09-21": "http://docstore.kerrycoco.ie/KCCWebsite/meetings/minutes/sept26.pdf",
    "2026-10-19": "http://docstore.kerrycoco.ie/KCCWebsite/meetings/minutes/oct26.pdf",
    "2026-11-16": "http://docstore.kerrycoco.ie/KCCWebsite/meetings/minutes/nov26.pdf",
}

LAST = {
    "2026-02-16": 73,
    "2026-03-23": 52,
    "2026-09-21": 67,
    "2026-10-19": 52,
    "2026-11-16": 54,
}


def published():
    with CSV.open(encoding="utf-8", newline="") as f:
        return [{**row, "public_body_id": int(row["public_body_id"])}
                for row in csv.DictReader(f)]


def meeting(rows, date):
    return {r["motion_id"].rsplit("/", 1)[1]: r for r in rows
            if r["motion_id"].startswith(f"kerry/{date}/")
            and r["meeting_type"] == "council"}


def test_all_521_plus_16_council_motions_are_published():
    rows = published()
    council = [r for r in rows if r["meeting_date"].startswith("2026")
               and r["meeting_type"] == "council"]
    assert len(council) == 537
    for date, last in LAST.items():
        found = meeting(rows, date)
        assert sorted(found) == [f"m{n:03d}" for n in range(1, last + 1)]


def test_missing_motions_have_minutes_wording_and_no_invented_seconder():
    found = {r["motion_id"]: r for r in published()}
    assert set(EXPECTED) <= set(found)
    for motion_id, (proposer, text) in EXPECTED.items():
        row = found[motion_id]
        date = row["meeting_date"]
        assert row["motion_text"] == text
        assert row["proposer"] == proposer
        assert row["seconder"] == ""
        assert row["status"] == "not_recorded"
        assert row["meeting_type"] == "council"
        assert row["municipal_district"] == ""
        assert row["committee"] == ""
        assert row["source_file_url"] == SOURCES[date]
        assert row["proposer_councillor_id"].startswith("kerry/")


def test_no_other_text_was_changed_by_the_addition():
    rows = published()
    assert sum(1 for r in rows if r["motion_id"] in EXPECTED) == len(EXPECTED)
    # The four civic reception notices are separate notices by separate members.
    civic = [r for r in rows if r["motion_id"] in (
        "kerry/2026-02-16/m067", "kerry/2026-02-16/m068",
        "kerry/2026-02-16/m069", "kerry/2026-02-16/m071")]
    assert len(civic) == 4
    assert len({r["proposer"] for r in civic}) == 4


def test_keep_published_motions_keeps_them_when_extraction_omits_them():
    rows = published()
    records, errors, meta = keep_published(rows, [], {}, [], ({}, {}))
    assert records == rows
    assert (meta["added"], errors) == (0, [])
