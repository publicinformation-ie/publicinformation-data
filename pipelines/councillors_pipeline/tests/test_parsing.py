from pathlib import Path

import pytest

from steps.fetch_councillor_roster.parsing import (
    RosterLayoutChanged,
    parse_council_page,
    parse_index,
    parse_last_update,
    parse_lea_page,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _page(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_index_lists_31_councils():
    slugs = parse_index(_page("index.html"))
    assert len(slugs) == 31 and "cavan-county-council" in slugs


def test_index_without_councils_is_layout_change():
    with pytest.raises(RosterLayoutChanged):
        parse_index("<html><body>nothing</body></html>")


def test_last_update_parsed():
    assert parse_last_update("x Last update: 3rd September, 2026.") == "2026-09-03"
    assert parse_last_update("Last update: 21st Jan 2026") is None  # unknown month form


def test_council_page():
    page = parse_council_page(_page("cavan-county-council.html"))
    assert page["last_update"] == "2026-09-03"
    assert {l["lea_slug"]: l["count"] for l in page["leas"]} == {
        "bailieborough-cootehill": 6, "ballyjamesduff": 6, "cavan-belturbet": 6}
    assert any(l["lea_name"] == "Ballyjamesduff" for l in page["leas"])


def test_council_page_includes_municipal_districts():
    html = (
        '<a href="/councillors/district/municipal/athlone-moate">'
        '<span class="block text-xl font-bold text-gov-blue">Athlone-Moate</span>'
        '<span>15 councillors &middot; Athlone, Moate</span></a>'
        '<a href="/councillors/district/lea/athy">'
        '<span class="block text-xl">Athy</span>'
        '<span>5 councillors</span></a>'
    )
    page = parse_council_page(html)
    assert {l["lea_slug"]: (l["count"], l["kind"]) for l in page["leas"]} == {
        "athlone-moate": (15, "municipal"), "athy": (5, "lea")}


def test_council_page_without_leas():
    assert parse_council_page("<html></html>")["leas"] == []


def test_lea_page_missing_badge_does_not_steal_next_cards_party():
    html = (
        '<div><div><h2 class="text-2xl text-gov-blue">'
        '<small>Cllr.</small> Ann One</h2></div></div>'
        '<div><div><h2 class="text-2xl text-gov-blue">'
        '<small>Cllr.</small> Bob Two</h2>'
        '<span class="inline-flex rounded-full"><span>FF</span>'
        '<span>Fianna Fáil</span></span></div></div>'
    )
    page = parse_lea_page(html)
    assert [c["party_code"] for c in page["cards"]] == [None, "FF"]


def test_lea_page_decodes_entities_and_keeps_printed_names():
    page = parse_lea_page(_page("ballyjamesduff.html"))
    names = [f'{r["first_name"]} {r["last_name"]}' for r in page["csv_rows"]]
    assert names == ["Winston J. Bennett", "Philip Brady", "Noel Connell",
                     "TP O'Reilly", "Shane P O’Reilly", "Trevor Smith"]
    assert [c["name"] for c in page["cards"]] == names
    assert page["cards"][0]["party_code"] == "FG"
    assert all("email" not in r for r in page["csv_rows"])
