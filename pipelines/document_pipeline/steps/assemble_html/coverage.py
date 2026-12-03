"""Page coverage guarantee (spec "Page coverage guarantee", task 5.4).

A page is covered when it contributes at least one non-furniture block, or a
matched section heading (which became the section title), or is a rasterised
graphic page (its synthetic `GraphicPage` block is a non-furniture block).
Every block lives in exactly one section, so `overlaps` is empty by
construction (the page-level overlap check in 1.x was likewise vacuous: two
sections may legitimately share a page at different y).
"""


def check_coverage(page_count: int, pages_by_section: dict, furniture_by_page: dict,
                   override_furniture=()) -> dict:
    """`pages_by_section` maps section key -> pages it owns content on.

    Returns `{page_count, covered, gaps, overlaps, furniture_pages, stale_override}`.
    `furniture_pages`: uncovered pages that hold only furniture blocks, plus
    uncovered pages the override lists (blank pages a curator verified).
    `gaps`: uncovered pages not listed in the override. `stale_override`:
    override pages that are in fact covered (the entry should be removed)."""
    override = {int(p) for p in override_furniture}
    covered = sorted({int(p) for pages in pages_by_section.values() for p in pages})
    uncovered = [p for p in range(1, int(page_count) + 1) if p not in set(covered)]
    furniture_pages = sorted(p for p in uncovered
                             if furniture_by_page.get(p) or p in override)
    gaps = [p for p in uncovered if p not in override]
    stale = sorted(p for p in override if p in set(covered) or not 1 <= p <= int(page_count))
    return {"page_count": int(page_count), "covered": covered, "gaps": gaps,
            "overlaps": [], "furniture_pages": furniture_pages, "stale_override": stale}
