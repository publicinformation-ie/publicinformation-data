"""Bridge between the FOI pipeline's code maps and the published FOI schemes.

The code maps (`status_map`, `requester_type_map`) own membership and aliases;
the scheme YAML owns meaning. This module exposes both views so the semantics
generator can fail on any difference and publish aliases as hidden labels.
"""
from __future__ import annotations

import re

from src.lib import requester_type_map as rtm
from src.lib import status_map as sm
from src.lib.vocabulary_publish import Scheme, SchemeError

STATUS_SCHEME = "foi-decision-status"
REQUESTER_SCHEME = "foi-requester-type"


def slug(value: str) -> str:
    """Notation for a canonical value: lowercase, hyphen-separated."""
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def canonical_values(scheme_id: str) -> list[str]:
    if scheme_id == STATUS_SCHEME:
        return sm.get_canonical_statuses()
    if scheme_id == REQUESTER_SCHEME:
        return list(rtm.CANONICAL_REQUESTER_TYPES)
    raise KeyError(scheme_id)


def status_aliases() -> dict[str, list[str]]:
    """Notation -> raw strings that `canonicalize_status` resolves to it through its lookup table.
    A synonym the lookup assigns to an earlier canonical value (first one wins) is not an alias here."""
    out: dict[str, list[str]] = {slug(c): [] for c in sm.CANONICAL_STATUSES}
    for canonical, synonyms in sm.get_status_synonyms().items():
        for syn in synonyms:
            if sm._STATUS_LOOKUP.get(sm._normalize_status(syn)) == canonical:  # noqa: SLF001
                out[slug(canonical)].append(syn)
    return out


def requester_aliases() -> dict[str, list[str]]:
    """Notation -> lookup keys that map to the canonical requester type; no-data sentinels excluded."""
    out: dict[str, list[str]] = {slug(c): [] for c in rtm.CANONICAL_REQUESTER_TYPES}
    for raw, canonical in rtm._LOOKUP.items():  # noqa: SLF001
        if raw in rtm.REQUESTER_NO_DATA_SENTINELS:
            continue
        out[slug(canonical)].append(raw)
    return out


def hidden_labels(scheme_id: str) -> dict[str, list[str]]:
    if scheme_id == STATUS_SCHEME:
        return status_aliases()
    if scheme_id == REQUESTER_SCHEME:
        return requester_aliases()
    return {}


def check_canonical_agreement(scheme: Scheme, canonical: list[str]) -> None:
    """Fail when the scheme's preferred labels and the code's canonical values differ."""
    in_scheme = {c.label for c in scheme.concepts}
    missing = sorted(set(canonical) - in_scheme)
    extra = sorted(in_scheme - set(canonical))
    problems = []
    if missing:
        problems.append(f"canonical value(s) in code but not in the scheme: {', '.join(missing)}")
    if extra:
        problems.append(f"value(s) in the scheme but not in code: {', '.join(extra)}")
    for c in scheme.concepts:
        if c.label in canonical and c.notation != slug(c.label):
            problems.append(f"'{c.label}' has notation '{c.notation}', expected '{slug(c.label)}'")
    if problems:
        raise SchemeError(f"scheme '{scheme.id}' disagrees with the code map: " + "; ".join(problems))
