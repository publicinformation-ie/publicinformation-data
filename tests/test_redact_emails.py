import sys
from pathlib import Path

import pytest

from src.lib import redact_emails as module
from src.lib import redaction_key
from src.lib.redaction_key import fingerprint
from src.lib.redaction_testing import require_real_key

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import redact_emails as script  # noqa: E402


@pytest.fixture
def listed(monkeypatch):
    digest = fingerprint("jo.bloggs@example.ie")
    monkeypatch.setattr(module, "PERSONAL_EMAIL_FINGERPRINTS", {digest})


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
    require_real_key()
    monkeypatch.chdir(ROOT)
    assert script.main(["--check"]) == 0, capsys.readouterr().out


def test_redacts_a_requester_who_gives_their_own_name_or_number(monkeypatch):
    """The names and numbers here are invented."""
    digest = fingerprint
    monkeypatch.setattr(module, "REQUESTER_NAME_FINGERPRINTS", {digest("ann example")})
    monkeypatch.setattr(module, "REQUESTER_PHONE_FINGERPRINTS", {digest("0850000001")})
    assert module.redact_emails("I, Ann Example wish to") == "I, [name removed] wish to"
    assert module.redact_emails(r"I\nAnn\nExample wants") == r"I\n[name removed] wants"
    assert module.redact_emails("Did I, Bob Other, ask Ann Example?") == "Did I, Bob Other, ask Ann Example?"
    assert module.redact_emails("on 085-0000001 or") == "on [phone number removed] or"
    assert module.redact_emails("on 085-0000002 or") == "on 085-0000002 or"


def test_redacts_the_contact_block_of_an_irish_form():
    # Joined here so that the redaction script does not redact this file.
    text = "Sloinne" + ": Sampla Ainm: Áine Seoladh: 1 Sráid Uimhir fhóin: 085 000 0001 Sonraí"
    assert module.redact_emails(text) == "Sloinne: [personal details removed] Sonraí"


def test_stops_without_the_key(monkeypatch):
    monkeypatch.delenv(redaction_key.KEY_ENV, raising=False)
    monkeypatch.setattr(redaction_key, "KEY_FILE", ROOT / "no-such-key")
    with pytest.raises(redaction_key.RedactionKeyError):
        module.redact_emails("jo.bloggs@example.ie")


def test_stops_with_another_key(monkeypatch):
    monkeypatch.setenv(redaction_key.KEY_ENV, "another key")
    with pytest.raises(redaction_key.RedactionKeyError):
        module.redact_emails("jo.bloggs@example.ie")
