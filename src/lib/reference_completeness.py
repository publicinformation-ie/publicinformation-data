"""Find request references printed in a PDF that the extracted table lacks.

A warning, not proof: it only covers logs whose references share one regular
form, and cannot see a row that was merged into another one.
"""
import re
from collections import Counter

_DASHES = re.compile(r"[\u2010-\u2015\u2212]")


def _key(text) -> str:
    return re.sub(r"[^a-z0-9]", "", _DASHES.sub("-", str(text)).lower())


def missing_references(text: str, rows: list[list] | None) -> list[str]:
    """Return references that start a table cell in ``text`` but are in no cell of ``rows``."""
    cells = [re.sub(r"\s+", " ", _DASHES.sub("-", str(c))).strip()
             for row in rows or [] for c in row or [] if c]
    # The form most cells share once digits are masked, e.g. 'FOI-#-#'. It must hold a
    # letter: number-only forms such as '#.#' also match dates.
    shapes = Counter(
        re.sub(r"\d+", "#", re.sub(r"\s*-\s*", "-", c)) for c in cells
        if len(c) <= 30 and re.search(r"[A-Z]", c) and len(re.findall(r"\d+", c)) >= 2)
    shapes = Counter({s: n for s, n in shapes.items() if re.fullmatch(r"[A-Z/# -]+", s)})
    if not shapes:
        return []
    shape, count = shapes.most_common(1)[0]
    if count < 3:
        return []
    pattern = re.escape(shape).replace(r"\#", "#").replace("#", r"\d+").replace(r"\-", r"\s?-\s?")
    # A reference opens a line or follows a column gap; one inside a sentence is a mention.
    found = re.findall(rf"(?:^|\s{{2,}})({pattern})(?![\w/-])", _DASHES.sub("-", text), re.MULTILINE)
    present = _key(" ".join(cells))
    return list(dict.fromkeys(f.strip() for f in found if _key(f) not in present))
