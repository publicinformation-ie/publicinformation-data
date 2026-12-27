import hashlib
import sys
from pathlib import Path

import pytest

from src.lib import redact_emails as module

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import redact_emails as script  # noqa: E402


@pytest.fixture
def listed(monkeypatch):
    digest = hashlib.sha256(b"jo.bloggs@example.ie").hexdigest()
    monkeypatch.setattr(module, "PERSONAL_EMAIL_HASHES", {digest})


@pytest.mark.parametrize("text, expected", [
    ("Mail Jo.Bloggs@example.ie, please", "Mail [email removed], please"),
    ("tojo.bloggs@example.ie", "to[email removed]"),
    ("jo.bloggs@example .ie asked", "[email removed] asked"),
    ("jo.bloggs@\nexample.ie", "[email removed]"),
    (r"line\njo.bloggs@example.ie", r"line\n[email removed]"),
    ("jo.bloggs@example.ie.Dates", "[email removed].Dates"),
    ("jo.bloggs@example.ieor bob@x.ie", "[email removed]or bob@x.ie"),
    ("sent from@jo.bloggs@example.ie", "sent from@[email removed]"),
    ("by@x.iefromjo.bloggs@example.ieor more", "by@x.iefrom[email removed]or more"),
    ("foi@example.ie", "foi@example.ie"),
])
def test_redacts_listed_address(listed, text, expected):
    assert module.redact_emails(text) == expected


def test_no_tracked_file_holds_a_listed_address(monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    assert script.main(["--check"]) == 0, capsys.readouterr().out
