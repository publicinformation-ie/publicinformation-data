import re
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"\b0\d{2}[ -]\d{3}[ -]\d{4}\b|\b0\d{1,2}[- ]?\d{6,7}\b")


def test_fixtures_are_redacted():
    paths = sorted(FIXTURES.glob("*.html"))
    assert paths, "no fixtures captured"
    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert {m for m in EMAIL.findall(text)} <= {"redacted@example.invalid"}, path.name
        assert PHONE.findall(text) == [], path.name
