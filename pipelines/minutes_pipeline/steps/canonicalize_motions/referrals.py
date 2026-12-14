"""Find motions that the minutes only send to a committee.

Cork City Council lists motions under "An Chomhairle considered and approved the
referral to the relevant Committee of the following motions". The council
approved the referral, not the motions, so the minutes record no decision on them.
"""
from __future__ import annotations

import re

# The sentence that opens a referral list, up to the first item or quote.
_INTRO = re.compile(
    r"approved\s+the\s+referral\s+(?:of|to)\b[^:‘“]{0,160}?\bmotions?\b[^:‘“]{0,160}?"
    r"(?=[:‘“]|\n\s*\d{1,2}\.\d)", re.I)
# What ends the list: a new top-level heading, or another recorded act.
_NEXT_SECTION = re.compile(
    r"^\s*\d{1,2}\.?\s+[A-ZÁÉÍÓÚ][A-ZÁÉÍÓÚ’'&,/ \-]{4,}", re.M)
_OTHER_ACT = re.compile(
    r"An\s+Chomhairle\s+(?:considered|agreed|noted|approved|resolved|deferred)"
    r"|On\s+the\s+proposal\s+of", re.I)
# "(Proposer: ...)" directly followed by the name of the receiving committee.
_COMMITTEE_LINE = re.compile(
    r"[’'”\"\s.]*\(\s*Proposer[^)]{0,120}\)\s*\n\s*[^\n]{0,90}(?:\n[^\n]{0,60})?"
    r"(?:Functional\s+Committee|Strategic\s+Policy\s+Committee|Local\s+Area\s+Committee"
    r"|Corporate\s+Policy\s+Group|Party\s+Whips)", re.I)
_PREFIX_WORDS = 8


def _locate(text: str, motion_text: str) -> list[tuple[int, int]]:
    words = motion_text.split()
    if not words:
        return []

    def spans(part):
        pattern = r"\s+".join(map(re.escape, part))
        return [m.span() for m in re.finditer(pattern, text)]

    found = spans(words)
    if not found and len(words) >= _PREFIX_WORDS:
        # A page number can split the end of a motion.
        found = spans(words[:_PREFIX_WORDS])
    return found


def _referred_at(text: str, start: int, end: int) -> bool:
    intro = None
    for intro in _INTRO.finditer(text, 0, start + 1):
        pass
    if intro is not None:
        opened = intro.end()
        if not _NEXT_SECTION.search(text, opened, start) and not _OTHER_ACT.search(text, opened, start):
            return True
    return _COMMITTEE_LINE.match(text, end) is not None


def only_referred(text: str | None, motion_text: str) -> bool:
    """True when every place the motion appears in the minutes is a referral.

    A motion that cannot be found, or that also appears outside a referral,
    returns False: its extracted status is then left alone.
    """
    found = _locate(text or "", motion_text)
    return bool(found) and all(_referred_at(text or "", *span) for span in found)
