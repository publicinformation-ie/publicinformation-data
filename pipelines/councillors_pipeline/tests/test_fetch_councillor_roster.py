import json
from pathlib import Path

import pytest
import requests

import steps.fetch_councillor_roster.process as proc
from steps.fetch_councillor_roster.process import (
    BASE,
    CouncilMapError,
    RosterFetchFailed,
    load_council_map,
    run,
)

HERE = Path(__file__).parent
FIXTURES = HERE / "fixtures"
MAP = HERE.parent / "steps" / "fetch_councillor_roster" / "council_map.json"
LOCAL_AUTH = (HERE.parent.parent / "minutes_pipeline" / "steps"
              / "find_local_authorities" / "local_authorities.json")

# Fake ids: cavan = 1 (the scoped body used throughout), others follow.
_authorities = json.loads(LOCAL_AUTH.read_text(encoding="utf-8"))
AUTHORITIES = [
    {"public_body_id": 1 if a["slug"] == "cavan" else 100 + i,
     "slug": a["slug"], "name": a["name"]}
    for i, a in enumerate(_authorities)
]
INPUT = {"results": AUTHORITIES}
COUNCIL_MAP = load_council_map(MAP)

PAGES = {
    "/councillors": "index.html",
    "/councillors/council/cavan-county-council": "cavan-county-council.html",
    "/councillors/district/lea/ballyjamesduff": "ballyjamesduff.html",
    "/councillors/district/lea/cavan-belturbet": "cavan-belturbet.html",
    "/councillors/district/lea/bailieborough-cootehill": "bailieborough-cootehill.html",
}


def make_fetcher(overrides=None, drop=()):
    pages = dict(PAGES)
    if overrides:
        pages.update(overrides)

    def fetcher(url):
        path = url[len(BASE):] if url.startswith(BASE) else url
        if path in drop or path not in pages:
            raise requests.HTTPError(f"404 for {url}")
        name = pages[path]
        if name.startswith("<"):
            return name
        return (FIXTURES / name).read_text(encoding="utf-8")

    return fetcher


def test_cavan_roster():
    records, errors = run(INPUT, COUNCIL_MAP, fetcher=make_fetcher(), public_body=1)
    assert len(records) == 18 and errors == []
    assert all(r["authority_slug"] == "cavan" for r in records)
    assert all(r["public_body_id"] == 1 for r in records)
    assert all(r["council_last_update"] == "2026-09-03" for r in records)


def test_no_contact_data_in_records():
    records, _ = run(INPUT, COUNCIL_MAP, fetcher=make_fetcher(), public_body=1)
    assert not any("@" in str(v) or "tel:" in str(v)
                   for r in records for v in r.values())


def test_count_mismatch_skips_lea():
    fetcher = make_fetcher({"/councillors/district/lea/ballyjamesduff":
                            "ballyjamesduff-mismatch.html"})
    records, errors = run(INPUT, COUNCIL_MAP, fetcher=fetcher, public_body=1)
    assert {r["lea_slug"] for r in records} == {"bailieborough-cootehill", "cavan-belturbet"}
    assert [e["error_type"] for e in errors] == ["LeaCountMismatch"]
    ctx = errors[0]["context"]
    assert (ctx["csv_rows"], ctx["cards"], ctx["expected"]) == (5, 6, 6)


def test_failed_lea_fetch_is_error_not_fatal():
    fetcher = make_fetcher(drop={"/councillors/district/lea/ballyjamesduff"})
    records, errors = run(INPUT, COUNCIL_MAP, fetcher=fetcher, public_body=1)
    assert len(records) == 12 and errors[0]["error_type"] == "PageFetchFailed"


def test_council_page_without_leas_is_error():
    fetcher = make_fetcher({"/councillors/council/cavan-county-council": "<html></html>"})
    records, errors = run(INPUT, COUNCIL_MAP, fetcher=fetcher, public_body=1)
    assert records == []
    assert [e["error_type"] for e in errors] == ["NoLeasFound"]


def test_map_missing_authority_is_fatal():
    bad = {k: v for k, v in COUNCIL_MAP.items() if v != "cavan"}
    with pytest.raises(CouncilMapError, match="cavan"):
        run(INPUT, bad, fetcher=make_fetcher(), public_body=1)


def test_index_council_not_in_map_is_fatal():
    doctored = ('<a href="/councillors/council/narnia-county-council">x</a>'
                + (FIXTURES / "index.html").read_text(encoding="utf-8")
                .split("</body>")[0])
    fetcher = make_fetcher({"/councillors": doctored})
    with pytest.raises(CouncilMapError, match="narnia-county-council"):
        run(INPUT, COUNCIL_MAP, fetcher=fetcher, public_body=1)


def test_committed_map_covers_all_authorities():
    loaded = load_council_map(MAP)
    assert set(loaded.values()) == {a["slug"] for a in AUTHORITIES}
    assert len(loaded) == 31


def test_index_fetch_failure_is_fatal():
    with pytest.raises(RosterFetchFailed):
        run(INPUT, COUNCIL_MAP, fetcher=make_fetcher(drop={"/councillors"}),
            public_body=1)


def test_scoped_zero_records_preserves_existing_output(tmp_path, monkeypatch):
    out = tmp_path / "output.json"
    inp = tmp_path / "input.json"
    inp.write_text(json.dumps(INPUT), encoding="utf-8")
    good = {"results": [{"public_body_id": 1, "authority_slug": "cavan"}]}
    out.write_text(json.dumps(good), encoding="utf-8")
    monkeypatch.setattr(proc, "fetch_html", make_fetcher(
        {"/councillors/council/cavan-county-council": "<html></html>"}))
    monkeypatch.setattr("sys.argv", [
        "fetch_councillor_roster", "--input", str(inp), "--output", str(out),
        "--public-body", "1", "--force",
    ])
    with pytest.raises(SystemExit) as exc:
        proc.main()
    assert exc.value.code == 1
    assert json.loads(out.read_text(encoding="utf-8")) == good


def test_scoped_run_preserves_other_councils(tmp_path, monkeypatch):
    out = tmp_path / "output.json"
    inp = tmp_path / "input.json"
    inp.write_text(json.dumps(INPUT), encoding="utf-8")
    out.write_text(json.dumps({"results": [
        {"public_body_id": 999, "authority_slug": "other"},
        {"public_body_id": 1, "authority_slug": "cavan", "stale": True},
    ]}), encoding="utf-8")
    monkeypatch.setattr(proc, "fetch_html", make_fetcher())
    monkeypatch.setattr("sys.argv", [
        "fetch_councillor_roster", "--input", str(inp), "--output", str(out),
        "--public-body", "1", "--force",
    ])
    proc.main()
    results = json.loads(out.read_text(encoding="utf-8"))["results"]
    assert {"public_body_id": 999, "authority_slug": "other"} in results
    assert not any(r.get("stale") for r in results)
    assert sum(1 for r in results if r["public_body_id"] == 1) == 18
