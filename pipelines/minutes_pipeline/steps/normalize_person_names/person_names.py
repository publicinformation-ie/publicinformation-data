#!/usr/bin/env python3
"""Person-name normalisation for motions: matching key, tidy display, registry lookup.

Pure functions only; the pipeline step lives in process.py next door."""
import re
import unicodedata

TITLE_TOKENS = {
    "councillor", "councillors", "councilor", "cllr", "cllrs", "clr",
    "comhairleoir", "priomh", "cathaoirleach", "leas", "mayor", "chair",
    "mr", "mrs", "ms", "dr", "senator", "td",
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
