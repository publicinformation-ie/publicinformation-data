#!/usr/bin/env python3
"""Person-name normalisation for motions: matching key, tidy display, registry lookup.

Pure functions only; the pipeline step lives in process.py next door."""
import re
import unicodedata

TITLE_TOKENS = {
    "councillor", "councillors", "councilor", "cllr", "cllrs", "clr",
    "comhairleoir", "priomh", "cathaoirleach", "chathaoirleach", "leas",
    "mayor", "chair", "chairperson", "chomhairleoir", "chomhairleora",
    "ardmheara", "ardmhara", "tardmheara", "tardmhara",
    "leaschathaoirleach", "leasardmheara",
    "deputy", "lord", "the",
    "mr", "mrs", "ms", "dr", "senator", "td",
    "an",  # Irish article in e.g. "An Cathaoirleach, Cllr. John Dolan"
}

_SURNAME_PREFIXES = {"o", "mc", "mac"}

# Classification of person strings that are NOT a single named person:
# multi-person lists/groups are kept verbatim or tidied only and never enter
# the registry or candidate generation; role-only values are kept verbatim.
_OFFICE_TOKENS = {
    "mayor", "chair", "chairperson", "cathaoirleach", "chathaoirleach",
    "ardmheara", "ardmhara", "tard", "tardmheara", "tardmhara",
    "leas", "leaschathaoirleach", "leasardmheara", "priomh", "lord",
    "director", "manager", "chief", "executive", "secretary", "treasurer",
    "officer", "engineer", "head", "president", "ceo", "staff", "planner",
    "solicitor", "accountant",
}
_ROLE_QUALIFIER_TOKENS = {
    "the", "an", "na", "of", "a", "lord", "leas", "deputy", "acting",
    "vice", "ardmheara", "ardmhara", "ard", "mheara", "chathaoirleach",
    "chomhairleoir", "chomhairleora", "priomh", "chairperson",
    "county", "city", "service", "services",
}
_ROLE_TOKENS = TITLE_TOKENS | _ROLE_QUALIFIER_TOKENS | _OFFICE_TOKENS
_GROUP_TOKENS = {
    "group", "groups", "party", "parties", "members", "member", "committee",
    "committees", "partnership", "alliance", "coalition", "elected",
    "fianna", "fail", "sinn", "fein", "fine", "gael", "democrats",
    "democratic", "workers", "solidarity", "independent", "independents",
    "slate", "profit", "before",
}
_PLURAL_TITLE_TOKENS = {"councillors", "cllrs"}
_MULTI_WORDS = {"and", "agus", "plus"}
_MULTI_PUNCT = re.compile(r"[,;&/+]")
_MULTI_WORD_RE = re.compile(r"\b(?:and|agus|plus)\b", re.IGNORECASE)


def _nfc(raw):
    return unicodedata.normalize("NFC", raw)


def _strip_accents(token):
    return "".join(
        c for c in unicodedata.normalize("NFKD", token)
        if not unicodedata.combining(c)
    )


def _plain_tokens(raw):
    """Lowercased, de-accented word tokens (NFC first), punctuation split.

    Hyphens/dashes are removed so spaced/hyphenated Irish role compounds
    ("tArd-Mhéara", "t-Árd Mhéara") classify with their solid forms."""
    s = _strip_accents(_nfc(raw).lower())
    s = re.sub(r"[-–—]", "", s)
    return re.findall(r"[^\W_]+", s, flags=re.UNICODE)


def _is_multi_person(raw):
    if _MULTI_PUNCT.search(raw) or _MULTI_WORD_RE.search(_nfc(raw)):
        return True
    return any(t in _MULTI_WORDS for t in _plain_tokens(raw))


def _is_role_only(raw):
    toks = _plain_tokens(raw)
    if not toks:
        return False
    if not all(t in _ROLE_TOKENS or len(t) == 1 for t in toks):
        return False
    return any(t in _OFFICE_TOKENS or (t in _ROLE_TOKENS and len(t) > 1) for t in toks)


def _is_group_only(raw):
    return any(t in _GROUP_TOKENS for t in _plain_tokens(raw))


def _has_plural_title(raw):
    return any(t in _PLURAL_TITLE_TOKENS for t in _plain_tokens(raw))


def is_single_person_value(raw) -> bool:
    """True when raw names exactly one person (not a multi-person list,
    role-only value, group/organisation string or plural-titled group)."""
    if not isinstance(raw, str) or not raw.strip():
        return False
    raw = _nfc(raw)
    if (_is_multi_person(raw) or _is_role_only(raw) or _is_group_only(raw)
            or _has_plural_title(raw)):
        return False
    return bool(person_key(raw)) and tidy_display(raw) is not None


def person_key(raw) -> str:
    """Matching key for a person string: titles and punctuation removed.

    Never published — used only to group variants of one name. Returns ""
    for None/empty/all-title input."""
    if not isinstance(raw, str) or not raw.strip():
        return ""
    tokens = re.findall(r"[^\W_]+", _nfc(raw).lower(), flags=re.UNICODE)
    # De-accent tokens longer than one letter; a one-letter initial keeps its
    # accent (Á. Smith vs A. Smith may be different people).
    tokens = [(_strip_accents(t) if len(t) > 1 else t) for t in tokens]
    tokens = [t for t in tokens if t not in TITLE_TOKENS]
    merged = []
    i = 0
    while i < len(tokens):
        if tokens[i] in _SURNAME_PREFIXES and i + 1 < len(tokens):
            merged.append(tokens[i] + tokens[i + 1])
            i += 2
        else:
            merged.append(tokens[i])
            i += 1
    return " ".join(merged)


_INITIAL_DOT = re.compile(r"(?<=\b[^\W\d_])\.(?=[^\W\d_])", flags=re.UNICODE)
_SINGLE_LETTER = re.compile(r"^[^\W\d_]$", flags=re.UNICODE)
# Only after a surname's O or D ("O' Connor"): other quotes hold a nickname.
# The lookahead skips a quote that is closed later: D 'Paddy' is an initial and a nickname.
_APOSTROPHE_SPACES = re.compile(
    r"\b([OoÓóDd])\s*([’'‘])\s*(?![^’'‘]*(?<!\b[OoÓóDd])[’'‘](?!\w))(?=\w)")


def _title_core(token):
    core = re.sub(r"^[^\w]+|[^\w]+$", "", token.lower(), flags=re.UNICODE)
    core = re.sub(r"[-–—]", "", core)
    return _strip_accents(core)


def tidy_display(raw):
    """Deterministic bare-name display: leading titles dropped, whitespace
    collapsed, spaces removed in O' and D' surnames, initials dotted.

    Titles are dropped only as a leading run (so "John Moran, Mayor of
    Limerick" keeps its recorded wording); the registry, keyed by
    person_key (which drops titles anywhere), supplies the display form
    for known people. Returns None for None/empty/all-title input."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    s = _APOSTROPHE_SPACES.sub(r"\1\2", _nfc(raw).strip())
    s = _INITIAL_DOT.sub(". ", s)
    tokens = s.split()
    while tokens and _title_core(tokens[0]) in TITLE_TOKENS:
        tokens.pop(0)
    tokens = [t + "." if _SINGLE_LETTER.match(t) else t for t in tokens]
    if not tokens:
        return None
    return " ".join(tokens)


def build_lookup(entries) -> dict:
    """{(slug, key): display} from registry entries, merged keys included.

    Raises ValueError on malformed entries or duplicate (slug, key)."""
    lookup = {}
    for entry in entries:
        slug = entry.get("public_body_slug")
        key = entry.get("key")
        display = entry.get("display")
        if not slug or not key or not display:
            raise ValueError(f"registry entry missing slug/key/display: {entry!r}")
        if not is_single_person_value(display):
            raise ValueError(f"registry display is not a single person: {entry!r}")
        for k in [key, *entry.get("merged_from", [])]:
            if not is_single_person_value(k):
                raise ValueError(f"registry key is not a single person: {entry!r}")
            slot = (slug, k)
            if slot in lookup and lookup[slot] != display:
                raise ValueError(f"conflicting registry entries for {slot}")
            lookup[slot] = display
    return lookup


def build_id_lookup(entries) -> dict:
    """{(slug, key): councillor_id} for entries carrying one, merged keys included.

    Raises ValueError on a prefix mismatch or conflicting IDs for one slot."""
    ids = {}
    for entry in entries:
        slug = entry.get("public_body_slug")
        key = entry.get("key")
        display = entry.get("display")
        if not slug or not key or not display:
            raise ValueError(f"registry entry missing slug/key/display: {entry!r}")
        if not is_single_person_value(display):
            raise ValueError(f"registry display is not a single person: {entry!r}")
        cid = entry.get("councillor_id")
        if cid is not None:
            if not isinstance(cid, str) or not cid.startswith(f"{slug}/") \
                    or len(cid) <= len(slug) + 1:
                raise ValueError(
                    f"registry councillor_id {cid!r} does not match "
                    f"public_body_slug {slug!r}: {entry!r}")
        for k in [key, *entry.get("merged_from", [])]:
            if not is_single_person_value(k):
                raise ValueError(f"registry key is not a single person: {entry!r}")
            if cid is None:
                continue
            slot = (slug, k)
            if slot in ids and ids[slot] != cid:
                raise ValueError(f"conflicting councillor_id values for {slot}")
            ids[slot] = cid
    # Second pass: a normalised record carries the entry's display, whose own
    # key can differ from the entry key (display_change). Alias it so a second
    # backfill pass keeps the ID. Never claims a key that any entry owns as
    # its key or a merged_from key, with or without an ID.
    owned = {(e["public_body_slug"], k)
             for e in entries for k in [e["key"], *e.get("merged_from", [])]}
    for entry in entries:
        cid = entry.get("councillor_id")
        if cid is None:
            continue
        slot = (entry["public_body_slug"], person_key(entry["display"]))
        if slot[1] and slot not in owned:
            ids.setdefault(slot, cid)
    return ids


def normalize_person(raw, body_slug, lookup):
    """The one display form for a person string in one body.

    Single-person strings: registry hit -> registered display, else the tidy
    fallback. Multi-person lists are tidied only, never merged into one
    person (and never looked up); role-only and group/organisation strings
    are kept whitespace-collapsed verbatim. None/empty -> None."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    raw = _nfc(raw)
    collapsed = " ".join(raw.split())
    if _is_role_only(raw) or _is_group_only(raw):
        return collapsed
    if _is_multi_person(raw):
        tidy = tidy_display(raw)
        return tidy if tidy is not None else collapsed
    if _has_plural_title(raw):
        return collapsed
    key = person_key(raw)
    if key:
        hit = lookup.get((body_slug, key))
        if hit is not None and is_single_person_value(hit):
            return hit
    tidy = tidy_display(raw)
    return tidy if tidy is not None else collapsed
