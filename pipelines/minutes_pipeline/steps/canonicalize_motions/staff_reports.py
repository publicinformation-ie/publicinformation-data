"""Status of a motion that the council took together with a staff report.

Cork City sends motions to a committee and later takes them back with a report:
"An Chomhairle considered and approved the report of the Director of Services
... on the following motion". ("An Chomhairle" is the council.)

Ruling, 14 December 2026: when the council approved the report on a motion, the
motion is carried. A later step in the same item decides instead: sent back or
deferred, amended, or withdrawn. When the council only considered or noted the
report and took no later step, no decision is recorded.
"""
from __future__ import annotations

import re

from steps.canonicalize_motions.referrals import _locate

# The ruling is about how Cork City Council writes its minutes.
RULED_BODIES = {1162}

_COUNCIL = r"(?:An\s+Chomhairle|Members(?=\s+considered\s+and\s+approved))"
_VERBS = r"(?:considered|agreed|noted|approved|resolved|deferred|rejected)"
# Any character, but not into another council act, a numbered item or a quote.
_SAME_SENTENCE = (r"(?:(?!An\s+Chomhairle\s+(?:further\s+|unanimously\s+)?" + _VERBS
                  + r"|\n\s*\d{1,2}\.\d|[‘“\":]).)")
_INTRO = re.compile(
    _COUNCIL + r"\s+((?:further\s+|unanimously\s+)?(?:considered|approved|noted|rejected|discussed)"
    + _SAME_SENTENCE + r"{0,130}?)\breports?\b" + _SAME_SENTENCE + r"{0,330}?\b(motions?)(?=\b|which)"
    + _SAME_SENTENCE + r"{0,160}?(?=[;:‘“\"]|\.\s*\n|\n\s*\d{1,2}\.\d)", re.I | re.S)
# Some meetings print the same sentence after the motion.
_INTRO_AFTER = re.compile(
    r"[’'”\"\s.]*\(\s*Proposers?[^)]{0,120}\)\s*An\s+Chomhairle\s+((?:unanimously\s+)?(?:considered|approved|noted)"
    r"[^.:]{0,60}?)\breports?\b", re.I)
_SECTION = re.compile(r"^\s*\d{1,2}\.?\s+[A-ZÁÉÍÓÚ][A-ZÁÉÍÓÚ’'&,/ \-]{4,}", re.M)
_ITEM = re.compile(r"^[ \t]*\d{1,2}\.(?:\d{1,2}\.?)+[ \t]+\S", re.M)
_HEADING_ONLY = re.compile(r"[\s.:;\-]*(?:\d{1,2}\.(?:\d{1,2}\.?)+[^a-z‘“\"]*)?[\s‘“\"\d]*")
_COUNCIL_ACT = re.compile(r"An\s+Chomhairle\s+" + _VERBS, re.I)
_ITEM_END = re.compile(
    r"^[ \t]*\d{1,2}\.(?:\d{1,2}\.?)+[ \t]+[A-ZÁÉÍÓÚ(‘“\d]|^\s*\d{1,2}\.?\s+[A-ZÁÉÍÓÚ][A-ZÁÉÍÓÚ’'&,/ \-]{4,}"
    r"|^\s*SUSPENSION\s+OF\s+(?:STANDING|THE\s+MEETING)", re.M)
_MAX_ITEM = 6000

# Three items say "considered and unanimously the report", without the verb.
_APPROVES = re.compile(r"\bapp(?:roved?|rvoed)\b|\bunanimously\s+(?:the\s*)?$", re.I)
_NEAR = r".{0,260}?"
# The report itself says that the motion is, or should be, sent elsewhere.
_REPORT_SAYS_DEFERRED = re.compile(
    r"\bthis\s+(?:motion|is\s+not\s+a\s+matter)\b[^.]{0,110}?\b(?:be|been)\s+(?:deferred|referred\s+to)\b"
    r"|\brequest\s+is\s+sought\s+to\s+defer\b", re.I)
_WITHDRAWN = re.compile(r"motions?\s+(?:be|was|is|has\s+been|had\s+been)\s+withdrawn", re.I)
_AMENDED = re.compile(
    r"(?:An\s+Chomhairle|It\s+was)\s+(?:\w+\s+)?agreed\s+to\s+(?:add|amend|delete)\b" + _NEAR + r"\bmotions?\b"
    r"|An\s+Chomhairle\s+approved\s+the\s+amended\s+motion", re.I | re.S)
_MOTION_APPROVED = re.compile(
    r"(?:approved|agreed\s+to\s+approve)\s+the\s+(?:relevant\s+)?motion\b|accordingly\s+the\s+motion\s+was\s+approved"
    r"|declared\s+the\s+report\s+rejected\s+and\s+the\s+motion\s+carried", re.I)
_SENT_BACK = re.compile(
    r"(?:An\s+Chomhairle\s+(?:\w+\s+)?agreed|It\s+was\s+agreed|vote\s+was\s+called\s+for)\s+(?:(?!An\s+Chomhairle).){0,60}?"
    r"\b(?:refer(?:red)?|defer(?:red)?|hold|keep)\b(?:(?!An\s+Chomhairle).){0,90}?\b(?:motions?|items?|matter|reports?|back)\b"
    r"((?:(?!An\s+Chomhairle)[^.]){0,200})"
    r"|An\s+Chomhairle\s+referred\s+(?:this|the)\s+(?:motion|item|report)\b([^.]{0,200})", re.I | re.S)
_SENT_BACK_FIRST = re.compile(
    r"\band\s+agreed\s+to\s+refer\s+(?:this|the(?:se)?)\s+(?:\w+\s+)?motions?\s+back\b", re.I)
_REPORT_REFUSED = re.compile(
    r"rejected\s+the\s+reports?\b|reports?\b[^.]{0,120}\bnot\s+approved", re.I)
_REPORT_APPROVED = re.compile(
    r"An\s+Chomhairle\s+(?:\w+\s+)?approved\s+the\s+reports?\b"
    r"|vote\s+carried\s*,?\s*and\s+the\s+reports?\b.{0,200}?\bapproved", re.I | re.S)


def _item_at(text, start, end):
    """(what the council did with the report, the words from there to the motion,
    the rest of the item), or None."""
    stop = _ITEM_END.search(text, end)
    rest = text[end:min(stop.start() if stop else len(text), end + _MAX_ITEM)]
    intro = None
    for intro in _INTRO.finditer(text, max(0, start - 60000), start + 1):
        pass
    if intro is not None:
        gap = text[intro.end():start]
        if intro.group(2).lower() == "motions":
            belongs = not _SECTION.search(gap)
        else:
            belongs = (len(gap) <= 260 and not _COUNCIL_ACT.search(gap)
                       and len(_ITEM.findall(gap)) <= 1 and _HEADING_ONLY.fullmatch(gap))
        if belongs:
            return intro.group(1), intro.group(0) + gap, rest
    after = _INTRO_AFTER.match(text, end)
    return (after.group(1), "", rest) if after else None


def _status(act, before, rest):
    if _WITHDRAWN.search(rest):
        return "withdrawn"
    if _AMENDED.search(rest) or _AMENDED.search(before):
        return "carried_as_amended"
    if _MOTION_APPROVED.search(rest):
        return "carried"
    back = _SENT_BACK.search(rest)
    if _REPORT_SAYS_DEFERRED.search(rest) or _SENT_BACK_FIRST.search(before):
        return "deferred"
    if back and "for information" not in " ".join((back.group(1) or back.group(2) or "").split()).lower():
        return "deferred"
    if _REPORT_REFUSED.search(rest):
        return "not_recorded"
    if _APPROVES.search(act) or _REPORT_APPROVED.search(rest):
        return "carried"
    return "not_recorded"


def report_status(text, motion_text):
    """The status the minutes give a motion with a staff report, or None when
    the motion has no staff report, cannot be found, or is found in several
    places that disagree."""
    text = text or ""
    items = [_item_at(text, *span) for span in _locate(text, motion_text or "")]
    found = {_status(*item) for item in items if item}
    return found.pop() if len(found) == 1 else None
