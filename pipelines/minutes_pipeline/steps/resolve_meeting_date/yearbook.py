"""Split a file that holds a whole year of council meetings into one record per meeting.

Wexford publishes one PDF per year. Each meeting in it opens with a heading
("Minutes of Meeting of Wexford County Council / Held on Monday, 10th January,
2011"), and each page has a line with the meeting's date ("County Council
Meeting 10.01.11"). The headings give the split; the page lines check it.

Fails closed: a meeting whose page lines show another date is held, and so is a
motion that cannot be placed in exactly one meeting.
"""
from __future__ import annotations

import re
from datetime import date

from steps.dedupe_minutes_files.process import similarity

_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august",
           "september", "october", "november", "december")
# Minutes of one meeting often name the previous one or two; a year file has ten or more.
MIN_MEETINGS = 5
_PREFIX_WORDS = 8
_TITLE_CHARS = 60      # room for a "WEXFORD COUNTY COUNCIL" line above a heading
_REPRINT = 0.8         # the same minutes printed twice in one file

_HEADING = re.compile(
    r"^[ \t]*(?:Minutes|MINUTES) (?i:of (?:\w+ ){0,5}meeting of\s+(?:[\w-]+ ){1,3}county council"
    r"\s+held\s+on\s+(?:\w+day,?\s+)?(\d{1,2})\s?(?:st|nd|rd|th)?\s+("
    + "|".join(_MONTHS) + r"),?\s+((?:19|20)\d{2}))", re.M)
_PAGE_LINE = re.compile(
    r"^[ \t]*(?:Special |Adjourned |First |Statutory )*(?:County Council|Annual|Budget) Meeting"
    r"(?: of [\w ]+ County Council)?(?:\s*–)?\s+(\d{1,2})\.(\d{1,2})\.(\d{2}|\d{4})[ \t]*$", re.M)


def _headings(text):
    """[(start, date)] of every meeting heading, in file order."""
    found = []
    for m in _HEADING.finditer(text):
        try:
            found.append((m.start(), date(int(m.group(3)),
                                          _MONTHS.index(m.group(2).lower()) + 1, int(m.group(1)))))
        except ValueError:
            continue
    return found


def _short(day):
    return day.day, day.month, day.year % 100


def _page_dates(text, start, end, next_day):
    """Dates on page lines in text[start:end], without the next meeting's own
    first page line, which is printed just above its heading."""
    out = set()
    for m in _PAGE_LINE.finditer(text, start, end):
        shown = (int(m.group(1)), int(m.group(2)), int(m.group(3)) % 100)
        if next_day and shown == _short(next_day) and end - m.end() <= _TITLE_CHARS:
            continue
        out.add(shown)
    return out


def _drop_reprints(text, heads):
    """Headings without a second printing of the same minutes."""
    ends = [s for s, _ in heads[1:]] + [len(text)]
    kept, cuts = [], []
    for (start, day), end in zip(heads, ends):
        copy = any(day == d and similarity({"text": text[s:e]}, {"text": text[start:end]}) >= _REPRINT
                   for s, e, d in kept)
        if copy:
            cuts.append((start, end))
        else:
            kept.append((start, end, day))
    return kept, cuts


def _positions(text, motion_text):
    words = (motion_text or "").split()
    if not words:
        return []

    def find(part):
        return [m.start() for m in re.finditer(r"\s+".join(map(re.escape, part)), text)]

    found = find(words)
    if not found and len(words) >= _PREFIX_WORDS:
        found = find(words[:_PREFIX_WORDS])   # a page break can split the end of a motion
    return found


def _place(text, starts, motions, cuts):
    """The meeting index of each motion, or None when it is not certain.
    Text in `cuts` is a second printing and is ignored."""
    def meeting_at(pos):
        return max(i for i, s in enumerate(starts) if s <= pos)

    spots = [[p for p in _positions(text, m.get("motion_text"))
              if p >= starts[0] and not any(s <= p < e for s, e in cuts)]
             for m in motions]
    anchors = [p[0] if len(p) == 1 else None for p in spots]
    placed = []
    for i, found in enumerate(spots):
        options = {meeting_at(p) for p in found}
        if len(options) == 1:
            placed.append(options.pop())
            continue
        # Motions are extracted in file order, so the nearest motions with one
        # known position show where this one can be.
        before = next((a for a in reversed(anchors[:i]) if a is not None), starts[0])
        after = next((a for a in anchors[i + 1:] if a is not None), len(text))
        if found:
            options = {meeting_at(p) for p in found if before <= p <= after}
        else:
            options = {meeting_at(before), meeting_at(min(after, len(text)))}
        placed.append(options.pop() if len(options) == 1 else None)
    return placed


def _error(record, error_type, message):
    return {"error_type": error_type, "error_message": message,
            "context": {"public_body_id": record.get("public_body_id"),
                        "file_url": record.get("file_url")}}


def split_yearbook(record):
    """Return (records, errors). A file that is not a year file comes back unchanged."""
    text = record.get("text") or ""
    heads = _headings(text)
    if len({d for _, d in heads}) < MIN_MEETINGS:
        return [record], []

    meetings, cuts = _drop_reprints(text, heads)
    starts = [s for s, _, _ in meetings]
    motions = record.get("motions") or []
    placed = _place(text, starts, motions, cuts)
    errors = [_error(record, "UnplacedMotion",
                     f"cannot tell which meeting this motion is from: {(m.get('motion_text') or '')[:120]!r}")
              for m, where in zip(motions, placed) if where is None]

    parts = []
    following = dict(heads)
    for i, (start, end, day) in enumerate(meetings):
        own = [m for m, where in zip(motions, placed) if where == i]
        others = _page_dates(text, start, end, following.get(end)) - {_short(day)}
        if others:
            shown = ", ".join("%02d.%02d.%02d" % d for d in sorted(others))
            errors.append(_error(record, "MissedMeetingHeading",
                                 f"the {day.isoformat()} meeting has pages dated {shown}; "
                                 f"{len(own)} motions held"))
            continue
        parts.append({**record, "text": text[start:end], "motions": own,
                      "meeting_date": day.isoformat(), "meeting_part": i + 1})
    return parts, errors
