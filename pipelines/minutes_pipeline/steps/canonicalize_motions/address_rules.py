"""Keep private home addresses out of motions that are extracted again.

One rule per motion. A rule matches only the public text on either side of the
address, so it holds nothing about the address or the person. Do not add an
address, a part or hash of one, its length or a name here.
"""

import re
from typing import NamedTuple

PLACEHOLDER = "[address removed]"


class Rule(NamedTuple):
    public_body_id: int
    meeting_date: str
    anchor: str  # public phrase that identifies the motion
    before: str  # public text up to the address
    after: str   # public text that follows the address
    target: str = r".+?"


def _sale(meeting_date, folio, before, after):
    anchor = rf"\bFolio\s+{folio}\b"
    return Rule(1085, meeting_date, anchor, rf"{anchor}(?:(?!\bto\b).)*\bto\s+{before}", after)


# A name holds no digit and no "of": either means the wording has changed.
_NAME = r"(?:(?!\bof\b)[^,&\d])+"
_ONE_BUYER = _NAME + r",\s+"
# Several names, the last two joined by "&".
_SEVERAL_BUYERS = rf"(?:{_NAME},\s+)*{_NAME}&{_NAME},\s+"
_CONSIDERATION = r",?\s+in\s+consideration\b"
_ACCORDANCE = r",?\s+in\s+accordance\b"
_SETTLEMENT = r"\bTerms\s+of\s+a\s+Settlement\s+Agreement\b"

RULES = (
    _sale("2026-02-09", "CW11257F", _ONE_BUYER, _ACCORDANCE),
    _sale("2026-04-13", "CW33125F", _SEVERAL_BUYERS, _CONSIDERATION),
    _sale("2026-04-13", "CW32778F", _ONE_BUYER, _CONSIDERATION),
    _sale("2026-04-13", "CW32830F", _ONE_BUYER, _CONSIDERATION),
    # The settlement motion.
    Rule(1085, "2026-04-13", _SETTLEMENT, r"\bto\s+(?:(?!\bof\b)[^,\d])+\bof\s+", _CONSIDERATION),
    Rule(1085, "2026-04-13", _SETTLEMENT,
         r"\bHouse\s+No\W{0,2}s\W{0,2}\s+\d+\s+and\s+", r"(?!\w)", r"\d+[A-Za-z]?"),
)


def redact_address(text, public_body_id, meeting_date):
    """Return (text, complete). `complete` is False when a rule is for this
    motion but did not find its place, so the text may hold the address."""
    complete = True
    for rule in RULES:
        if (rule.public_body_id, rule.meeting_date) != (public_body_id, meeting_date):
            continue
        if not re.search(rule.anchor, text, re.IGNORECASE):
            continue
        pattern = rf"(?P<before>{rule.before})(?:{re.escape(PLACEHOLDER)}|{rule.target})(?={rule.after})"
        text, found = re.subn(pattern, lambda m: m["before"] + PLACEHOLDER, text,
                              count=1, flags=re.IGNORECASE | re.DOTALL)
        complete = complete and found == 1
    return text, complete
