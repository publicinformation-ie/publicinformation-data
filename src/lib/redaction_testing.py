"""What tests that need the real redaction key do when there is none."""

import os

import pytest

from . import redaction_key

# Set only by CI, for pull requests from forks: they cannot read the secret.
OPTIONAL_ENV = "REDACTION_KEY_OPTIONAL"
# Read when conftest.py imports this, before it stands in a test key.
HAS_KEY = redaction_key.key_present()


def require_real_key() -> None:
    if HAS_KEY:
        return
    reason = "needs the real redaction key"
    if os.environ.get(OPTIONAL_ENV) == "1":
        pytest.skip(reason)
    pytest.fail(f"{reason}: set {redaction_key.KEY_ENV} or create {redaction_key.KEY_FILE}")
