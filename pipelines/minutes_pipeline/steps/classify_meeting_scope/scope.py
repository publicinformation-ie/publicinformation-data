"""Decide from a minutes file itself whether it records a full council meeting,
a municipal district meeting, or a committee meeting.

Signals are read in order of reliability: the link text on the council page,
the file name, then the heading on the first page. The first signal that names
a scope decides. A file with no scope signal is a full council meeting, which
matches how these files were labeled before this step existed."""
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlparse

COUNCIL = "council"
MUNICIPAL_DISTRICT = "municipal_district"
COMMITTEE = "committee"

# Committees that councils write in many ways. One name each, because the
# name is part of the motion id.
_KNOWN_COMMITTEES = [
    (re.compile(r"(?<![a-z])l\.?c\.?d\.?c(?![a-z])"
                r"|community\s+(?:and\s+)?development\s+[cg]ommittee", re.I),
     "Local Community Development Committee"),
    (re.compile(r"(?<![a-z])lcsp(?![a-z])|community\s+safety\s+partnership", re.I),
     "Local Community Safety Partnership"),
    (re.compile(r"(?<![a-z])ltacc(?![a-z])|traveller\s+accommodation\s+consultative\s+committee", re.I),
     "Local Traveller Accommodation Consultative Committee"),
]

# "Meeting of Westmeath County Council held ..." names the meeting itself.
# Districts and committees after "held" are only places or other meetings.
_COUNCIL_TITLE = re.compile(
    r"meeting\s+(?:\([^)]*\)\s*)?of\s+(?:the\s+)?(?:(?!municipal|district)[\w’'-]+\s+){1,2}"
    r"(?:(?:city\s+(?:and|&)\s+)?county|city)\s+council(?!['’]s)"
    r"(?!(?:(?!\bheld\b).){0,90}(?:municipal|district|committee|\bspc\b))"
    r"|(?:special|monthly|ordinary|annual|statutory|plenary|county|city)\s+council\s+meeting",
    re.I)

HEADING_CHARS = 400  # only the top of page one: later text cites other bodies

_MD = re.compile(
    r"municipal\s+distr?i?ct|metropolitan\s+district|borough\s+district"
    r"|(?<![a-z])m\.?d(?![a-z])",
    re.I)
_COMMITTEE = re.compile(
    r"(?<![a-z])(s\.?p\.?c|strategic\s+policy\s+committee|committee|ltacc|corporate\s+policy\s+group|joint\s+policing)(?![a-z])",
    re.I)
# A full-council heading that happens to contain a committee word.
_COUNCIL = re.compile(r"full\s+council|plenary", re.I)

_MD_WORDS = r"(?:municipal distr?i?ct|metropolitan district|borough district|md)"
_DISTRICTS = {body: names for body, names in json.loads(
    (Path(__file__).parent / "district_names.json").read_text(encoding="utf-8")).items()
    if not body.startswith("_")}
DISTRICT_SCAN_CHARS = 1500


def _plain(text):
    return re.sub(r"[\W_]+", " ", text.lower()).strip()


def district_name(body_id, texts):
    """The listed district of this council that the texts name, or None.

    Texts are read in order. A place next to "Municipal District" decides,
    and the first one wins; a text that names exactly one listed district
    without those words decides next. Nothing else is guessed."""
    spellings = {_plain(s): name
                 for name, others in _DISTRICTS.get(str(body_id), {}).items()
                 for s in (name, *others)}
    if not spellings:
        return None
    place = "(" + "|".join(sorted(map(re.escape, spellings), key=len, reverse=True)) + ")"
    beside = re.compile(rf"\b{place} {_MD_WORDS}\b|\b{_MD_WORDS} of (?:the )?{place}\b")
    texts = [_plain(t) for t in texts]
    for text in texts:
        m = beside.search(text)
        if m:
            return spellings[m.group(1) or m.group(2)]
    for text in texts:
        named = {spellings[p] for p in re.findall(rf"\b{place}\b", text)}
        if len(named) == 1:
            return named.pop()
    return None


# "Minutes of [the] [Meeting of the] <X> Strategic Policy Committee"
_COMMITTEE_NAME = re.compile(
    r"(?:minutes\s+of\s+(?:the\s+)?(?:meeting\s+of\s+(?:the\s+)?)?)?"
    r"([A-Z][A-Za-z,&'’ -]{2,120}?)\s*"
    r"(strategic\s+policy\s+committee|s\.?p\.?c|committee)(?![a-z])",
    re.I)
_COMMITTEE_LEAD = re.compile(
    r"^(?:.*?\b(?:minutes\s+(?:of|from)\s+(?:the\s+)?(?:meeting\s+of\s+(?:the\s+)?)?)|(?:.*?council\s+))", re.I)

# "Strategic Policy Committee Meeting on <name> on 9 December 2022" and
# "Strategic Policy Committee — <name> Minutes of Meeting Held on ...":
# the name follows the committee words instead of preceding them.
_COMMITTEE_AFTER = re.compile(
    r"strategic\s+policy\s+committee\s*(?:—|–|:)\s*([A-Z][A-Za-z,&'’ -]{2,80}?)"
    r"(?=\s+(?:minutes\s+of|held\s+on|date\s*:|microsoft|in\s+the\s+council"
    r"|in\s+the\s+townhall|council\s+chamber|on\s+\d)|$)"
    r"|strategic\s+policy\s+committee\s+meeting\s+on\s+([A-Z][A-Za-z,&'’ -]{2,80}?)"
    r"(?=\s+(?:minutes\s+of|held\s+on|date\s*:|microsoft|in\s+the\s+council"
    r"|in\s+the\s+townhall|council\s+chamber|on\s+\d)|$)", re.I)


# "Climate-Action-Community" is a file name; the rest are words from sentences.
_NOT_A_NAME = re.compile(
    r"\w-\w+-\w|\b(?:minutes|meeting|held|rising|draft|signed|memo|chair|room|council|cllr|in)\b", re.I)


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


def known_committee(text):
    return next((name for pattern, name in _KNOWN_COMMITTEES if pattern.search(text)), None)


def scope_of_text(text):
    """The scope that comes first in the text, or None."""
    found = [(m.start(), COMMITTEE) for pattern, _ in _KNOWN_COMMITTEES
             if (m := pattern.search(text))]
    title = _COUNCIL_TITLE.search(text)
    if title and all(title.start() < start for start, _ in found):
        before = text[:title.start()]
        if not _MD.search(before) and not _COMMITTEE.search(before):
            return COUNCIL
    if found:
        return COMMITTEE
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
    committee gets one name whichever form a heading uses. Words that are not
    part of a name (file-name fragments, sentences) give None."""
    known = known_committee(text)
    if known:
        return known
    def _after():
        after = _COMMITTEE_AFTER.search(text)
        if not after:
            return None
        lead = (after.group(1) or after.group(2)).strip(" ,-")
        lead = re.sub(r"\s+,", ",", lead)
        if (not lead or not lead[0].isupper() or _NOT_A_NAME.search(lead)
                or lead.lower() in ("policy", "strategic", "strategic policy")):
            return None
        return " ".join(f"{_tidy_case(lead)} Strategic Policy Committee".split())

    m = _COMMITTEE_NAME.search(text)
    if not m:
        return _after()
    lead, kind = m.group(1), m.group(2)
    lead = _COMMITTEE_LEAD.sub("", lead).strip(" ,-")
    lead = re.sub(r"^minutes\s+", "", lead, flags=re.I)
    if (not lead or not lead[0].isupper() or _NOT_A_NAME.search(lead)
            or lead.lower() in ("policy", "strategic", "strategic policy")):
        # "Strategic Policy" + "Committee" matches the name-before pattern
        # vacuously; the name may instead follow the committee words.
        return _after()
    if re.fullmatch(r"s\.?p\.?c|strategic\s+policy\s+committee", kind, re.I):
        kind = "Strategic Policy Committee"
    else:
        kind = "Committee"
    name = " ".join(re.sub(r"\s+,", ",", f"{_tidy_case(lead)} {kind}").split())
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
        if scope == COUNCIL:
            return {"scope": COUNCIL, "via": source, "municipal_district": None, "committee": None}
        result = {"scope": scope, "via": source, "municipal_district": None, "committee": None}
        texts = [text] + [t for s, t in sigs if s != source]
        if scope == MUNICIPAL_DISTRICT:
            scan = [t for _, t in sigs[:2]] + [" ".join((record.get("text") or "")[:DISTRICT_SCAN_CHARS].split())]
            result["municipal_district"] = district_name(record.get("public_body_id"), scan)
        else:
            result["committee"] = next(filter(None, map(committee_name, texts)), None)
        return result
    return {"scope": COUNCIL, "via": "default", "municipal_district": None, "committee": None}
