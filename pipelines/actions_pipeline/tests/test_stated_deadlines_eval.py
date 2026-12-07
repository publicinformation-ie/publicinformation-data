import json
from collections import Counter
from pathlib import Path

import stated_deadlines

FIXTURE = Path(__file__).parent.parent / "eval" / "stated_deadlines_labelled.json"
CACHE = Path(__file__).parent.parent / "steps" / "extract_stated_deadlines" / "cache.json"


def test_eval_fixture_is_well_formed():
    fixture = json.loads(FIXTURE.read_text())
    assert fixture["model"]
    assert len(fixture["rows"]) == 30
    slugs = Counter(row["report_slug"] for row in fixture["rows"])
    assert slugs["climate-action-plan-2025-q4-progress-report"] == 15
    assert slugs["climate-action-plan-2026-q1-q2-legacy-progress-report"] == 15
    assert sum(row["expected"] is None for row in fixture["rows"]) >= 8
    for row in fixture["rows"]:
        assert row["status"] != "Complete"
        assert row["progress_text_clean"].strip()
        if row["expected"] is not None:
            assert row["expected"]["precision"] in stated_deadlines.TARGET_PRECISIONS
            assert row["expected"]["start"] <= row["expected"]["end"]


def test_labelled_set_has_no_false_positives_and_reports_recall():
    fixture = json.loads(FIXTURE.read_text())
    cache = stated_deadlines.load_cache(CACHE)
    false_positives, true_positives, false_negatives = [], 0, 0
    for row in fixture["rows"]:
        key = stated_deadlines.cache_key(row["progress_text_clean"], fixture["model"])
        assert key in cache, f"no cached response for {row['action_id']}; prime it (Task 4 Step 4)"
        response = cache[key]["response"]
        record, error = stated_deadlines.extract_target(response, row)
        if row["expected"] is None:
            if record is not None:
                false_positives.append((row["action_id"], record))
            continue
        expected = (row["expected"]["start"], row["expected"]["end"],
                    row["expected"]["precision"])
        actual = (record["stated_deadline_start"], record["stated_deadline_end"],
                  record["stated_deadline_precision"]) if record else None
        if actual == expected:
            true_positives += 1
        elif actual is None:
            false_negatives += 1
        else:
            false_positives.append((row["action_id"], actual, expected))
    recall = true_positives / max(1, true_positives + false_negatives)
    print(f"recall {recall:.0%} ({true_positives} of "
          f"{true_positives + false_negatives} labelled positives)")
    assert false_positives == []
    assert recall >= 0.8
