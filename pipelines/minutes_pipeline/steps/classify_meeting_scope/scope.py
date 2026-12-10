"""Decide from a minutes file itself whether it records a full council meeting,
a municipal district meeting, or a committee meeting.

Signals are read in order of reliability: the link text on the council page,
the file name, then the heading on the first page. The first signal that names
a scope decides. A file with no scope signal is a full council meeting, which
matches how these files were labeled before this step existed."""
import re
from urllib.parse import unquote, urlparse

COUNCIL = "council"
MUNICIPAL_DISTRICT = "municipal_district"
COMMITTEE = "committee"

HEADING_CHARS = 400  # only the top of page one: later text cites other bodies

_MD = re.compile(
    r"municipal\s+distr?ict|metropolitan\s+district|borough\s+district"
    r"|(?<![a-z])m\.?d(?![a-z])",
    re.I)
_COMMITTEE = re.compile(
    r"(?<![a-z])(s\.?p\.?c|strategic\s+policy\s+committee|committee|ltacc|corporate\s+policy\s+group|joint\s+policing)(?![a-z])",
    re.I)
# A full-council heading that happens to contain a committee word.
_COUNCIL = re.compile(r"full\s+council|plenary", re.I)

# "Municipal District of Tullow", "Carlow Municipal District", "Loughrea MD"
_MD_WORDS = r"(?i:municipal\s+distr?ict|metropolitan\s+district|borough\s+district)"
_WORD = r"[A-Z][\w'’-]*"
_MD_OF = re.compile(_MD_WORDS + r"\s+of\s+(?:the\s+)?(" + _WORD + r")(?:\s+(" + _WORD + r"))?")
_MD_BEFORE = re.compile(r"(?:(" + _WORD + r")\s+)?(" + _WORD + r")\s+(?:" + _MD_WORDS
                        + r"|M\.?D)(?![a-z])")
_NOT_A_PLACE = {
    "minutes", "minute", "meeting", "meetings", "monthly", "ordinary", "special", "annual",
    "general", "agm", "the", "of", "county", "council", "comhairle", "contae", "draft",
    "main", "budget", "and", "for", "cllr", "clir", "cathaoirleach", "leas-chathaoirleach",
    "members", "member", "councillor", "present", "bardasach", "duiche", "dúiche",
}
_MONTHS = {"january", "february", "march", "april", "may", "june", "july", "august",
           "september", "october", "november", "december"}
DISTRICT_SCAN_CHARS = 1500


def _is_place_word(w):
    lw = w.lower()
    return lw not in _NOT_A_PLACE and lw not in _MONTHS and not re.search(r"\d", w)


def _candidates(text):
    for m in _MD_OF.finditer(text):
        first, second = m.group(1), m.group(2)
        if _is_place_word(first):
            yield first
            if second and _is_place_word(second):
                yield f"{first} {second}"
    for m in _MD_BEFORE.finditer(text):
        first, last = m.group(1), m.group(2)
        if _is_place_word(last):
            yield last
            if first and _is_place_word(first):
                yield f"{first} {last}"


def district_name(texts):
    """The district the texts name most often, or None.

    Votes count each candidate place next to "Municipal District"; on a tie
    the longer name wins (so "West Cork" beats "Cork" only when equally cited)."""
    votes = {}
    for text in texts:
        for c in _candidates(text):
            votes[c] = votes.get(c, 0) + 1
    if not votes:
        return None
    return max(votes, key=lambda c: (votes[c], len(c)))


# "Minutes of [the] [Meeting of the] <X> Strategic Policy Committee"
_COMMITTEE_NAME = re.compile(
    r"(?:minutes\s+of\s+(?:the\s+)?(?:meeting\s+of\s+(?:the\s+)?)?)?"
    r"([A-Z][A-Za-z,&'’ -]{2,120}?)\s*"
    r"(strategic\s+policy\s+committee|s\.?p\.?c|committee)(?![a-z])",
    re.I)
_COMMITTEE_LEAD = re.compile(
    r"^(?:.*?\b(?:minutes\s+of\s+(?:the\s+)?(?:meeting\s+of\s+(?:the\s+)?)?)|(?:.*?council\s+))", re.I)


def _heading(text):
    return " ".join((text or "")[:HEADING_CHARS].split())


def _file_name(url):
    name = unquote(urlparse(url or "").path.rsplit("/", 1)[-1])
    return re.sub(r"\.[A-Za-z0-9]{2,5}$", "", name)


def signals(record):
    """(source, text) pairs in order of reliability."""
    return [
        ("link_text", " ".join((record.get("link_text") or "").split())),
        ("file_name", _file_name(record.get("file_url"))),
        ("heading", _heading(record.get("text"))),
    ]


def scope_of_text(text):
    if _MD.search(text):
        return MUNICIPAL_DISTRICT
    if _COMMITTEE.search(text) and not _COUNCIL.search(text):
        return COMMITTEE
    return None


def _tidy_case(words):
    """Title-case a heading typed in capitals; leave mixed case as written."""
    if words.upper() != words:
        return words
    small = {"and", "of", "the", "for", "&"}
    out = [w.lower() if w.lower() in small and i else w.capitalize()
           for i, w in enumerate(words.split())]
    return " ".join(out)


def committee_name(text):
    """The committee a file names, or None. "SPC" is spelled out, so that one
    committee gets one name whichever form a heading uses."""
    m = _COMMITTEE_NAME.search(text)
    if not m:
        return None
    lead, kind = m.group(1), m.group(2)
    lead = _COMMITTEE_LEAD.sub("", lead).strip(" ,-")
    if re.fullmatch(r"s\.?p\.?c|strategic\s+policy\s+committee", kind, re.I):
        kind = "Strategic Policy Committee"
    else:
        kind = "Committee"
    name = " ".join(f"{_tidy_case(lead)} {kind}".split())
    return name or None


def classify(record):
    """Return dict(scope, via, municipal_district, committee).

    A district set by the page (a district minutes page) is kept as it is."""
    page_district = record.get("municipal_district")
    if page_district:
        return {"scope": MUNICIPAL_DISTRICT, "via": "page",
                "municipal_district": page_district, "committee": None}
    sigs = signals(record)
    for source, text in sigs:
        scope = scope_of_text(text)
        if scope is None:
            continue
        result = {"scope": scope, "via": source, "municipal_district": None, "committee": None}
        texts = [text] + [t for s, t in sigs if s != source]
        if scope == MUNICIPAL_DISTRICT:
            scan = [t for _, t in sigs[:2]] + [" ".join((record.get("text") or "")[:DISTRICT_SCAN_CHARS].split())]
            result["municipal_district"] = district_name(scan)
        else:
            result["committee"] = next(filter(None, map(committee_name, texts)), None)
        return result
    return {"scope": COUNCIL, "via": "default", "municipal_district": None, "committee": None}
