"""Keyed fingerprints of private values that must stay redacted.

A plain hash of an email, phone number or name can be guessed: hash likely values
until one matches. These fingerprints are HMAC-SHA-256 with a secret key that is
never committed, so they cannot be tested against a guess without the key.

The key is read from REDACTION_KEY, or from ~/.config/publicinformation/redaction.key.
Without it, or with another key, redaction stops with an error instead of letting
a listed value through. To list a new value, run ``uv run python -m src.lib.redaction_key`` (it asks for
the value). For a description in html_logs.json, add ``--description``.
"""

import hashlib
import hmac
import os
from functools import lru_cache
from pathlib import Path

KEY_ENV = "REDACTION_KEY"
KEY_FILE = Path.home() / ".config/publicinformation/redaction.key"
# Fingerprint of a fixed public phrase: tells a wrong key from the right one.
KEY_CHECK = "e30c559d3fb99113032088fffaaad02d7b6c198376425d5cb91448cb6e3bdae4"
_CHECK_PHRASE = b"redaction-key-check"


class RedactionKeyError(RuntimeError):
    """The redaction key is missing or is not the one the lists were made with."""


@lru_cache(maxsize=None)
def _file_key(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def _read_key() -> str:
    key = os.environ.get(KEY_ENV)
    if not key and KEY_FILE.is_file():
        key = _file_key(KEY_FILE)
    if not key:
        raise RedactionKeyError(f"no redaction key: set {KEY_ENV} or create {KEY_FILE}")
    return key


@lru_cache(maxsize=None)
def _keyed(key: str, check: str) -> hmac.HMAC:
    keyed = hmac.new(key.encode(), digestmod=hashlib.sha256)
    probe = keyed.copy()
    probe.update(_CHECK_PHRASE)
    if not hmac.compare_digest(probe.hexdigest(), check):
        raise RedactionKeyError("wrong redaction key")
    return keyed


def key_present() -> bool:
    """Whether any key is set, right or wrong."""
    return bool(os.environ.get(KEY_ENV)) or KEY_FILE.is_file()


def require_key() -> None:
    """Raise RedactionKeyError now, not after the work that leads to redaction."""
    _keyed(_read_key(), KEY_CHECK)


def fingerprint(value: str) -> str:
    keyed = _keyed(_read_key(), KEY_CHECK).copy()
    keyed.update(value.encode())
    return keyed.hexdigest()


if __name__ == "__main__":
    import getpass
    import sys

    if "--check" in sys.argv[1:]:
        try:
            require_key()
        except RedactionKeyError as exc:
            sys.exit(str(exc))
        sys.exit(0)
    entered = getpass.getpass("Text: ")
    if "--description" in sys.argv[1:]:
        normalised = " ".join(entered.split())
        print(fingerprint(hashlib.sha256(normalised.encode()).hexdigest()))
    else:
        print(fingerprint(entered.strip().lower()))
