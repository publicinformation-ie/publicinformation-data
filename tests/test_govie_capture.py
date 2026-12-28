"""Capture of gov.ie pages. All officials below are invented."""
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from lib.govie_capture import CaptureError, capture_department_page, capture_role_page  # noqa: E402

DEPARTMENTS_PATH = REPO_ROOT / "pipelines/departmentunits_pipeline/data/departments.json"
URL = "https://www.gov.ie/en/department-of-finance/organisation-information/who-does-what/"
ROLE_URL = "https://www.gov.ie/en/department-of-finance/roles/principal-officer-banking-division/"
DATE = '<ul><li>Last updated on: <time datetime="2026-11-26T09:00:00+00:00">26 November 2026</time></li></ul>'


def bio(name, title, url=ROLE_URL):
    return f"""<div class="bio-block-container"><div class="bio-block-image-main">
<img src="https://assets.gov.ie/static/images/x.jpg" alt=""></div><div class="bio-block-info">
<div class="bio-block-name"><a href="/en/department-of-finance/biographies/x/">{name}</a></div>
<div class="bio-block-role"><a href="{url}">{title}</a></div></div></div>"""


def page(body, date=DATE, h1="Who Does What"):
    return f"""<html><body><nav><a href="/en/x/roles/nav-role/">Nav role</a></nav><main><h1>{h1}</h1>{date}
<ul><li><a href="#banking">Assistant Secretary, Banking Division</a></li></ul>
{body}
<form><h3>How was your experience?</h3></form></main>
<footer><h2>Manage cookie preferences</h2></footer></body></html>"""


REPORT = bio("Test Person", "Principal Officer, Banking Division")
PAGE = page(
    "<h2>Assistant Secretary, Banking Division</h2>"
    + bio("Sample Holder", "Assistant Secretary, Banking Division")
    + '<div class="rich-text"><h3>Direct Reports:</h3></div>'
    + REPORT + REPORT
)


def test_blocks_keep_order_and_repeats():
    c = capture_department_page(PAGE, URL, "2026-12-28")
    assert [b["kind"] for b in c["blocks"]] == ["heading", "role", "direct_reports", "role", "role"]
    assert c["blocks"][3] == c["blocks"][4]
    assert c["blocks"][0] == {"kind": "heading", "level": 2, "text": "Assistant Secretary, Banking Division"}
    assert c["blocks"][1]["role_url"] == ROLE_URL
    assert c["source_updated"] == "2026-11-26"
    assert c["page_url"] == URL and c["retrieved"] == "2026-12-28" and len(c["html_sha256"]) == 64


@pytest.mark.parametrize("marker", ["<p><b>Direct reports</b></p>", "<p>Direct Reports</p>", "<strong>direct reports:</strong>"])
def test_direct_reports_marker_variants(marker):
    c = capture_department_page(page("<h2>Head of Unit</h2>" + marker + REPORT), URL, "2026-12-28")
    assert [b["kind"] for b in c["blocks"]] == ["heading", "direct_reports", "role"]


def test_no_personal_data_survives():
    text = json.dumps(capture_department_page(PAGE, URL, "2026-12-28"))
    for secret in ("Test Person", "Sample Holder", "/biographies/", "assets.gov.ie"):
        assert secret not in text


def test_title_naming_an_official_is_held_back():
    html = page("<h2>Banking</h2>" + bio("Test Person", "Principal Officer, Office of Test Person") + bio("Sample Holder", "Principal Officer, Banking"))
    c = capture_department_page(html, URL, "2026-12-28")
    assert c["held_back"] == [{"reason": "names_official", "role_url": ROLE_URL}]
    assert "Test Person" not in json.dumps(c)


def test_heading_naming_an_official_is_held_back():
    html = page("<h2>Office of Test Person</h2>" + bio("Test Person", "Principal Officer, Banking"))
    c = capture_department_page(html, URL, "2026-12-28")
    assert "Test Person" not in json.dumps(c)
    assert c["held_back"] == [{"reason": "names_official", "role_url": None}]


@pytest.mark.parametrize("placeholder", ["Principal Officer", "Assistant Director", "Vacant"])
def test_placeholder_holder_names_hold_nothing_back(placeholder):
    html = page("<h2>Banking</h2>" + bio(placeholder, "Principal Officer, Banking")
                + bio("Vacant", "Assistant Director, Vacant Sites"))
    c = capture_department_page(html, URL, "2026-12-28")
    assert c["held_back"] == [] and len([b for b in c["blocks"] if b["kind"] == "role"]) == 2


ERROR_403_HTML = "<html><head><title>403 Forbidden</title></head><body><h1>403 Forbidden</h1></body></html>"


@pytest.mark.parametrize("html", [
    ERROR_403_HTML,
    page("<h2>Banking</h2><p>No roles.</p>"),
    page("<h2>Banking</h2>" + REPORT, date=""),
])
def test_unusable_page_fails(html):
    with pytest.raises(CaptureError):
        capture_department_page(html, URL, "2026-12-28")


def role_page(prose, holder="Test Person", title="Principal Officer, Governance Division"):
    ld = json.dumps({"@type": "GovernmentOrganization",
                     "member": {"member": {"@type": "Person", "name": holder}, "roleName": title}})
    return f"""<html><head><script type="application/ld+json">{ld}</script></head><body><main>
<h1>{title}</h1>{DATE}<div class="rich-text">{prose}</div>
<div id="holders"><h2>Holders</h2><ul><li><a href="/en/x/biographies/x/">{holder}</a></li></ul></div>
<form><p>Corporate governance feedback.</p></form></main></body></html>"""


def test_role_page_keeps_only_relevant_sentences():
    html = role_page(
        "<p>The Division has responsibility for agency corporate governance including State boards "
        "and CEO appointments. It also runs the canteen.</p>"
    )
    r = capture_role_page(html, ROLE_URL, "2026-12-28", ["corporate governance"])
    assert r["sentences"] == [
        "The Division has responsibility for agency corporate governance including State boards and CEO appointments."
    ]
    assert r["title"] == "Principal Officer, Governance Division"
    assert r["role_url"] == ROLE_URL and r["source_updated"] == "2026-11-26" and r["held_back"] == []


def test_role_page_terms_match_whole_words_only():
    r = capture_role_page(role_page("<p>We keep payments SEPARATE.</p>"), ROLE_URL, "2026-12-28", ["EPA"])
    assert r["sentences"] == []


@pytest.mark.parametrize("sentence", [
    "Test Person leads governance.",
    "Person leads governance.",
    "Ms Murphy leads governance.",
    "Contact someone@finance.gov.ie about governance.",
])
def test_role_sentence_naming_an_official_is_held_back(sentence):
    r = capture_role_page(role_page(f"<p>{sentence}</p>"), ROLE_URL, "2026-12-28", ["governance"])
    assert r["sentences"] == [] and r["held_back"] == [{"reason": "names_official"}]


def test_departments_register_is_complete():
    rows = json.loads(DEPARTMENTS_PATH.read_text())
    assert len(rows) == 18 and len({r["public_body_id"] for r in rows}) == 18
    for r in rows:
        # gov.ie paths keep older names for some departments, so not the slug.
        assert r["page_url"].startswith("https://www.gov.ie/en/department-of-")


def test_one_holder_with_two_posts_gives_two_roles():
    second = ROLE_URL.replace("banking-division", "legal")
    card = bio("Test Person", "Principal Officer, Banking").replace(
        "</a></div></div></div>",
        f'</a><br/><a href="{second}">Principal Officer, Legal</a></div></div></div>')
    c = capture_department_page(page("<h2>Banking</h2>" + card), URL, "2026-12-28")
    assert [(b["title"], b["role_url"]) for b in c["blocks"] if b["kind"] == "role"] == [
        ("Principal Officer, Banking", ROLE_URL), ("Principal Officer, Legal", second)]


@pytest.mark.parametrize("slug", ["test-person", "principal-officer-test-person"])
def test_role_url_naming_an_official_is_withheld(slug):
    url = f"https://www.gov.ie/en/x/roles/{slug}/"
    c = capture_department_page(page("<h2>Banking</h2>" + bio("Test Person", "Principal Officer, Banking", url)),
                                URL, "2026-12-28")
    assert c["blocks"][-1] == {"kind": "role", "title": "Principal Officer, Banking", "role_url": ""}
    assert "test-person" not in json.dumps(c)


def test_accented_holder_name_is_found_in_a_url():
    url = "https://www.gov.ie/en/x/roles/sean-o-test/"
    c = capture_department_page(page("<h2>Banking</h2>" + bio("Seán Ó Test", "Principal Officer, Banking", url)),
                                URL, "2026-12-28")
    assert c["blocks"][-1]["role_url"] == ""
