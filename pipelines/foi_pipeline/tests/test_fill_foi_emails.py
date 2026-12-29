import json

import pytest

from lib.file_utils import write_json
from steps.export_status.process import merge
from steps.fill_foi_emails.process import main

PAGE = "https://foi.gov.ie/foi_units/a/"


def entry(email, officer="FOI Officer", bid=1, url=PAGE):
    return {"public_body_id": bid, "foigovie_email": email,
            "foigovie_officer_name": officer, "foigovie_url": url}


def _body(bid):
    return {"public_body_id": bid, "name": f"Body {bid}", "official_website_url": None,
            "category": "public body", "status": {
                "website_url": {"url": None, "status": "not_attempted"},
                "foi_page": {"url": None, "status": "not_attempted"},
                "foi_email": {"email": None, "status": "not_attempted"},
                "disclosures_page": {"url": None, "status": "not_attempted"}}}


def _scraped(email, bid=1, **extra):
    return {"public_body_id": bid, "foi_email": email, "email_status": "found", **extra}


class Pipeline:
    def __init__(self, root):
        self.steps = root / "foi_pipeline" / "steps"
        self.step_dir = self.steps / "fill_foi_emails"
        self.directory = root / "foigovie_pipeline/steps/apply_overrides/output.json"
        self.step_dir.mkdir(parents=True)

    def write(self, directory=(), get=(), pages=(), override=(), withdrawn=None, bodies=(1,)):
        files = {
            self.steps / "find_public_bodies_subject_to_foi/output.json":
                {"public_bodies": [_body(b) for b in bodies]},
            self.steps / "get_foi_emails/output.json": {"results": list(get)},
            self.steps / "find_foi_email_pages/output.json": {"results": list(pages)},
            self.steps / "export_status/withdrawn.json": withdrawn or {},
            self.directory: {"results": list(directory)},
            self.step_dir / "override.json": list(override),
        }
        for path, data in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            write_json(path, data)

    def run(self, *extra):
        main(["--input", str(self.step_dir), "--output", str(self.step_dir / "output.json"), *extra],
             step_dir=self.step_dir)
        read = lambda name: json.loads((self.step_dir / name).read_text())
        return read("output.json")["results"], read("errors.json")


@pytest.fixture
def pipeline(tmp_path):
    return Pipeline(tmp_path)


def test_single_directory_address_is_used_with_its_case(pipeline):
    pipeline.write([entry("FOI@A.ie"), entry("foi@a.ie"), entry("")])
    assert pipeline.run() == ([{
        "public_body_id": 1, "name": "Body 1", "foi_email": "FOI@A.ie",
        "email_status": "found", "source": "foi.gov.ie", "source_url": PAGE}], [])


@pytest.mark.parametrize("entries, error_type", [
    ([], "NoDirectoryEntry"),
    ([entry(None)], "NoDirectoryEntry"),
    ([entry("foi@.dias.ie")], "InvalidDirectoryEmail"),
    ([entry("foi@stpatrickskilkenny,ie")], "InvalidDirectoryEmail"),
    ([entry("foi@msletb.ie;")], "InvalidDirectoryEmail"),
    ([entry("a@x.ie; b@x.ie")], "InvalidDirectoryEmail"),
    ([entry("foi@x..ie")], "InvalidDirectoryEmail"),
    ([entry(".foi@x.ie")], "InvalidDirectoryEmail"),
    ([entry("foi@x")], "InvalidDirectoryEmail"),
    ([entry("a@x.ie"), entry("b@x.ie")], "ConflictingDirectoryEmails"),
    ([entry("jmurphy@x.ie", "Jane Murphy")], "NamedPersonDirectoryEmail"),
    ([entry("sean.o@x.ie", "Seán Ó Briain")], "NamedPersonDirectoryEmail"),
    ([entry("tobrien@x.ie", "Tom O'Brien")], "NamedPersonDirectoryEmail"),
    ([entry("mary@x.ie", "Ann Lee"), entry("mary@x.ie", "Mary Byrne")], "NamedPersonDirectoryEmail"),
])
def test_rejections_are_logged(pipeline, entries, error_type):
    pipeline.write(entries)
    records, errors = pipeline.run()
    assert records == [] and [e["error_type"] for e in errors] == [error_type]
    assert errors[0]["context"]["public_body_id"] == 1
    assert errors[0]["context"]["name"] == "Body 1"
    assert errors[0]["context"]["addresses"] == list(dict.fromkeys(
        e["foigovie_email"] for e in entries if e["foigovie_email"]))
    assert errors[0]["context"]["foigovie_url"] == (PAGE if entries else None)


@pytest.mark.parametrize("email, officer", [
    ("foi@x.ie", "Foi Murphy"),
    ("murphy.foi@x.ie", "Jane Murphy"),
    ("freedom@x.ie", "Freedom Jones"),
    ("foi.officer@x.ie", "FOI Officer"),
    ("information@x.ie", "Information Release Department"),
    ("info@x.ie", "Jo Ng"),
])
def test_role_addresses_are_not_a_persons(pipeline, email, officer):
    pipeline.write([entry(email, officer)])
    records, errors = pipeline.run()
    assert ([r["foi_email"] for r in records], errors) == ([email], [])


def test_withdrawn_address_is_rejected_whatever_its_case(pipeline):
    pipeline.write([entry("FOI@a.ie")], withdrawn={"foi@a.ie": "wrong body"})
    records, errors = pipeline.run()
    assert records == [] and errors[0]["error_type"] == "WithdrawnDirectoryEmail"


@pytest.mark.parametrize("sources", [
    {"get": [_scraped("s@a.ie")]},
    {"pages": [_scraped("s@a.ie", confidence="high")]},
])
def test_body_with_a_published_email_gets_nothing(pipeline, sources):
    pipeline.write([entry("foi@a.ie")], **sources)
    assert pipeline.run() == ([], [])


@pytest.mark.parametrize("sources", [
    {"get": [{"public_body_id": 1, "foi_email": "bad", "email_status": "invalid"}]},
    {"pages": [_scraped("s@a.ie", confidence="medium")]},
    {"get": [_scraped("s@a.ie")], "withdrawn": {"s@a.ie": "gone"}},
])
def test_unpublished_scraped_email_is_replaced(pipeline, sources):
    pipeline.write([entry("foi@a.ie")], **sources)
    assert [r["foi_email"] for r in pipeline.run()[0]] == ["foi@a.ie"]


OVERRIDE = {"public_body_id": 1, "name": "Body 1", "foi_email": "new@a.ie",
            "source_url": "https://a.ie/contact", "reason": "confirmed"}


def test_override_wins_over_scraped_and_directory(pipeline):
    pipeline.write([entry("foi@a.ie")], get=[_scraped("s@a.ie")], override=[OVERRIDE])
    records, errors = pipeline.run()
    assert errors == [] and records == [{
        "public_body_id": 1, "name": "Body 1", "foi_email": "new@a.ie",
        "email_status": "found", "source": "override",
        "source_url": "https://a.ie/contact", "overridden": True}]


@pytest.mark.parametrize("override", [
    [{k: v for k, v in OVERRIDE.items() if k != field}]
    for field in ("public_body_id", "name", "foi_email", "source_url", "reason")
] + [[{**OVERRIDE, "foi_email": "a@x.ie; b@x.ie"}], [OVERRIDE, OVERRIDE]])
def test_bad_override_is_fatal(pipeline, override):
    pipeline.write(override=override)
    with pytest.raises(SystemExit) as e:
        pipeline.run()
    assert e.value.code != 0


def test_override_for_a_body_not_in_scope_is_logged(pipeline):
    pipeline.write([entry("foi@a.ie")], override=[{**OVERRIDE, "public_body_id": 9}])
    assert [e["error_type"] for e in pipeline.run()[1]] == ["OverrideNotApplied"]


def test_scoped_run_keeps_other_bodies(pipeline):
    pipeline.write([entry("foi@a.ie"), entry("foi@b.ie", bid=2), entry(None, bid=3)],
                   bodies=(1, 2, 3))
    records, errors = pipeline.run()
    assert pipeline.run("--public-body", "1") == (records[1:] + records[:1], errors)


def _merged(pipeline):
    steps = ["get_foi_emails", "find_foi_email_pages", "fill_foi_emails", "export_status"]
    return merge(pipeline.steps, steps)[0]["status"]["foi_email"]


def test_export_publishes_directory_email_with_source(pipeline):
    pipeline.write([entry("foi@a.ie")])
    pipeline.run()
    assert _merged(pipeline) == {"email": "foi@a.ie", "status": "success", "source_url": PAGE}


def test_export_marks_only_overrides_verified(pipeline):
    pipeline.write(get=[_scraped("s@a.ie", overridden=True)], override=[OVERRIDE])
    pipeline.run()
    assert _merged(pipeline) == {"email": "new@a.ie", "status": "success",
                                 "source_url": OVERRIDE["source_url"], "verified": True}


def test_export_fills_over_a_withdrawn_scraped_email(pipeline):
    pipeline.write([entry("foi@a.ie")], get=[_scraped("s@a.ie")], withdrawn={"s@a.ie": "gone"})
    pipeline.run()
    assert _merged(pipeline)["email"] == "foi@a.ie"


def test_export_keeps_a_newer_scraped_email_over_stale_directory_output(pipeline):
    pipeline.write([entry("foi@a.ie")])
    pipeline.run()
    pipeline.write(get=[_scraped("s@a.ie")])
    assert _merged(pipeline) == {"email": "s@a.ie", "status": "success"}


@pytest.mark.parametrize("override", [(), (OVERRIDE,)])
def test_export_withdrawn_still_wins(pipeline, override):
    pipeline.write([entry("foi@a.ie")], override=override)
    pipeline.run()
    write_json(pipeline.steps / "export_status/withdrawn.json",
               {"FOI@a.ie": "x", "NEW@a.ie": "x"})
    assert _merged(pipeline) == {"email": None, "status": "failed", "verified": False}


def test_public_status_object_carries_source_url():
    from lib.publish_public_bodies import build_status_object
    raw = {"email": "foi@a.ie", "status": "success", "source_url": PAGE}
    assert build_status_object(raw, "email") == raw
    assert "source_url" not in build_status_object({**raw, "email": None}, "email")


def test_csv_has_the_source_url_after_verified():
    from lib.publish_public_bodies import transform_to_csv_rows
    record = {"@id": "i", "name": "n", "type": "t", "foi_subject": True, "foi_scope": "s",
              "slug": "n", "foi_email": {"email": "a@x.ie", "status": "success", "source_url": PAGE},
              "foi_page": {"url": "https://a.ie", "status": "success", "source_url": PAGE}}
    fields, rows = transform_to_csv_rows([record])
    assert fields[fields.index("foi_email_verified") + 1] == "foi_email_source_url"
    assert rows[0]["foi_email_source_url"] == PAGE
    assert set(rows[0]) == set(fields)


def _source(sources, tmp_path):
    p = Pipeline(tmp_path)
    p.write(**sources)
    return _merged(p).get("source_url")


@pytest.mark.parametrize("sources, expected", [
    ({"get": [_scraped("s@a.ie", foi_page_url="https://a.ie/foi")]}, "https://a.ie/foi"),
    ({"get": [_scraped("s@a.ie", foi_page_url="https://a.ie/foi", overridden=True)]}, None),
    ({"get": [_scraped("s@a.ie", foi_page_url="https://a.ie/foi", overridden=True,
                       source_url="https://a.ie/seen")]}, "https://a.ie/seen"),
    # pages passes get's record through unchanged: the scraped page stays
    ({"get": [_scraped("s@a.ie", foi_page_url="https://a.ie/foi")],
      "pages": [_scraped("s@a.ie", foi_page_url="https://a.ie/foi")]}, "https://a.ie/foi"),
    ({"pages": [_scraped("s@a.ie", foi_page_url="https://a.ie/foi", confidence="high",
                         source_page_url="https://a.ie/contact")]}, "https://a.ie/contact"),
    ({"get": [_scraped("s@a.ie", foi_page_url="https://a.ie/foi")],
      "pages": [_scraped("o@a.ie", foi_page_url="https://a.ie/foi", overridden=True)]}, None),
    ({"get": [_scraped("s@a.ie", foi_page_url="")]}, None),
    ({"get": [_scraped("s@a.ie", foi_page_url="https://a.ie/foi")],
      "withdrawn": {"https://a.ie/foi": "hacked"}}, None),
])
def test_export_source_url_of_scraped_emails(sources, expected, tmp_path):
    assert _source(sources, tmp_path) == expected


@pytest.mark.parametrize("sources", [
    {"get": [_scraped("s@a.ie", foi_page_url="https://a.ie/foi")], "withdrawn": {"s@a.ie": "x"}},
    {"get": [{"public_body_id": 1, "foi_email": None, "email_status": "not_found",
              "foi_page_url": "https://a.ie/foi"}]},
])
def test_no_source_url_without_an_email(sources, tmp_path):
    assert _source(sources, tmp_path) is None
