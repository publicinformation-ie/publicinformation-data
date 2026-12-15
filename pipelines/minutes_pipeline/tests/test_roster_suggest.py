import json

import pytest

from steps.normalize_person_names.apply_roster_suggestions import (
    apply_suggestions,
)
from steps.normalize_person_names.roster_suggest import (
    TERM_START,
    build_suggestions,
    roster_key,
)

CAVEAT = ("Councillor names come from contactyourtd.ie, an independent, "
          "manually maintained aggregator that is not an official source. "
          "Its list may lag resignations and co-options. Treat each "
          "suggestion as a lead to confirm, not as proof.")


def occ(display, date: str | None = "2025-03-01", slug="x"):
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
    assert [s for s in doc["suggestions"] if s["kind"] != "link"] == []
    assert any(u["reason"] == "confirmed_distinct" for u in doc["unsettled"])


def test_spans_earlier_term_not_suggested():
    records = [occ("C. Kelly", date="2023-05-01"), occ("Clifford Kelly")]
    registry = [entry("c kelly", "C. Kelly"), entry("clifford kelly", "Clifford Kelly")]
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")], records, registry,
        review(initial=[{"public_body_slug": "x", "initial_key": "c kelly"}]))
    assert [s for s in doc["suggestions"] if s["kind"] != "link"] == []
    assert doc["unsettled"][0]["reason"] == "spans_earlier_term"
    assert TERM_START == "2024-06-07"


def test_undated_occurrence_blocks_current_term_suggestion():
    records = [occ("C. Kelly", date=None), occ("C. Kelly"),
               occ("Clifford Kelly")]
    registry = [entry("c kelly", "C. Kelly"),
                entry("clifford kelly", "Clifford Kelly")]
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")], records, registry,
        review(initial=[{"public_body_slug": "x", "initial_key": "c kelly"}]))
    assert [s for s in doc["suggestions"] if s["kind"] != "link"] == []
    assert doc["unsettled"][0]["reason"] == "spans_earlier_term"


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


def _suggestion(**over):
    s = {
        "suggestion_id": "x/c kelly", "kind": "merge", "case": "initial",
        "public_body_slug": "x", "source_key": "c kelly",
        "source_count": 2, "source_range": ["2025-01-01", "2025-02-01"],
        "target_key": "clifford kelly", "target_count": 3,
        "target_range": ["2025-01-01", "2025-03-01"],
        "roster": {"councillor_id": "x/clifford-kelly",
                   "name": "Clifford Kelly", "lea_name": "Area",
                   "source_url": "https://example.invalid/lea"},
        "approved": True,
    }
    s.update(over)
    return s


def _doc(suggestions):
    return {"caveat": CAVEAT, "term_start": TERM_START,
            "council_last_update": {"x": "2026-09-03"},
            "suggestions": suggestions, "unsettled": [], "not_on_roster": []}


def test_apply_merge():
    registry = [entry("c kelly", "C. Kelly"), entry("clifford kelly", "Clifford Kelly")]
    registry[0]["count"], registry[1]["count"] = 2, 3
    new, applied, skipped = apply_suggestions(registry, _doc([_suggestion()]))
    assert skipped == [] and applied == ["x/c kelly"]
    assert len(new) == 1
    t = new[0]
    assert t["key"] == "clifford kelly" and t["merged_from"] == ["c kelly"]
    assert t["count"] == 5 and t["source_method"] == "manual"
    assert t["reason"] == (
        "roster (contactyourtd.ie, unofficial, list dated 2026-09-03): "
        "sole current x councillor matching 'c kelly' is Clifford Kelly")


def test_apply_merge_carries_source_merged_from_aliases():
    registry = [entry("c kelly", "C. Kelly", merged_from=["kelly c"]),
                entry("clifford kelly", "Clifford Kelly")]
    new, applied, skipped = apply_suggestions(registry, _doc([_suggestion()]))
    assert skipped == [] and applied == ["x/c kelly"]
    assert len(new) == 1
    assert new[0]["merged_from"] == ["c kelly", "kelly c"]


def test_review_candidate_not_in_registry_not_suggested():
    records = [occ("C. Kelly"), occ("Clifford Kelly")]
    registry = [entry("clifford kelly", "Clifford Kelly")]
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")], records, registry,
        review(initial=[{"public_body_slug": "x", "initial_key": "c kelly"}]))
    assert "c kelly" not in by_source(doc)


def test_apply_display_change_unapproved_and_stale():
    registry = [entry("brady", "Brady")]
    display = _suggestion(kind="display_change", display="Philip Brady",
                          source_key="brady", suggestion_id="x/brady")
    display.pop("target_key"); display.pop("target_count"); display.pop("target_range")
    ghost = _suggestion(kind="display_change", display="Ghost Person",
                        source_key="ghost person", suggestion_id="x/ghost person")
    ghost.pop("target_key"); ghost.pop("target_count"); ghost.pop("target_range")
    stale_merge = _suggestion(source_key="brady", suggestion_id="x/brady",
                              target_key="missing person")
    unapproved = {**display, "approved": False}
    new, applied, skipped = apply_suggestions(
        registry, _doc([unapproved, ghost, stale_merge]))
    assert new == registry and applied == []
    assert len(skipped) == 2
    assert any("ghost person" in s for s in skipped)
    assert any("missing person" in s for s in skipped)

    new2, applied2, skipped2 = apply_suggestions(registry, _doc([display]))
    assert skipped2 == [] and applied2 == ["x/brady"]
    assert new2[0]["display"] == "Philip Brady"
    assert new2[0]["source_method"] == "manual" and "unofficial" in new2[0]["reason"]


def test_suggest_cli_writes_review_and_digest(tmp_path, monkeypatch):
    import steps.normalize_person_names.suggest_from_roster as cli

    (tmp_path / "roster.json").write_text(
        json.dumps({"results": [roster_rec("Clifford", "Kelly")]}), encoding="utf-8")
    (tmp_path / "corpus.json").write_text(
        json.dumps({"results": [occ("C. Kelly"), occ("Clifford Kelly")]}),
        encoding="utf-8")
    (tmp_path / "registry.json").write_text(
        json.dumps([entry("c kelly", "C. Kelly"),
                    entry("clifford kelly", "Clifford Kelly")]), encoding="utf-8")
    (tmp_path / "review.json").write_text(
        json.dumps(review(initial=[{"public_body_slug": "x",
                                    "initial_key": "c kelly"}])), encoding="utf-8")
    out = tmp_path / "out"
    monkeypatch.setattr("sys.argv", [
        "suggest_from_roster", "--roster", str(tmp_path / "roster.json"),
        "--corpus", str(tmp_path / "corpus.json"),
        "--registry", str(tmp_path / "registry.json"),
        "--review", str(tmp_path / "review.json"),
        "--out-dir", str(out),
    ])
    cli.main()
    doc = json.loads((out / "roster-review.json").read_text(encoding="utf-8"))
    assert doc["suggestions"][0]["target_key"] == "clifford kelly"
    md = (out / "roster-review.md").read_text(encoding="utf-8")
    assert md.startswith(CAVEAT)
    assert "| x | 2026-09-03 |" in md
    assert "clifford kelly" in md


def test_approved_changes_survive_regeneration():
    from steps.normalize_person_names.generate_persons import (
        build_entries,
        merge_with_existing,
    )

    records = [occ("C. Kelly"), occ("C. Kelly"), occ("Clifford Kelly"),
               occ("Brady")]
    registry = build_entries(records)
    display = _suggestion(kind="display_change", display="Philip Brady",
                          source_key="brady", suggestion_id="x/brady")
    display.pop("target_key"); display.pop("target_count"); display.pop("target_range")
    applied, applied_ids, skipped = apply_suggestions(
        registry, _doc([_suggestion(), display]))
    assert skipped == []

    regenerated, removed = merge_with_existing(build_entries(records), applied)
    assert removed == []
    by_key = {e["key"]: e for e in regenerated}
    assert "c kelly" not in by_key
    assert by_key["clifford kelly"]["merged_from"] == ["c kelly"]
    assert by_key["clifford kelly"]["source_method"] == "manual"
    assert "unofficial" in by_key["clifford kelly"]["reason"]
    assert by_key["clifford kelly"]["councillor_id"] == "x/clifford-kelly"
    assert by_key["brady"]["display"] == "Philip Brady"
    assert by_key["brady"]["source_method"] == "manual"


def test_bulk_link_survives_regeneration():
    from steps.normalize_person_names.generate_persons import (
        build_entries,
        merge_with_existing,
    )

    records = [occ("Clifford Kelly"), occ("C. Kelly")]
    registry = build_entries(records)
    doc = build_suggestions([roster_rec("Clifford", "Kelly")], records,
                            registry, review())
    doc["approve_links"] = True
    applied_registry, applied, skipped = apply_suggestions(
        registry, doc, roster=[roster_rec("Clifford", "Kelly")])
    link_ids = [sid for sid in applied if sid == "x/clifford kelly"]
    assert link_ids and skipped == []
    target = [e for e in applied_registry if e["key"] == "clifford kelly"][0]
    assert target["councillor_id"] == "x/clifford-kelly"
    regenerated, _removed = merge_with_existing(
        build_entries(records), applied_registry)
    by_key = {e["key"]: e for e in regenerated}
    assert by_key["clifford kelly"]["councillor_id"] == "x/clifford-kelly"


def test_caveat_and_council_last_update_from_roster():
    doc = build_suggestions([roster_rec("Philip", "Brady")], [], [], review())
    assert doc["caveat"] == CAVEAT
    assert doc["council_last_update"] == {"x": "2026-09-03"}
    assert doc["term_start"] == "2024-06-07"


def test_exact_match_yields_link_suggestion():
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")],
        [occ("Clifford Kelly")],
        [entry("clifford kelly", "Clifford Kelly")],
        review())
    link = doc["suggestions"][0]
    assert link["kind"] == "link" and link["case"] == "exact"
    assert link["roster"]["councillor_id"] == "x/clifford-kelly"
    assert doc["approve_links"] is False


def test_exact_match_duplicate_roster_names_never_links():
    a = roster_rec("John", "Kelly", lea="Area A")
    b = roster_rec("John", "Kelly", lea="Area B")
    doc = build_suggestions([a, b], [occ("John Kelly")],
                             [entry("john kelly", "John Kelly")], review())
    assert doc["suggestions"] == []
    assert doc["unsettled"][0]["reason"] == "multiple_roster_matches"


def test_exact_match_spanning_earlier_term_is_link_suggestion():
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")],
        [occ("Clifford Kelly", date="2019-05-01"), occ("Clifford Kelly")],
        [entry("clifford kelly", "Clifford Kelly")], review())
    link = doc["suggestions"][0]
    assert link["kind"] == "link" and link["case"] == "exact"
    assert link["source_count"] == 2
    assert link["source_current_term_count"] == 1
    assert link["source_earlier_term_count"] == 1
    assert doc["unsettled"] == []


def test_exact_match_with_only_pre_term_occurrences_not_suggested():
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")],
        [occ("Clifford Kelly", date="2019-05-01")],
        [entry("clifford kelly", "Clifford Kelly")], review())
    assert doc["suggestions"] == []


def test_exact_match_with_undated_and_current_occurrence_still_links():
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")],
        [occ("Clifford Kelly", date=None), occ("Clifford Kelly")],
        [entry("clifford kelly", "Clifford Kelly")], review())
    link = doc["suggestions"][0]
    assert link["kind"] == "link"
    assert link["source_current_term_count"] == 1
    assert link["source_earlier_term_count"] == 1


def test_exact_match_uses_current_occurrences_under_merged_aliases():
    records = [occ("A. Feeney", date="2025-03-01"),
               occ("Angela Feeney", date="2019-05-01")]
    registry = [entry("angela feeney", "Angela Feeney",
                      merged_from=["a feeney"])]
    doc = build_suggestions(
        [roster_rec("Angela", "Feeney")], records, registry, review())
    link = doc["suggestions"][0]
    assert link["kind"] == "link"
    assert link["source_key"] == "angela feeney"
    assert link["source_count"] == 2
    assert link["source_current_term_count"] == 1
    assert link["source_earlier_term_count"] == 1


def test_linked_entry_is_not_resuggested_by_review_cases():
    records = [occ("Horgan")]
    e = entry("horgan", "Horgan")
    e["councillor_id"] = "x/peter-horgan"
    registry = [e]
    doc = build_suggestions(
        [roster_rec("Peter", "Horgan")], records, registry,
        review(surname=[{"public_body_slug": "x", "surname_key": "horgan"}]))
    assert doc["suggestions"] == []
    assert doc["unsettled"] == []
    assert doc["not_on_roster"] == []


def test_pack_accounts_for_merged_alias_current_occurrences():
    records = [occ("A. Feeney", date="2025-03-01")]
    registry = [entry("angela feeney", "Angela Feeney",
                      merged_from=["a feeney"])]
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")], records, registry, review())
    assert [r["key"] for r in doc["not_on_roster"]] == ["angela feeney"]
    assert doc["not_on_roster"][0]["count"] == 1


def test_exact_match_with_malformed_date_not_treated_as_current_term():
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")],
        [occ("Clifford Kelly", date="2025-99-99")],
        [entry("clifford kelly", "Clifford Kelly")], review())
    assert doc["suggestions"] == []


def test_pack_accounts_for_spanning_earlier_unmatched_keys():
    records = [occ("Old Person", date="2019-05-01"), occ("Old Person")]
    registry = [entry("old person", "Old Person")]
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")], records, registry, review())
    assert doc["suggestions"] == []
    reasons = {(u["source_key"], u["reason"]) for u in doc["unsettled"]}
    assert ("old person", "spans_earlier_term") in reasons
    assert "old person" not in {r["key"] for r in doc["not_on_roster"]}


def test_pack_places_current_term_key_in_exactly_one_section():
    records = [occ("Clifford Kelly"), occ("C. Kelly"), occ("Gone Person")]
    registry = [entry("clifford kelly", "Clifford Kelly"),
                entry("c kelly", "C. Kelly"),
                entry("gone person", "Gone Person")]
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")], records, registry, review())
    sugg = {s["source_key"] for s in doc["suggestions"]}
    uns = {u["source_key"] for u in doc["unsettled"]}
    nor = {r["key"] for r in doc["not_on_roster"]}
    assert sugg == {"c kelly", "clifford kelly"}
    assert nor == {"gone person"}
    assert not (sugg & uns) and not (sugg & nor) and not (uns & nor)


def test_roster_driven_initial_key_merges_to_full_registry_target():
    records = [occ("P. Horgan")]
    registry = [entry("p horgan", "P. Horgan"),
                entry("peter horgan", "Peter Horgan")]
    doc = build_suggestions(
        [roster_rec("Peter", "Horgan")], records, registry, review())
    s = by_source(doc)["p horgan"]
    assert s["kind"] == "merge" and s["target_key"] == "peter horgan"
    assert s["case"] == "initial"
    assert doc["not_on_roster"] == []


def test_roster_driven_initial_key_without_target_is_display_change():
    records = [occ("P. Horgan")]
    registry = [entry("p horgan", "P. Horgan")]
    doc = build_suggestions(
        [roster_rec("Peter", "Horgan")], records, registry, review())
    s = by_source(doc)["p horgan"]
    assert s["kind"] == "display_change" and s["display"] == "Peter Horgan"
    assert s["case"] == "initial"
    assert doc["not_on_roster"] == []


def test_merge_blocked_by_competing_same_surname_registry_entry():
    records = [occ("McDermott"), occ("Martin McDermott"),
               occ("Michael McDermott")]
    registry = [entry("mcdermott", "McDermott"),
                entry("martin mcdermott", "Martin McDermott"),
                entry("michael mcdermott", "Michael McDermott")]
    doc = build_suggestions(
        [roster_rec("Martin", "McDermott")], records, registry, review())
    assert "mcdermott" not in by_source(doc)
    u = [u for u in doc["unsettled"] if u["source_key"] == "mcdermott"]
    assert [x["reason"] for x in u] == ["registry_name_differs"]
    assert "michael mcdermott" in u[0]["detail"]


def test_exact_link_skipped_when_slot_already_unsettled():
    records = [occ("S. McGuiness"), occ("Sean McGuinness")]
    registry = [entry("s mcguiness", "S. McGuiness"),
                entry("sean mcguinness", "Sean McGuinness")]
    spelling = [{"public_body_slug": "x", "surname_a": "mcguiness",
                 "surname_b": "mcguinness", "keys_a": ["s mcguiness"],
                 "keys_b": ["sean mcguinness"]}]
    doc = build_suggestions(
        [roster_rec("Sean", "McGuinness"), roster_rec("Shane", "McGuiness")],
        records, registry, review(spelling=spelling))
    assert [s for s in doc["suggestions"] if s["source_key"] == "sean mcguinness"] == []
    assert any(u["source_key"] == "sean mcguinness"
               and u["reason"] == "confirmed_distinct" for u in doc["unsettled"])


def test_roster_driven_surname_only_key_resolves_to_roster_councillor():
    records = [occ("Horgan")]
    registry = [entry("horgan", "Horgan")]
    doc = build_suggestions(
        [roster_rec("Peter", "Horgan")], records, registry, review())
    s = by_source(doc)["horgan"]
    assert s["kind"] == "display_change" and s["display"] == "Peter Horgan"
    assert s["case"] == "surname_only"


def test_roster_driven_initial_ambiguous_is_unsettled():
    records = [occ("P. Horgan")]
    registry = [entry("p horgan", "P. Horgan")]
    doc = build_suggestions(
        [roster_rec("Peter", "Horgan"), roster_rec("Patrick", "Horgan")],
        records, registry, review())
    assert doc["suggestions"] == []
    assert [u["reason"] for u in doc["unsettled"]] == [
        "multiple_roster_matches"]


def test_roster_driven_initial_no_match_stays_not_on_roster():
    records = [occ("P. Horgan")]
    registry = [entry("p horgan", "P. Horgan")]
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")], records, registry, review())
    assert doc["suggestions"] == []
    assert doc["unsettled"] == []
    assert [r["key"] for r in doc["not_on_roster"]] == ["p horgan"]


def test_roster_driven_initial_spanning_earlier_term_stays_unsettled():
    records = [occ("P. Horgan", date="2023-05-01"), occ("P. Horgan")]
    registry = [entry("p horgan", "P. Horgan")]
    doc = build_suggestions(
        [roster_rec("Peter", "Horgan")], records, registry, review())
    assert doc["suggestions"] == []
    assert any(u["source_key"] == "p horgan"
               and u["reason"] == "spans_earlier_term"
               for u in doc["unsettled"])


def test_entry_with_stored_id_absent_from_roster_is_stale_link():
    e = entry("clifford kelly", "Clifford Kelly")
    e["councillor_id"] = "x/clifford-kelley"
    doc = build_suggestions([roster_rec("Clifford", "Kelly")],
                             [occ("Clifford Kelly")], [e], review())
    assert doc["stale_links"] == [{
        "public_body_slug": "x", "key": "clifford kelly",
        "councillor_id": "x/clifford-kelley"}]
    assert doc["suggestions"] == []  # stored different ID: never overwritten


def test_stored_id_conflict_with_roster_match_is_reported_not_overwritten():
    e = entry("john kelly", "John Kelly")
    e["councillor_id"] = "x/jon-kelly"
    doc = build_suggestions(
        [roster_rec("John", "Kelly"), roster_rec("Jon", "Kelly")],
        [occ("John Kelly")], [e], review())
    assert doc["suggestions"] == []
    assert doc["stale_links"] == []
    assert [u["reason"] for u in doc["unsettled"]] == ["stored_id_conflict"]


def test_apply_merge_and_display_write_councillor_id():
    registry = [entry("c kelly", "C. Kelly"), entry("clifford kelly", "Clifford Kelly")]
    doc = build_suggestions([roster_rec("Clifford", "Kelly")],
                            [occ("C. Kelly"), occ("Clifford Kelly")],
                            registry, review(initial=[{"public_body_slug": "x", "initial_key": "c kelly"}]))
    doc["suggestions"][0]["approved"] = True
    new, applied, skipped = apply_suggestions(registry, doc)
    assert skipped == [] and len(applied) == 1
    tgt = [e for e in new if e["key"] == "clifford kelly"][0]
    assert tgt["councillor_id"] == "x/clifford-kelly"


def test_apply_display_change_writes_councillor_id():
    registry = [entry("clifford kelly", "C. Kelly")]
    doc = build_suggestions([roster_rec("Clifford", "Kelly")],
                            [occ("Clifford Kelly")],
                            [entry("clifford kelly", "C. Kelly")], review())
    disp = _suggestion(kind="display_change", display="Clifford Kelly",
                       source_key="clifford kelly")
    disp.pop("target_key"); disp.pop("target_count"); disp.pop("target_range")
    new, applied, skipped = apply_suggestions(registry, _doc([disp]))
    assert skipped == [] and applied == ["x/c kelly"]
    assert new[0]["display"] == "Clifford Kelly"
    assert new[0]["councillor_id"] == "x/clifford-kelly"
    assert "unofficial" in new[0]["reason"]
    # And the generated exact-match suggestion would be a link, not a display change.
    assert all(s["kind"] == "link" for s in doc["suggestions"])


def test_apply_merge_skips_prefix_mismatch():
    registry = [entry("c kelly", "C. Kelly"), entry("clifford kelly", "Clifford Kelly")]
    sug = _suggestion(roster={"councillor_id": "other/clifford-kelly",
                              "name": "Clifford Kelly"})
    new, applied, skipped = apply_suggestions(registry, _doc([sug]))
    assert new == registry and applied == []
    assert skipped and "other/clifford-kelly" in skipped[0]


def test_approved_link_skipped_with_message_when_class_flag_is_off():
    doc = build_suggestions([roster_rec("Clifford", "Kelly")],
                            [occ("Clifford Kelly")],
                            [entry("clifford kelly", "Clifford Kelly")], review())
    doc["suggestions"][0]["approved"] = True
    registry = [entry("clifford kelly", "Clifford Kelly")]
    new, applied, skipped = apply_suggestions(
        registry, doc, roster=[roster_rec("Clifford", "Kelly")])
    assert "councillor_id" not in new[0]
    assert applied == [] and skipped
    assert "approve_links" in skipped[0]


def test_load_roster_rejects_dict_without_results(tmp_path):
    from steps.normalize_person_names.apply_roster_suggestions import _load_roster

    path = tmp_path / "roster.json"
    path.write_text(json.dumps({"unexpected": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="results"):
        _load_roster(str(path))


def test_bulk_links_require_flag_and_roster():
    doc = build_suggestions([roster_rec("Clifford", "Kelly")],
                            [occ("Clifford Kelly")],
                            [entry("clifford kelly", "Clifford Kelly")], review())
    registry = [entry("clifford kelly", "Clifford Kelly")]
    # flag off: nothing applied
    new, applied, _ = apply_suggestions(registry, doc, roster=[roster_rec("Clifford", "Kelly")])
    assert "councillor_id" not in new[0]
    # flag on, no roster: skipped with a summary message, registry unchanged
    doc["approve_links"] = True
    new, applied, skipped = apply_suggestions(registry, doc)
    assert "councillor_id" not in new[0] and any("roster" in s for s in skipped)
    # flag on + roster: applied and validated
    new, applied, skipped = apply_suggestions(registry, doc, roster=[roster_rec("Clifford", "Kelly")])
    assert new[0]["councillor_id"] == "x/clifford-kelly" and applied


def test_bulk_link_skipped_when_roster_no_longer_has_id():
    doc = build_suggestions([roster_rec("Clifford", "Kelly")],
                            [occ("Clifford Kelly")],
                            [entry("clifford kelly", "Clifford Kelly")], review())
    doc["approve_links"] = True
    registry = [entry("clifford kelly", "Clifford Kelly")]
    new, applied, skipped = apply_suggestions(registry, doc, roster=[])
    assert "councillor_id" not in new[0] and skipped


def test_bulk_link_validation_rejects_wrong_authority_and_name_drift():
    doc = build_suggestions([roster_rec("Clifford", "Kelly")],
                            [occ("Clifford Kelly")],
                            [entry("clifford kelly", "Clifford Kelly")], review())
    doc["approve_links"] = True
    registry = [entry("clifford kelly", "Clifford Kelly")]
    wrong_authority = [{**roster_rec("Clifford", "Kelly"), "authority_slug": "y"}]
    new, applied, skipped = apply_suggestions(registry, doc, roster=wrong_authority)
    assert "councillor_id" not in new[0] and skipped
    drifted = [roster_rec("Cliffy", "Kelly")]
    new, applied, skipped = apply_suggestions(registry, doc, roster=drifted)
    assert "councillor_id" not in new[0] and skipped


def test_bulk_link_never_overwrites_existing_councillor_id():
    doc = build_suggestions([roster_rec("Clifford", "Kelly")],
                            [occ("Clifford Kelly")],
                            [entry("clifford kelly", "Clifford Kelly")], review())
    doc["approve_links"] = True
    existing = entry("clifford kelly", "Clifford Kelly")
    existing["councillor_id"] = "x/clifford-kelley"
    new, applied, skipped = apply_suggestions(
        [existing], doc, roster=[roster_rec("Clifford", "Kelly")])
    assert new[0]["councillor_id"] == "x/clifford-kelley"
    assert not applied and skipped


def test_bulk_link_skipped_when_roster_now_has_duplicate_names():
    doc = build_suggestions([roster_rec("John", "Kelly")],
                            [occ("John Kelly")],
                            [entry("john kelly", "John Kelly")], review())
    doc["approve_links"] = True
    registry = [entry("john kelly", "John Kelly")]
    a = roster_rec("John", "Kelly", lea="Area A")
    b = roster_rec("John", "Kelly", lea="Area B")
    b["councillor_id"] = "x/john-kelly-b"
    new, applied, skipped = apply_suggestions(registry, doc, roster=[a, b])
    assert "councillor_id" not in new[0]
    assert not applied and skipped


def test_render_digest_shows_current_and_earlier_counts():
    from steps.normalize_person_names.suggest_from_roster import render_digest

    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")],
        [occ("Clifford Kelly", date="2019-05-01"), occ("Clifford Kelly")],
        [entry("clifford kelly", "Clifford Kelly")], review())
    md = render_digest(doc)
    assert "1 current term" in md
    assert "1 earlier" in md


def test_render_digest_handles_link_and_stale_links():
    from steps.normalize_person_names.suggest_from_roster import render_digest

    stale = entry("old kelly", "Old Kelly")
    stale["councillor_id"] = "x/old-kelley"
    doc = build_suggestions(
        [roster_rec("Clifford", "Kelly")],
        [occ("Clifford Kelly")],
        [entry("clifford kelly", "Clifford Kelly"), stale], review())
    assert doc["suggestions"][0]["kind"] == "link"
    assert doc["stale_links"]
    md = render_digest(doc)
    assert "x/clifford-kelly" in md
    assert "old kelly" in md and "x/old-kelley" in md
    assert "## Stale links" in md
    assert "link(s)" in md or "links" in md
