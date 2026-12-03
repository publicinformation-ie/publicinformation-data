"""Block-to-section cutting (design D7).

Pure functions: converter blocks and the detect_structure tree in, per-section
block lists out. Heading matching reuses detect_structure's normaliser.
"""
import json
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from steps.detect_structure.process import normalize_heading_text

CONFIG = json.loads((Path(__file__).parent / "config.json").read_text())
STEP_NAME = "assemble_html"
OVERVIEW = "overview"
FRONT_MATTER = "front-matter"
FRONT_MATTER_KEY = f"{FRONT_MATTER}/{FRONT_MATTER}"

HEADING_TYPES = frozenset({"sectionheader", "section_header", "title"})


def is_heading(block: dict) -> bool:
    """Converter-agnostic heading predicate (Marker SectionHeader, Docling
    section_header/title)."""
    return str(block.get("type", "")).replace("_", "").lower() in {
        t.replace("_", "") for t in HEADING_TYPES}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list = []

    def handle_data(self, data):
        self.parts.append(data)


def html_text(html: str) -> str:
    parser = _Text()
    parser.feed(html or "")
    parser.close()
    return " ".join("".join(parser.parts).split())


def _match_text(text: str) -> str:
    """Comparison key for a heading, with a printed column pipe read as a space.

    Some contents print headings as `1.1 | Introduction`, and the body prints
    the same pipe; the TOC entry's title drops it, so comparing the two needs
    the pipe treated as whitespace (`national-investment-framework-for-transport-in-ireland`)."""
    return normalize_heading_text(str(text).replace("|", " "))


def _titles(node: dict) -> set:
    title = str(node.get("title") or "")
    wanted = {_match_text(title)}
    if node.get("number"):
        wanted.add(_match_text(f"{node['number']} {title}"))
    wanted.discard("")
    return wanted


@dataclass
class CutResult:
    sections: dict = field(default_factory=dict)
    furniture_by_page: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)
    section_nodes: dict = field(default_factory=dict)
    heading_blocks: dict = field(default_factory=dict)   # key -> matched (dropped) heading block


def _chapter_node(node: dict, by_slug: dict) -> dict:
    current, seen = node, {node["slug"]}
    while current.get("parent") and current["parent"] in by_slug:
        current = by_slug[current["parent"]]
        if current["slug"] in seen:
            break
        seen.add(current["slug"])
    return current


def _top(block: dict) -> float:
    return float(block["bbox"][1])


def cut_blocks(blocks: list, tree, *, doc_slug: str = "",
               tolerance_pt: float = CONFIG["tolerance_pt"],
               window_pt: float = CONFIG["window_pt"],
               window_blocks: int = CONFIG["window_blocks"]) -> CutResult:
    """Cut `blocks` into sections along `tree` (a detect_structure output
    dict with `nodes`, or a bare node list).

    Section keys are `<chapter slug>/<section slug>` as in assemble_sections
    (a chapter's own preamble is `<chapter>/overview`). Blocks before the
    first boundary go to `front-matter/front-matter`, mirroring
    assemble_sections. Matched heading blocks are dropped; furniture is
    returned per page and kept out of every section.
    """
    nodes = list(tree.get("nodes") or []) if isinstance(tree, dict) else list(tree)
    by_slug = {n["slug"]: n for n in nodes}
    boundaries = sorted(nodes, key=lambda n: (n["start_page"], n["start_y"], n["level"]))
    result = CutResult()

    body = []
    for order, block in enumerate(blocks):
        if block.get("furniture"):
            result.furniture_by_page.setdefault(int(block["page"]), []).append(block)
        else:
            body.append((int(block["page"]), _top(block), order, block))
    body.sort(key=lambda item: item[:3])

    # Section key per boundary, de-duplicated as assemble_sections does.
    keys, claimed = [], set()
    for node in boundaries:
        chapter = _chapter_node(node, by_slug)
        slug = OVERVIEW if node is chapter else node["slug"]
        key = f"{chapter['slug']}/{slug}"
        n = 2
        while key in claimed:
            key = f"{chapter['slug']}/{slug}-{n}"
            n += 1
        claimed.add(key)
        keys.append(key)
        result.sections[key] = []
        result.section_nodes[key] = node

    # Cut index per boundary: the matched heading, else the positional start.
    dropped: set = set()
    cuts = []
    for node, key in zip(boundaries, keys):
        sp, sy = int(node["start_page"]), float(node["start_y"])
        pos = len(body)
        for i, (page, top, _, _) in enumerate(body):
            if (page, top + tolerance_pt) >= (sp, sy):
                pos = i
                break
        wanted = _titles(node)
        candidates = [i for i, (page, top, _, _) in enumerate(body)
                      if page == sp and abs(top - sy) <= window_pt]
        candidates += list(range(pos, min(pos + window_blocks, len(body))))
        match = None
        for i in sorted(set(candidates)):
            block = body[i][3]
            if (i not in dropped and is_heading(block)
                    and _match_text(html_text(block.get("html", ""))) in wanted):
                match = i
                break
        if match is None:
            cuts.append(pos)
            result.errors.append({
                "error_type": "BoundaryUnmatched",
                "error_message": f"No converter heading matches section "
                                f"{node['title']!r} near page {sp}; cut by position.",
                "context": {"doc_slug": doc_slug, "section": key,
                            "page": sp, "title": node["title"]}})
        else:
            dropped.add(match)
            cuts.append(match)
            result.heading_blocks[key] = body[match][3]

    result.sections.setdefault(FRONT_MATTER_KEY, [])
    for i, (_, _, _, block) in enumerate(body):
        if i in dropped:
            continue
        # Last boundary (document order) whose cut is at or before this
        # block; cuts need not be monotonic when a heading match sits after
        # a later node's positional cut.
        qualifying = [j for j, c in enumerate(cuts) if c <= i]
        key = keys[max(qualifying)] if qualifying else FRONT_MATTER_KEY
        result.sections[key].append(block)
    if not result.sections[FRONT_MATTER_KEY]:
        del result.sections[FRONT_MATTER_KEY]
    return result
