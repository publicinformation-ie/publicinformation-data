import pytest

from text_reviews import (
    InvalidTextReviewFile,
    filter_text_mismatches,
    load_text_reviews,
    mismatch_key,
)

KNOWN = {"plan-a#1", "plan-b#7"}


def write(tmp_path, body):
    path = tmp_path / "action_text_reviews.yml"
    path.write_text(body, encoding="utf-8")
    return path


def entry(**overrides):
    base = {
        "error_type": "JoinedRowTextMismatch",
        "action_id": "plan-a#1",
        "source_slug": "plan-a",
        "source_text": "Support farmers",
        "plan_text": "Support all farmers",
        "disposition": "wording_change",
        "reason": "Same commitment, reworded.",
        "reviewed_on": "2026-12-19",
    }
    base.update(overrides)
    return base


def body(*entries):
    import yaml
    return yaml.safe_dump({"text_reviews": list(entries)}, sort_keys=False)


def joined_error(source_text="Support farmers", plan_text="Support all farmers",
                 action_id="plan-a#1", source_slug="plan-a"):
    return {
        "error_type": "JoinedRowTextMismatch",
        "context": {
            "action_id": action_id,
            "source_slug": source_slug,
            "anchor_slug": "plan-b",
            "action_number": action_id.partition("#")[2],
            "joined_text": source_text,
            "anchor_text": plan_text,
        },
    }


def annex_error(annex_text="Annex words", plan_text="Plan words",
                action_id="plan-a#1", report_slug="report-a"):
    return {
        "error_type": "ActionTextMismatch",
        "context": {
            "report_slug": report_slug,
            "action_id": action_id,
            "action_number": action_id.partition("#")[2],
            "source_ref": "Q1!r2",
            "annex_text": annex_text,
            "plan_text": plan_text,
        },
    }


def test_a_valid_review_file_loads(tmp_path):
    loaded = load_text_reviews(
        write(tmp_path, body(entry())), KNOWN,
        current_identities={("JoinedRowTextMismatch", "plan-a#1", "plan-a")})
    assert loaded == [entry()]


def test_a_missing_file_is_valid(tmp_path):
    assert load_text_reviews(tmp_path / "missing.yml", KNOWN) == []


def test_malformed_yaml_is_fatal(tmp_path):
    with pytest.raises(InvalidTextReviewFile):
        load_text_reviews(write(tmp_path, "text_reviews: [oops\n"), KNOWN)


def test_unknown_top_level_key_is_fatal(tmp_path):
    with pytest.raises(InvalidTextReviewFile, match="unknown top-level"):
        load_text_reviews(write(tmp_path, "other: []\n"), KNOWN)


def test_malformed_entry_is_fatal(tmp_path):
    with pytest.raises(InvalidTextReviewFile):
        load_text_reviews(write(tmp_path, body("not a mapping")), KNOWN)


@pytest.mark.parametrize("missing", [
    "error_type", "action_id", "source_slug", "source_text",
    "plan_text", "disposition", "reason", "reviewed_on",
])
def test_every_field_is_required(tmp_path, missing):
    bad = entry()
    bad.pop(missing)
    with pytest.raises(InvalidTextReviewFile, match=missing):
        load_text_reviews(write(tmp_path, body(bad)), KNOWN)


def test_unknown_key_is_fatal(tmp_path):
    bad = entry(extra="not allowed")
    with pytest.raises(InvalidTextReviewFile, match="unknown key"):
        load_text_reviews(write(tmp_path, body(bad)), KNOWN)


@pytest.mark.parametrize("field", [
    "error_type", "action_id", "source_slug", "source_text",
    "plan_text", "disposition", "reason",
])
def test_string_fields_must_be_non_empty(tmp_path, field):
    bad = entry(**{field: "   "})
    with pytest.raises(InvalidTextReviewFile, match=field):
        load_text_reviews(write(tmp_path, body(bad)), KNOWN)


def test_unknown_error_type_is_fatal(tmp_path):
    bad = entry(error_type="DateParseError")
    with pytest.raises(InvalidTextReviewFile, match="error_type"):
        load_text_reviews(write(tmp_path, body(bad)), KNOWN)


@pytest.mark.parametrize("disposition", [
    "source_error", "wording_change", "wrong_pairing", "unsure",
])
def test_known_dispositions_load(tmp_path, disposition):
    loaded = load_text_reviews(write(tmp_path, body(entry(disposition=disposition))), KNOWN)
    assert loaded[0]["disposition"] == disposition


def test_unknown_disposition_is_fatal(tmp_path):
    bad = entry(disposition="probably_fine")
    with pytest.raises(InvalidTextReviewFile, match="disposition"):
        load_text_reviews(write(tmp_path, body(bad)), KNOWN)


@pytest.mark.parametrize("reviewed_on", [
    "19/12/2026", "2026-13-01", "2026-12-19T00:00:00", "",
])
def test_reviewed_on_must_be_an_iso_date(tmp_path, reviewed_on):
    bad = entry(reviewed_on=reviewed_on)
    with pytest.raises(InvalidTextReviewFile, match="reviewed_on"):
        load_text_reviews(write(tmp_path, body(bad)), KNOWN)


def test_unknown_action_is_fatal(tmp_path):
    bad = entry(action_id="plan-z#99")
    with pytest.raises(InvalidTextReviewFile, match="plan-z#99"):
        load_text_reviews(write(tmp_path, body(bad)), KNOWN)


def test_duplicate_entries_are_fatal(tmp_path):
    with pytest.raises(InvalidTextReviewFile, match="repeats|duplicate"):
        load_text_reviews(write(tmp_path, body(entry(), entry())), KNOWN)


def test_duplicate_identity_with_a_different_text_is_fatal(tmp_path):
    other = entry(source_text="Different source text")
    with pytest.raises(InvalidTextReviewFile, match="repeats|duplicate"):
        load_text_reviews(write(tmp_path, body(entry(), other)), KNOWN)


def test_a_stale_entry_is_fatal(tmp_path):
    with pytest.raises(InvalidTextReviewFile, match="stale|matches no"):
        load_text_reviews(
            write(tmp_path, body(entry())), KNOWN,
            current_identities={("JoinedRowTextMismatch", "plan-b#7", "plan-a")})


def test_staleness_is_not_checked_without_a_whole_corpus_identity_set(tmp_path):
    loaded = load_text_reviews(write(tmp_path, body(entry())), KNOWN)
    assert len(loaded) == 1


def test_a_review_stops_logging_a_matching_mismatch():
    reviews = load_text_reviews_from_entries([entry()])
    errors = [joined_error(), annex_error(), {"error_type": "DateParseError", "context": {}}]
    kept = filter_text_mismatches(errors, reviews)
    assert [e["error_type"] for e in kept] == ["ActionTextMismatch", "DateParseError"]


def load_text_reviews_from_entries(entries):
    return [{"error_type": e["error_type"], "action_id": e["action_id"],
             "source_slug": e["source_slug"], "source_text": e["source_text"],
             "plan_text": e["plan_text"], "disposition": e["disposition"],
             "reason": e["reason"], "reviewed_on": e["reviewed_on"]}
            for e in entries]


def test_changed_source_text_is_logged_again():
    reviews = load_text_reviews_from_entries([entry()])
    kept = filter_text_mismatches([joined_error(source_text="Support the farmers")], reviews)
    assert len(kept) == 1


def test_changed_plan_text_is_logged_again():
    reviews = load_text_reviews_from_entries([entry()])
    kept = filter_text_mismatches([joined_error(plan_text="Support every farmer")], reviews)
    assert len(kept) == 1


def test_a_new_report_raises_the_mismatch_again(tmp_path):
    reviews = load_text_reviews_from_entries([entry(
        error_type="ActionTextMismatch", source_slug="report-a",
        source_text="Annex words", plan_text="Plan words")])
    kept = filter_text_mismatches(
        [annex_error(report_slug="report-b")], reviews)
    assert len(kept) == 1


def test_mismatch_key_includes_type_action_source_and_both_texts():
    assert mismatch_key(joined_error()) == (
        "JoinedRowTextMismatch", "plan-a#1", "plan-a",
        "Support farmers", "Support all farmers")
    assert mismatch_key(annex_error()) == (
        "ActionTextMismatch", "plan-a#1", "report-a", "Annex words", "Plan words")
    assert mismatch_key({"error_type": "DateParseError", "context": {}}) is None


def test_the_shipped_text_review_file_has_all_53_accepted_dispositions():
    from text_reviews import TEXT_REVIEWS_PATH, entry_key, entry_identity
    entries = load_text_reviews(TEXT_REVIEWS_PATH, None)
    assert len(entries) == 53
    by_type = {}
    for item in entries:
        by_type.setdefault(item["error_type"], []).append(item)
    assert len(by_type["JoinedRowTextMismatch"]) == 28
    assert len(by_type["ActionTextMismatch"]) == 25
    dispositions = {}
    for item in entries:
        dispositions[item["disposition"]] = dispositions.get(item["disposition"], 0) + 1
    assert dispositions == {
        "source_error": 9, "wording_change": 42, "unsure": 2,
    }
    assert "wrong_pairing" not in dispositions
    assert all(item["reviewed_on"] == "2026-12-19" for item in entries)
    assert all(item["reason"] for item in entries)
    unsure = {(item["action_id"], item["source_slug"]) for item in entries
              if item["disposition"] == "unsure"}
    assert unsure == {
        ("climate-action-plan-2024-annex-of-actions#AG/24/10", "climate-action-plan-2024"),
        ("climate-action-plan-2024-annex-of-actions#LU/24/4", "climate-action-plan-2024"),
    }
    assert len({entry_key(item) for item in entries}) == 53
    assert len({entry_identity(item) for item in entries}) == 53
