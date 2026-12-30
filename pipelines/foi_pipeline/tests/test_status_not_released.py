import pytest

from lib import status_map

MAPPER = next(getattr(status_map, n) for n in dir(status_map) if n.startswith("canonicalize"))


@pytest.mark.parametrize("raw, expected", [
    ("Not released Section 29/30 FOI Act", "Refused"),
    ("Not granted", "Refused"),
    ("Released", "Granted"),
    ("Partially released. Items not released under section 35.1 (a)", "Part-Granted"),
])
def test_a_negated_outcome_is_a_refusal(raw, expected):
    assert MAPPER(raw) == expected
