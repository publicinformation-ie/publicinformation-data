import pytest

from steps.normalize_person_names.roster_suggest import (
    TERM_START,
    build_suggestions,
    roster_key,
)

CAVEAT = ("Councillor names come from contactyourtd.ie, an independent, "
          "manually maintained aggregator that is not an official source. "
          "Its list may lag resignations and co-options. Treat each "
          "suggestion as a lead to confirm, not as proof.")


def occ(display, date="2025-03-01", slug="x"):
    return {"public_body_slug": slug, "meeting_date": date,
            "proposer": display, "seconder": None}


def entry(key, display, merged_from=None, slug="x"):
    return {"public_body_slug": slug, "key": key, "display": display,
            "merged_from": merged_from or [], "count": 1}


def roster_rec(first, last, slug="x", lea="Area"):
    name = f"{first} {last}"
    return {
        "councillor_id": f"{slug}/{first.lower()}-{last.lower()}",
        "name": name, "first_name": first, "last_name": last,
        "authority_slug": slug, "public_body_id": 1, "lea_name": lea,
        "party_code": "FG",
        "provenance": {
            "source": "contactyourtd.ie", "official": False,
            "source_url": "https://www.contactyourtd.ie/councillors/district/lea/area",
            "council_last_update": "2026-09-03",
            "fetched_at": "2026-12-15T00:00:00+00:00", "caveat": CAVEAT,
        },
    }


def review(initial=(), surname=(), spelling=()):
    return {
        "initial_full": {"candidates": [], "ambiguous": list(initial)},
        "surname_only": {"candidates": [], "ambiguous": list(surname)},
        "surname_spelling": list(spelling),
    }


def by_source(doc, kind="suggestions"):
    return {s["source_key"]: s for s in doc[kind]}


def test_roster_key_splits_allcaps_initials():
    assert roster_key("TP", "O'Reilly") == ("t p oreilly", True)
    assert roster_key("Philip", "Brady") == ("philip brady", False)


def test_initial_merge_when_single_roster_match():
    records = [occ("C. Kelly"), occ("Clifford Kelly")]
    registry = [entry("c kelly", "C. Kelly"), entry("clifford kelly", "Clifford Kelly")]
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")], records, registry,
        review(initial=[{"public_body_slug": "x", "initial_key": "c kelly"}]))
    s = by_source(doc)["c kelly"]
    assert s["kind"] == "merge" and s["target_key"] == "clifford kelly"
    assert s["case"] == "initial" and s["approved"] is False
    assert s["roster"]["name"] == "Clifford Kelly"


def test_initial_multiple_roster_matches_unsettled():
    records = [occ("C. Kelly")]
    registry = [entry("c kelly", "C. Kelly")]
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly"), roster_rec("Cathal", "Kelly")],
        records, registry,
        review(initial=[{"public_body_slug": "x", "initial_key": "c kelly"}]))
    assert doc["suggestions"] == []
    assert doc["unsettled"][0]["reason"] == "multiple_roster_matches"


def test_surname_only_single_and_none():
    records = [occ("Brady"), occ("Philip Brady"), occ("Doyle")]
    registry = [entry("brady", "Brady"), entry("philip brady", "Philip Brady"),
                entry("doyle", "Doyle")]
    doc = build_suggestions(
        [roster_rec("Philip", "Brady")], records, registry,
        review(surname=[{"public_body_slug": "x", "surname_key": "brady"},
                        {"public_body_slug": "x", "surname_key": "doyle"}]))
    s = by_source(doc)["brady"]
    assert s["kind"] == "merge" and s["target_key"] == "philip brady"
    u = {u["source_key"]: u for u in doc["unsettled"]}
    assert u["doyle"]["reason"] == "no_roster_match"


def test_spelling_merges_into_roster_spelling():
    records = [occ("S. McGuiness"), occ("Sean McGuinness")]
    registry = [entry("s mcguiness", "S. McGuiness"),
                entry("sean mcguinness", "Sean McGuinness")]
    spelling = [{"public_body_slug": "x", "surname_a": "mcguiness",
                 "surname_b": "mcguinness", "keys_a": ["s mcguiness"],
                 "keys_b": ["sean mcguinness"]}]
    doc = build_suggestions([roster_rec("Sean", "McGuinness")], records,
                            registry, review(spelling=spelling))
    s = by_source(doc)["s mcguiness"]
    assert s["kind"] == "merge" and s["target_key"] == "sean mcguinness"
    assert s["case"] == "spelling"


def test_spelling_both_on_roster_confirmed_distinct():
    records = [occ("S. McGuiness"), occ("Sean McGuinness")]
    registry = [entry("s mcguiness", "S. McGuiness"),
                entry("sean mcguinness", "Sean McGuinness")]
    spelling = [{"public_body_slug": "x", "surname_a": "mcguiness",
                 "surname_b": "mcguinness", "keys_a": ["s mcguiness"],
                 "keys_b": ["sean mcguinness"]}]
    doc = build_suggestions(
        [roster_rec("Sean", "McGuinness"), roster_rec("Shane", "McGuiness")],
        records, registry, review(spelling=spelling))
    assert doc["suggestions"] == []
    assert any(u["reason"] == "confirmed_distinct" for u in doc["unsettled"])


def test_spans_earlier_term_not_suggested():
    records = [occ("C. Kelly", date="2023-05-01"), occ("Clifford Kelly")]
    registry = [entry("c kelly", "C. Kelly"), entry("clifford kelly", "Clifford Kelly")]
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")], records, registry,
        review(initial=[{"public_body_slug": "x", "initial_key": "c kelly"}]))
    assert doc["suggestions"] == []
    assert doc["unsettled"][0]["reason"] == "spans_earlier_term"
    assert TERM_START == "2024-06-07"


def test_registry_name_differs_for_nickname():
    records = [occ("Bray"), occ("Michael Bray")]
    registry = [entry("bray", "Bray"), entry("michael bray", "Michael Bray")]
    doc = build_suggestions(
        [roster_rec("Mike", "Bray")], records, registry,
        review(surname=[{"public_body_slug": "x", "surname_key": "bray"}]))
    assert doc["suggestions"] == []
    u = doc["unsettled"][0]
    assert u["reason"] == "registry_name_differs"
    assert "michael bray" in str(u["detail"])


def test_display_change_when_no_full_entry():
    records = [occ("C. Kelly")]
    registry = [entry("c kelly", "C. Kelly")]
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")], records, registry,
        review(initial=[{"public_body_slug": "x", "initial_key": "c kelly"}]))
    s = by_source(doc)["c kelly"]
    assert s["kind"] == "display_change" and s["display"] == "Clifford Kelly"


def test_tp_initials_split_flagged():
    records = [occ("T. P. O'Reilly")]
    registry = [entry("t p oreilly", "T. P. O'Reilly")]
    doc = build_suggestions(
        [roster_rec("TP", "O'Reilly")], records, registry,
        review(initial=[{"public_body_slug": "x", "initial_key": "t p oreilly"}]))
    s = by_source(doc)["t p oreilly"]
    assert s["kind"] == "display_change"
    assert "roster_initials_split" in s.get("flags", [])


def test_not_on_roster_lists_current_term_absent_keys():
    records = [occ("Gone Person"), occ("Philip Brady")]
    registry = [entry("gone person", "Gone Person"),
                entry("philip brady", "Philip Brady")]
    doc = build_suggestions([roster_rec("Philip", "Brady")], records,
                            registry, review())
    assert [r["key"] for r in doc["not_on_roster"]] == ["gone person"]


def test_already_settled_key_skipped():
    records = [occ("C. Kelly"), occ("Clifford Kelly")]
    registry = [entry("c kelly", "C. Kelly"),
                entry("clifford kelly", "Clifford Kelly",
                      merged_from=["c kelly"])]
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")], records, registry,
        review(initial=[{"public_body_slug": "x", "initial_key": "c kelly"}]))
    assert "c kelly" not in by_source(doc)
    assert all(u["source_key"] != "c kelly" for u in doc["unsettled"])


def test_caveat_and_council_last_update_from_roster():
    doc = build_suggestions([roster_rec("Philip", "Brady")], [], [], review())
    assert doc["caveat"] == CAVEAT
    assert doc["council_last_update"] == {"x": "2026-09-03"}
    assert doc["term_start"] == "2024-06-07"
