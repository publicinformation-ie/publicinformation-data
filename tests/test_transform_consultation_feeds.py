import xml.etree.ElementTree as ET

import pytest

from scripts.transform_consultation_feeds import (
    build_record,
    build_records,
    load_register,
    publish,
    render_opml,
    transform_to_csv_rows,
    transform_to_jsonld,
)
from src.lib.body_refs import BASE_URI
from src.lib.dataset_publish import render_csv, render_jsonld

BODY_NAMES = {
    "carlow-county-council": "Carlow County Council",
    "offaly-county-council": "Offaly County Council",
}


def _row(slug="carlow-county-council", **overrides):
    row = {
        "public_body_slug": slug,
        "consultation_url": "https://consult.carlow.ie/en/browse",
        "feed_url": "https://consult.carlow.ie/en/rss/consultations/open.xml",
        "platform": "civiq",
        "checked_on": "2026-12-12",
    }
    row.update(overrides)
    return row


def test_build_record_shape():
    assert build_record(_row(), BODY_NAMES) == {
        "@id": f"{BASE_URI}/consultation-feeds/carlow-county-council",
        "@type": "cf:ConsultationFeed",
        "public_body": f"{BASE_URI}/body/carlow-county-council",
        "consultation_url": "https://consult.carlow.ie/en/browse",
        "feed_url": "https://consult.carlow.ie/en/rss/consultations/open.xml",
        "platform": "civiq",
        "checked_on": "2026-12-12",
    }


def test_build_record_raises_for_unknown_slug():
    with pytest.raises(ValueError, match="not-a-council"):
        build_record(_row("not-a-council"), BODY_NAMES)


def test_build_record_raises_for_unknown_platform():
    with pytest.raises(ValueError, match="unknown platform"):
        build_record(_row(platform="granicus"), BODY_NAMES)


def test_build_records_raises_for_duplicate_council_or_feed():
    with pytest.raises(ValueError, match="Duplicate public_body_slug"):
        build_records([_row(), _row()], BODY_NAMES)
    with pytest.raises(ValueError, match="Duplicate feed_url"):
        build_records([
            _row(),
            _row("offaly-county-council", platform="wordpress"),
        ], BODY_NAMES)


def test_transform_to_jsonld_wraps_records_in_graph():
    records = [build_record(_row(), BODY_NAMES)]
    doc = transform_to_jsonld(records)
    assert doc["@graph"] == records
    assert doc["@context"]["cf"] == f"{BASE_URI}/ns/cf#"
    assert doc["@context"]["public_body"] == {"@id": "cf:publicBody", "@type": "@id"}


def test_transform_to_csv_rows_flattens_records():
    records = [build_record(_row(checked_on="2026-12-12"), BODY_NAMES)]
    fieldnames, rows = transform_to_csv_rows(records)
    assert fieldnames == ["id", "public_body", "consultation_url", "feed_url", "platform", "checked_on"]
    assert rows == [{
        "id": f"{BASE_URI}/consultation-feeds/carlow-county-council",
        "public_body": f"{BASE_URI}/body/carlow-county-council",
        "consultation_url": "https://consult.carlow.ie/en/browse",
        "feed_url": "https://consult.carlow.ie/en/rss/consultations/open.xml",
        "platform": "civiq",
        "checked_on": "2026-12-12",
    }]


def test_render_opml_lists_each_feed_titled_by_council():
    records = [
        build_record(_row(), BODY_NAMES),
        build_record(_row(
            "offaly-county-council",
            consultation_url="https://www.offaly.ie/c/public-consultations/",
            feed_url="https://www.offaly.ie/c/public-consultations/feed/",
            platform="wordpress",
        ), BODY_NAMES),
    ]
    root = ET.fromstring(render_opml(records, BODY_NAMES))
    outlines = root.findall("./body/outline")
    assert [(o.get("text"), o.get("xmlUrl"), o.get("type")) for o in outlines] == [
        ("Carlow County Council", "https://consult.carlow.ie/en/rss/consultations/open.xml", "rss"),
        ("Offaly County Council", "https://www.offaly.ie/c/public-consultations/feed/", "rss"),
    ]


def test_load_register_rejects_empty_field_and_bad_date(tmp_path):
    path = tmp_path / "feeds.csv"
    header = "public_body_slug,consultation_url,feed_url,platform,checked_on\n"
    path.write_text(header + "carlow-county-council,https://x.ie,,civiq,2026-12-12\n")
    with pytest.raises(ValueError, match="empty feed_url"):
        load_register(path)
    path.write_text(header + "carlow-county-council,https://x.ie,https://x.ie/f,civiq,12/12/2026\n")
    with pytest.raises(ValueError, match="checked_on is not an ISO date"):
        load_register(path)
    path.write_text(header + "carlow-county-council,http://x.ie,https://x.ie/f,civiq,2026-12-12\n")
    with pytest.raises(ValueError, match="is not an https URL"):
        load_register(path)


HEADER = (
    "@prefix dct: <http://purl.org/dc/terms/> .\n"
    "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n"
    "<https://example.ie/dataset/consultation-feeds>\n"
    '    dct:modified "{date}"^^xsd:date ;\n'
    "    .\n"
)


def test_publish_writes_files_and_stamps_ttl_when_content_changed(tmp_path):
    jsonld_path = tmp_path / "consultation-feeds.jsonld"
    csv_path = tmp_path / "consultation-feeds.csv"
    opml_path = tmp_path / "consultation-feeds.opml"
    ttl_path = tmp_path / "dataset-consultation-feeds.ttl"
    ttl_path.write_text(HEADER.format(date="2020-01-01"))
    jsonld_data = {"@graph": [{"@id": "x"}]}
    fieldnames, rows = ["id"], [{"id": "1"}]

    changed = publish(
        jsonld_data, fieldnames, rows, b"<opml/>",
        jsonld_path=jsonld_path, csv_path=csv_path, opml_path=opml_path, ttl_path=ttl_path,
    )

    assert changed is True
    assert jsonld_path.read_bytes() == render_jsonld(jsonld_data)
    assert csv_path.read_bytes() == render_csv(fieldnames, rows)
    assert opml_path.read_bytes() == b"<opml/>"
    assert '"2020-01-01"' not in ttl_path.read_text()


def _fake_urlopen(body, status=200):
    import contextlib

    @contextlib.contextmanager
    def fake(request, timeout=None):
        class Response:
            def read(self):
                return body

        response = Response()
        response.status = status
        yield response

    return fake


def test_check_feed_reports_ok_empty_and_fail(monkeypatch):
    import scripts.check_consultation_feeds as checker

    feed_with_item = b"<rss version='2.0'><channel><title>t</title><item/></channel></rss>"
    feed_empty = b"<rss version='2.0'><channel><title>t</title></channel></rss>"

    monkeypatch.setattr(checker.urllib.request, "urlopen", _fake_urlopen(feed_with_item))
    status, detail = checker.check_feed("https://example.ie/feed")
    assert status == "ok" and "1 item" in detail

    monkeypatch.setattr(checker.urllib.request, "urlopen", _fake_urlopen(feed_empty))
    status, detail = checker.check_feed("https://example.ie/feed")
    assert status == "empty"

    monkeypatch.setattr(checker.urllib.request, "urlopen", _fake_urlopen(b"<html>nope</html>"))
    status, detail = checker.check_feed("https://example.ie/not-a-feed")
    assert status == "fail"


def test_publish_is_noop_when_content_identical(tmp_path):
    jsonld_path = tmp_path / "consultation-feeds.jsonld"
    csv_path = tmp_path / "consultation-feeds.csv"
    opml_path = tmp_path / "consultation-feeds.opml"
    ttl_path = tmp_path / "dataset-consultation-feeds.ttl"
    ttl_path.write_text(HEADER.format(date="2020-01-01"))
    jsonld_data = {"@graph": [{"@id": "x"}]}
    fieldnames, rows = ["id"], [{"id": "1"}]
    jsonld_path.write_bytes(render_jsonld(jsonld_data))
    csv_path.write_bytes(render_csv(fieldnames, rows))
    opml_path.write_bytes(b"<opml/>")

    changed = publish(
        jsonld_data, fieldnames, rows, b"<opml/>",
        jsonld_path=jsonld_path, csv_path=csv_path, opml_path=opml_path, ttl_path=ttl_path,
    )

    assert changed is False
    assert '"2020-01-01"' in ttl_path.read_text()
