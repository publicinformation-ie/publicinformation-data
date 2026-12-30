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

_TOWNLAND = r"\bin\s+the\s+townland\s+of\s+"


def _freehold(public_body_id, meeting_date, area, townland_end):
    """A disposal told apart by its area: the address, then the townland."""
    anchor = rf"(?<![\d.]){area}\s+hectares\b"
    # The first "at" after the area.
    start = rf"{anchor}(?:(?!\bat\b).)*\bat\s+(?:the\s+garden\s+of\s+)?"
    return (
        Rule(public_body_id, meeting_date, anchor, start,
             r"\s+(?:situated\s+)?in\s+the\s+townland\s+of\b"),
        Rule(public_body_id, meeting_date, anchor, _TOWNLAND, townland_end),
    )


def _laois(meeting_date, area):
    return _freehold(1470, meeting_date, area, r"\s+for\s+a\s+consideration\b")


def _kerry(meeting_date, area):
    return _freehold(1449, meeting_date, area, r"\s*(?:[,(]|District\s+Electoral\b|in\s+the\s+District\b)")


RULES = (
    _sale("2026-02-09", "CW11257F", _ONE_BUYER, _ACCORDANCE),
    _sale("2026-04-13", "CW33125F", _SEVERAL_BUYERS, _CONSIDERATION),
    _sale("2026-04-13", "CW32778F", _ONE_BUYER, _CONSIDERATION),
    _sale("2026-04-13", "CW32830F", _ONE_BUYER, _CONSIDERATION),
    # The settlement motion.
    Rule(1085, "2026-04-13", _SETTLEMENT, r"\bto\s+(?:(?!\bof\b)[^,\d])+\bof\s+", _CONSIDERATION),
    Rule(1085, "2026-04-13", _SETTLEMENT,
         r"\bHouse\s+No\W{0,2}s\W{0,2}\s+\d+\s+and\s+", r"(?!\w)", r"\d+[A-Za-z]?"),
    *_laois("2026-05-25", r"0\.0300"),
    *_laois("2026-05-25", r"0\.0203"),
    *_laois("2026-05-25", r"0\.0215"),
    *_laois("2026-05-25", r"0\.0254"),
    *_laois("2026-09-28", r"0\.0090"),
    *_laois("2026-09-28", r"0\.1178"),
    *_laois("2026-09-28", r"0\.446"),
    *_laois("2026-09-28", r"0\.3980"),
    *_laois("2026-09-28", r"0\.0137"),
    *_laois("2026-11-30", r"0\.1301"),
    *_laois("2026-11-30", r"0\.0592"),
    Rule(1470, "2026-09-16", r"\bsurface\s+water\s+runoff\b",
         r"\bimpacting\s+the\s+location\s+at\s+", r",?\s+and\s+note\b"),
    Rule(1470, "2026-10-21", r"\bDrainage\s+Works\s+outside\b",
         r"\boutside\s+House\s+at\s+", r"\.?\s*$"),
    *_kerry("2026-02-16", r"0\.01"),
    *_kerry("2026-03-23", r"0\.10"),
    # The land folio that goes with that address.
    Rule(1449, "2026-03-23", r"(?<![\d.])0\.10\s+hectares\b[^.]*?\bFolio",
         r"\bin\s+part\s+of\s+Folio\s+", r"\s+at\b"),
    *_kerry("2026-09-21", r"0\.02"),
    *_kerry("2026-10-19", r"0?\.02"),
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
