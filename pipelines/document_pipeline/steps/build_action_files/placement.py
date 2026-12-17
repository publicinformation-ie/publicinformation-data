"""Chapter and section placement for an action row.

One rule, written once: `build_action_files` calls it for every row, and the
dataset reads the result from that step's output.

A row prints on one PDF page. The section that owns the row is the one bundle
section whose `source_pages` range holds that page. A page can end one chapter
and start the next, so several sections can hold it. Then the section whose
text contains the row's printed reference owns the row. If zero or several
sections still match, the slugs are null and the caller logs the error. The
rule never guesses.
"""
import re
from dataclasses import dataclass

NO_PAGE = "NoSourcePage"
NO_SECTION = "NoSectionForPage"
AMBIGUOUS_PAGE = "AmbiguousSectionForPage"
NOT_IN_TEXT = "ReferenceNotInSectionText"


@dataclass(frozen=True)
class Placement:
    chapter_slug: str | None
    section_slug: str | None
    error_type: str | None = None
    message: str | None = None

    @property
    def placed(self) -> bool:
        return self.chapter_slug is not None


def reference_pattern(reference: str) -> re.Pattern:
    """A pattern for one printed reference inside running text.

    Whitespace around a `/` is optional because a table cell can print
    `IN/26/ 1`. The reference must not run into a longer one: `TR/26/1` does
    not match inside `TR/26/10` or `TR/26/1/A`.
    """
    parts = [re.escape(part.strip()) for part in str(reference).split("/")]
    body = r"\s*/\s*".join(parts)
    return re.compile(rf"(?<![A-Za-z0-9/]){body}(?![A-Za-z0-9]|\s*/)")


def _holds(section: dict, page: int) -> bool:
    first, last = section["source_pages"]
    return first <= page <= last


def place_row(page, references, sections) -> Placement:
    """Place one row.

    `page` is the row's source page, `references` the printed forms of its
    reference (the canonical id first), `sections` a list of
    `{"chapter": slug, "section": slug, "source_pages": [first, last],
    "text": str}`. Returns a `Placement`; a null placement carries the reason.
    """
    if not page:
        return Placement(None, None, NO_PAGE, "the row has no source page")
    candidates = [s for s in sections if _holds(s, int(page))]
    if not candidates:
        return Placement(None, None, NO_SECTION,
                         f"no section holds page {page}")
    if len(candidates) == 1:
        only = candidates[0]
        return Placement(only["chapter"], only["section"])

    patterns = [reference_pattern(r) for r in references if r]
    matching = [s for s in candidates
                if any(p.search(s.get("text") or "") for p in patterns)]
    if len(matching) == 1:
        return Placement(matching[0]["chapter"], matching[0]["section"])
    names = ", ".join(f"{s['chapter']}/{s['section']}" for s in candidates)
    if not matching:
        return Placement(None, None, NOT_IN_TEXT,
                         f"page {page} is in {names}; none prints the reference")
    return Placement(None, None, AMBIGUOUS_PAGE,
                     f"page {page} is in {names}; more than one prints the reference")
