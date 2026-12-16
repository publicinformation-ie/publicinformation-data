from steps.normalize_person_names.name_merge_candidates import (
    build_review_candidates,
    build_review_document,
    names_likely_same,
    propose_merges,
    published_stats,
)


def entry(key, display=None, count=1, cid=None, merged_from=None, slug="meath"):
    e = {"public_body_slug": slug, "key": key,
         "display": display or key.title(), "count": count, "merged_from": merged_from or []}
    if cid:
        e["councillor_id"] = cid
    return e


def pairs(entries, slug="meath"):
    return {(c["source_key"], c["target_key"]) for c in propose_merges(entries, slug)}


def test_gallagher_variants_merge_to_linked_target():
    entries = [
        entry("michael gallagher", "Michael Gallagher", 243, "meath/michael-gallagher"),
        entry("michaeal gallagher", "Michaeal Gallagher", 2),
        entry("michael gallager", "Michael Gallager", 1),
        entry("michael gallgher", "Michael Gallgher", 1),
        entry("m gallagher", "M. Gallagher", 1),
    ]
    assert pairs(entries) == {
        ("michaeal gallagher", "michael gallagher"),
        ("michael gallager", "michael gallagher"),
        ("michael gallgher", "michael gallagher"),
        ("m gallagher", "michael gallagher"),
    }


def test_dillon_gallagher_cluster_is_separate_from_michael():
    entries = [
        entry("michael gallagher", "Michael Gallagher", 243, "meath/michael-gallagher"),
        entry("ann dillon gallagher", "Ann Dillon-Gallagher", 50),
        entry("anne dillon gallagher", "Anne Dillon-Gallagher", 21),
        entry("annedillon gallagher", "AnneDillon-Gallagher", 1),
        entry("dillon gallagher", "Dillon Gallagher", 2),
    ]
    assert pairs(entries) == {
        ("anne dillon gallagher", "ann dillon gallagher"),
        ("annedillon gallagher", "ann dillon gallagher"),
        ("dillon gallagher", "ann dillon gallagher"),
    }


def test_nickname_middle_initial_and_similar_first_rules():
    entries = [
        entry("edward fennessy", "Edward Fennessy", 217),
        entry("eddie fennessy", "Eddie Fennessy", 120),
        entry("john v farrelly", "John V. Farrelly", 205),
        entry("john farrelly", "John Farrelly", 3),
        entry("ashling dempsey", "Ashling Dempsey", 1),
        entry("aisling dempsey", "Aisling Dempsey", 51),
        entry("damian oreilly", "Damian O'Reilly", 1),
        entry("damien oreilly", "Damien O'Reilly", 202),
    ]
    assert pairs(entries) == {
        ("eddie fennessy", "edward fennessy"),
        ("john farrelly", "john v farrelly"),
        ("ashling dempsey", "aisling dempsey"),
        ("damian oreilly", "damien oreilly"),
    }


def test_surname_spelling_and_unrelated_same_surname_not_merged():
    entries = [
        entry("edward fennessy", "Edward Fennessy", 217),
        entry("edward fennesy", "Edward Fennesy", 1),
        entry("seamus oneill", "Seamus O'Neill", 15),
        entry("aisling oneill", "Aisling O'Neill", 42),
        entry("francis deane", "Francis Deane", 524),
        entry("francis shane", "Francis Shane", 1),
    ]
    assert pairs(entries) == {("edward fennesy", "edward fennessy")}


def test_surname_only_targets_canonical_and_omits_unmatched():
    entries = [
        entry("farrelly", "Farrelly", 36),
        entry("john v farrelly", "John V. Farrelly", 205),
        entry("john farrelly", "John Farrelly", 3),
        entry("carey", "Carey", 1),
        entry("willie carey", "Willie Carey", 42),
        entry("william carey", "William Carey", 15),
        entry("xx", "xx", 3),
        entry("seamus", "Seamus", 1),
    ]
    assert pairs(entries) == {
        ("john farrelly", "john v farrelly"),
        ("farrelly", "john v farrelly"),
        ("william carey", "willie carey"),
        ("carey", "willie carey"),
    }


def test_surname_only_follows_component_canonical_target():
    entries = [
        entry("edward fennessy", "Edward Fennessy", 217),
        entry("edward fennesy", "Edward Fennesy", 1),
        entry("fennesy", "Fennesy", 1),
    ]
    assert pairs(entries) == {
        ("edward fennesy", "edward fennessy"),
        ("fennesy", "edward fennessy"),
    }


def test_conflicting_councillor_ids_component_is_skipped():
    entries = [
        entry("brian reilly", "Brian Reilly", 6, "meath/brian-reilly"),
        entry("bryan reilly", "Bryan Reilly", 100, "meath/bryan-reilly"),
        entry("b reilly", "B. Reilly", 7),
    ]
    assert propose_merges(entries, "meath") == []
    assert not names_likely_same("reilly", "b reilly")


def test_published_stats_counts_both_fields_and_range():
    entries = [
        entry("michael gallagher", "Michael Gallagher", 2),
        entry("m gallagher", "M. Gallagher", 1),
    ]
    rows = [
        {"proposer": "M. Gallagher", "seconder": "Michael Gallagher", "meeting_date": "2017-05-29"},
        {"proposer": "Michael Gallagher", "seconder": None, "meeting_date": "2024-09-09"},
    ]
    stats = published_stats(rows, entries, "meath")
    assert stats["m gallagher"] == {"count": 1, "range": ["2017-05-29", "2017-05-29"]}
    assert stats["michael gallagher"] == {
        "count": 2, "range": ["2017-05-29", "2024-09-09"]}


def test_build_review_candidates_fields_and_id():
    entries = [
        entry("michael gallagher", "Michael Gallagher", 2, "meath/michael-gallagher"),
        entry("m gallagher", "M. Gallagher", 1),
    ]
    rows = [
        {"proposer": "M. Gallagher", "seconder": "Michael Gallagher", "meeting_date": "2017-05-29"},
        {"proposer": "Michael Gallagher", "seconder": "", "meeting_date": "2024-09-09"},
    ]
    doc = build_review_document(entries, "meath", rows)
    assert doc["council"] == "meath"
    cand = doc["candidates"][0]
    assert cand["id"] == "meath:m gallagher->michael gallagher"
    assert cand["source_display"] == "M. Gallagher" and cand["source_count"] == 1
    assert cand["source_range"] == ["2017-05-29", "2017-05-29"]
    assert cand["target_display"] == "Michael Gallagher" and cand["target_count"] == 2
    assert cand["target_range"] == ["2017-05-29", "2024-09-09"]


def test_duplicate_display_raises():
    import pytest
    entries = [entry("a one", "Same Name"), entry("b one", "Same Name")]
    with pytest.raises(ValueError, match="duplicate display"):
        build_review_candidates(entries, "meath", [])
