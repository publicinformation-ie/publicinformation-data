"""Namespace and notation helpers for COFOG level 4 extension vocabularies.

An extension publishes project-defined terms beneath COFOG 1999 classes. It is
named for its subject, not for a single class, because one extension may add
terms beneath several classes::

    https://data.publicinformation.ie/ns/cofog-1999-x-<subject>#<notation>

This module is the single writer of that pattern, so the vocabulary generator
and the RACI generator cannot compute different URIs.
"""
from __future__ import annotations

import re

BASE = "https://data.publicinformation.ie"
EXTENSION_PREFIX = "cofog-1999-x-"
# The subject of the first extension, used by the level 4 vocabulary builder.
TRANSPORT_SUBJECT = "transport"

_SUBJECT = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def check_subject(subject: str) -> str:
    """Return the subject if it is kebab-case and not a bare COFOG code.

    A name made only of digits is refused: it names a COFOG class, not an
    extension, and an extension spans whatever classes its terms anchor on.
    """
    if not _SUBJECT.fullmatch(subject):
        raise ValueError(
            f"extension subject {subject!r} is not kebab-case "
            "(lowercase letters, digits and single hyphens)")
    if subject.isdigit():
        raise ValueError(
            f"extension subject {subject!r} is a COFOG code; name the "
            "extension for its subject instead")
    return subject


def extension_namespace(subject: str) -> str:
    """The namespace base of an extension, without the trailing ``#``."""
    return f"{BASE}/ns/{EXTENSION_PREFIX}{check_subject(subject)}"


def term_uri(subject: str, code: str) -> str:
    """The URI of one term in an extension."""
    if not code:
        raise ValueError("a level 4 term needs a notation")
    return f"{extension_namespace(subject)}#{code}"
