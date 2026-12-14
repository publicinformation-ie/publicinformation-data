from domain_model import STAGES, candidate_key, normalize_url, resolve_body


CANDIDATES = [
    (100, "Department of Transport", "department of transport"),
    (200, "Environmental Protection Agency", "environmental protection agency"),
    (300, "Department of Agriculture, Food and the Marine",
     "department of agriculture, food and the marine"),
]


def test_stages_exact_order():
    assert STAGES == [
        "framework",
        "strategy",
        "action-plan",
        "investment-plan",
        "progress-report",
        "review",
    ]


def test_normalize_url_lowercases_host_and_strips_tracking_query():
    assert normalize_url("https://Assets.gov.ie/x.pdf?utm=1") == "https://assets.gov.ie/x.pdf"


def test_normalize_url_strips_trailing_slash():
    assert normalize_url("https://www.gov.ie/en/publication/abc/") == \
        "https://www.gov.ie/en/publication/abc"


def test_normalize_url_preserves_non_tracking_query_sorted():
    assert normalize_url("https://example.ie/x.pdf?b=2&utm_source=z&a=1") == \
        "https://example.ie/x.pdf?a=1&b=2"
    assert normalize_url("https://example.ie/x.pdf?a=1&b=2") == \
        normalize_url("https://example.ie/x.pdf?b=2&a=1")


def test_normalize_url_strips_fragment():
    assert normalize_url("https://example.ie/x.pdf#page=2") == "https://example.ie/x.pdf"


def test_candidate_key_is_stable_and_url_normalized():
    a = {"url": "https://Assets.gov.ie/x.pdf?utm=1"}
    b = {"url": "https://assets.gov.ie/x.pdf"}
    assert candidate_key(a) == candidate_key(b)
    assert len(candidate_key(a)) == 64


def test_resolve_body_exact_match():
    result = resolve_body("Department of Transport", CANDIDATES)
    assert result["public_body_id"] == 100
    assert result["public_body_match"] == "exact"
    assert result["match_score"] == 1.0


def test_resolve_body_fuzzy_match_at_threshold():
    result = resolve_body("Department of Transportt", CANDIDATES)
    assert result["public_body_id"] == 100
    assert result["public_body_match"] == "fuzzy"
    assert result["match_score"] >= 0.90


def test_resolve_body_no_match_returns_null():
    result = resolve_body("Completely Unrelated Widgets Office", CANDIDATES)
    assert result["public_body_id"] is None
    assert result["public_body_match"] is None
