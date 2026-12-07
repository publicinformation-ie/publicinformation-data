import stated_deadlines


def observation(**overrides):
    record = {
        "action_id": "cap-2025-annex-of-actions#AG/25/5",
        "report_slug": "climate-action-plan-2025-q4-progress-report",
        "report_title": "Climate Action Plan 2025 Q4 Progress Report",
        "as_of": "2026-04-16",
        "status": "Delayed",
        "action_text": "Tackle the challenge",
        "progress_text_clean": "The framework is expected to be finalised by Q2 2026.",
    }
    record.update(overrides)
    return record


def test_a_delivery_target_becomes_a_record():
    response = {"target": "Q2 2026", "quote": "finalised by Q2 2026", "reason": "delivery_target"}
    record, error = stated_deadlines.extract_target(response, observation())
    assert error is None
    assert record["stated_deadline_start"] == "2026-04-01"
    assert record["stated_deadline_end"] == "2026-06-30"
    assert record["stated_deadline_precision"] == "quarter"
    assert record["stated_deadline_quote"] == "finalised by Q2 2026"


def test_a_past_event_yields_no_record():
    response = {"target": "May 2026", "quote": "published in May 2026",
                "reason": "past_event"}
    assert stated_deadlines.extract_target(response, observation()) == (None, None)


def test_a_programme_name_yields_no_record():
    response = {"target": "2023-2030", "quote": "Forestry Programme 2023-2030",
                "reason": "programme_name"}
    assert stated_deadlines.extract_target(response, observation()) == (None, None)


def test_no_date_yields_no_record():
    response = {"target": None, "quote": "", "reason": "no_date"}
    assert stated_deadlines.extract_target(response, observation()) == (None, None)


def test_an_overdue_delivery_target_is_accepted():
    response = {"target": "Q4 2025", "quote": "delivery slipped to Q4 2025",
                "reason": "delivery_target"}
    record, error = stated_deadlines.extract_target(
        response, observation(progress_text_clean="Note: delivery slipped to Q4 2025."))
    assert error is None and record["stated_deadline_end"] == "2025-12-31"


def test_a_past_target_on_a_non_delayed_action_is_rejected():
    response = {"target": "Q4 2025", "quote": "delivery slipped to Q4 2025",
                "reason": "delivery_target"}
    record, error = stated_deadlines.extract_target(
        response, observation(status="OnSchedule",
                              progress_text_clean="Note: delivery slipped to Q4 2025."))
    assert record is None and error["error_type"] == "StatedDeadlineBeforeReport"


def test_a_year_range_classified_as_range_yields_no_record():
    response = {"target": "2026-2035", "quote": "2026-2035",
                "reason": "range"}
    assert stated_deadlines.extract_target(response, observation()) == (None, None)


def test_quote_must_be_a_substring_of_the_update_text():
    response = {"target": "Q2 2026", "quote": "Finalised by Q2 2026", "reason": "delivery_target"}
    record, error = stated_deadlines.extract_target(response, observation())
    assert record is None and error["error_type"] == "StatedDeadlineQuoteNotInSource"


def test_an_unparseable_label_is_an_error_not_a_date():
    response = {"target": "end of 2026", "quote": "by the end of 2026",
                "reason": "delivery_target"}
    record, error = stated_deadlines.extract_target(
        response, observation(progress_text_clean="Due by the end of 2026."))
    assert record is None and error["error_type"] == "StatedDeadlineDateUnparseable"


def test_an_open_ended_precision_is_not_a_deadline():
    response = {"target": "Ongoing", "quote": "delivery is ongoing",
                "reason": "delivery_target"}
    record, error = stated_deadlines.extract_target(
        response, observation(progress_text_clean="Note delivery is ongoing."))
    assert record is None and error["error_type"] == "StatedDeadlineDateUnparseable"


def test_a_malformed_response_is_an_error():
    for bad in ({}, {"target": None, "quote": "x", "reason": "later"},
                {"target": None, "quote": "", "reason": "delivery_target"},
                {"target": 2026, "quote": "x", "reason": "delivery_target"}):
        record, error = stated_deadlines.extract_target(bad, observation())
        assert record is None and error["error_type"] == "StatedDeadlineInvalidResponse"


def test_latest_observation_only_and_complete_actions_skipped():
    actions = [{"action_id": "a#1", "action_text": "A",
                "plan_slug": "climate-action-plan-2025-annex-of-actions"},
               {"action_id": "a#2", "action_text": "B",
                "plan_slug": "climate-action-plan-2025-annex-of-actions"},
               {"action_id": "a#3", "action_text": "C",
                "plan_slug": "climate-action-plan-2025-annex-of-actions"}]
    observations = [
        observation(action_id="a#1", as_of="2025-01-01"),
        observation(action_id="a#1", as_of="2026-01-01", report_slug="newer"),
        observation(action_id="a#2", as_of="2026-01-01", status="Complete"),
        observation(action_id="a#3", as_of="2024-01-01", status="Complete"),
        observation(action_id="a#3", as_of="2025-01-01", status="Delayed"),
    ]
    selected = stated_deadlines.latest_observations(actions, observations)
    assert [(o["action_id"], o["report_slug"]) for o in selected] == [
        ("a#1", "newer"), ("a#3", "climate-action-plan-2025-q4-progress-report")]
    assert all(o["action_text"] and o["plan_slug"] for o in selected)


def test_non_cap_actions_are_skipped():
    actions = [{"action_id": "smp#1", "action_text": "S",
                "plan_slug": "sustainable-mobility-policy-action-plan-2022-2025"}]
    assert stated_deadlines.latest_observations(
        actions, [observation(action_id="smp#1")]) == []


def test_model_failure_logs_an_error_and_writes_nothing():
    cache = {}
    actions = [{"action_id": "a#1", "action_text": "A",
                "plan_slug": "climate-action-plan-2025-annex-of-actions"}]
    records, errors, stats = stated_deadlines.build_records(
        actions, [observation(action_id="a#1")],
        model="deepseek-v4-flash", cache=cache, api_fn=lambda *a: "")
    assert records == [] and stats["model_calls"] == 1
    assert errors[0]["error_type"] == "StatedDeadlineModelError"
    assert cache == {}


def test_a_cached_response_is_not_called_again():
    text = "The framework is expected to be finalised by Q2 2026."
    key = stated_deadlines.cache_key(text, "deepseek-v4-flash")
    cache = {key: {"model": "deepseek-v4-flash", "prompt_version": 1,
                   "response": {"target": "Q2 2026", "quote": "finalised by Q2 2026",
                                "reason": "delivery_target"},
                   "cached_at": "2026-12-06T00:00:00+00:00"}}

    def boom(*_args):
        raise AssertionError("model must not be called on a cache hit")
    actions = [{"action_id": "a#1", "action_text": "A",
                "plan_slug": "climate-action-plan-2025-annex-of-actions"}]
    records, _, stats = stated_deadlines.build_records(
        actions, [observation(action_id="a#1")],
        model="deepseek-v4-flash", cache=cache, api_fn=boom)
    assert len(records) == 1 and stats["model_calls"] == 0 and stats["from_cache"] == 1


def test_model_id_defaults_to_deepseek_v4_1_flash(monkeypatch):
    monkeypatch.delenv("STATED_DEADLINE_MODEL", raising=False)
    monkeypatch.delenv("MOTIONS_LLM_MODEL", raising=False)
    assert stated_deadlines.model_id() == "deepseek-v4.1-flash"
