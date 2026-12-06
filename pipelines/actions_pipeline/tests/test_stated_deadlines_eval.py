import json
from collections import Counter
from pathlib import Path

import stated_deadlines

FIXTURE = Path(__file__).parent.parent / "eval" / "stated_deadlines_labelled.json"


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
