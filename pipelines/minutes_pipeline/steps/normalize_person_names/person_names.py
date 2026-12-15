#!/usr/bin/env python3
"""Person-name normalisation for motions: matching key, tidy display, registry lookup.

Pure functions only; the pipeline step lives in process.py next door."""
import re
import unicodedata

TITLE_TOKENS = {
    "councillor", "councillors", "councilor", "cllr", "cllrs", "clr",
    "comhairleoir", "priomh", "cathaoirleach", "leas", "mayor", "chair",
    "mr", "mrs", "ms", "dr", "senator", "td",
    "an",  # Irish article in e.g. "An Cathaoirleach, Cllr. John Dolan"
}

_SURNAME_PREFIXES = {"o", "mc", "mac"}


def _strip_accents(token):
    return "".join(
        c for c in unicodedata.normalize("NFKD", token)
        if not unicodedata.combining(c)
    )


def person_key(raw) -> str:
    """Matching key for a person string: titles and punctuation removed.

    Never published — used only to group variants of one name. Returns ""
    for None/empty/all-title input."""
    if not isinstance(raw, str) or not raw.strip():
        return ""
    tokens = re.findall(r"[^\W_]+", raw.lower(), flags=re.UNICODE)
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
_APOSTROPHE_SPACES = re.compile(r"\s*([’'‘])\s*")


def _title_core(token):
    core = re.sub(r"^[^\w]+|[^\w]+$", "", token.lower(), flags=re.UNICODE)
    return _strip_accents(core)


def tidy_display(raw):
    """Deterministic bare-name display: leading titles dropped, whitespace
    collapsed, spaces around apostrophes removed, initials dotted.

    Titles are dropped only as a leading run (so "John Moran, Mayor of
    Limerick" keeps its recorded wording); the registry, keyed by
    person_key (which drops titles anywhere), supplies the display form
    for known people. Returns None for None/empty/all-title input."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    s = _APOSTROPHE_SPACES.sub(r"\1", raw.strip())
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
        for k in [key, *entry.get("merged_from", [])]:
            slot = (slug, k)
            if slot in lookup and lookup[slot] != display:
                raise ValueError(f"conflicting registry entries for {slot}")
            lookup[slot] = display
    return lookup


def normalize_person(raw, body_slug, lookup):
    """The one display form for a person string in one body.

    Registry hit -> registered display; otherwise the tidy fallback.
    Comma lists are tidied only, never merged into one person. Role-only
    strings (all-title input, tidy -> None) pass through whitespace-collapsed
    rather than being deleted. None/empty -> None."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    if "," not in raw:
        hit = lookup.get((body_slug, person_key(raw)))
        if hit is not None:
            return hit
    tidy = tidy_display(raw)
    if tidy is None:
        return " ".join(raw.split())
    return tidy
