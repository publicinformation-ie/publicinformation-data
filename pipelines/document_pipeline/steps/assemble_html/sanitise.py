"""Section HTML sanitiser and renderer (spec: "Section HTML is a fixed,
sanitised subset"; design D7).

`sanitise_fragment` runs converter HTML through an `nh3` allowlist. `render_section`
turns a section's blocks into the final fragment: heading rank mapping,
`data-page` / `data-ocr` on every top-level element, bundle-relative images.

Output is built from a parsed tree and serialised with a fixed attribute order,
so it is deterministic and idempotent (sanitising twice equals once).
"""
import re
from collections.abc import Callable
from html import escape
from html.parser import HTMLParser

import nh3

from steps.assemble_html import repair as _repair
from steps.assemble_html.cut import escape_bogus_end_tags, html_text, is_heading

ALLOWED_TAGS = frozenset({
    "h2", "h3", "h4", "p", "ul", "ol", "li", "table", "caption", "thead", "tbody",
    "tr", "th", "td", "figure", "img", "figcaption", "details", "summary", "em",
    "strong", "sub", "sup", "br"})
# Double-escaped paired inline markup in text ("<sup>150</sup>" as literal text,
# from a converter's "&lt;sup&gt;"): repaired to real elements in _walk. Content
# must be tag-free, so legitimate literal text does not match.
_ESCAPED_INLINE_RE = re.compile(r"<(?P<tag>sup|sub|em|strong)>(?P<content>[^<]+)</(?P=tag)>")
# A paragraph unambiguously captioning the following table (design D4, as
# amended by the task 8.1 corpus audit): the table number is followed by a
# separator (-, ., :, en/em dash), by the end of the text, or by a short
# title (<= 25 words) whose first word is not a prose opener — so prose
# ("Table 3 below sets out…", "Table 3 shows…") never binds, while genuine
# space-separated captions ("Table 1 Delivery by Department…", 52 in the
# 3.0.0 corpus) still do.
_CAPTION_PREFIX_RE = re.compile(r"^\s*Table\s+\d+(?:\.\d+)*")
_CAPTION_SEPARATORS = "-.:–—"
_CAPTION_PROSE_OPENERS = frozenset({
    "below", "above", "shows", "show", "lists", "list", "sets", "set",
    "describes", "describe", "outlines", "outline", "presents", "present",
    "summarises", "summarizes", "summarise", "summarize", "gives", "give",
    "contains", "contain", "provides", "provide", "refers", "refer",
    "indicates", "indicate", "illustrates", "illustrate"})


def _binds_as_caption(text: str) -> bool:
    m = _CAPTION_PREFIX_RE.match(text)
    if not m:
        return False
    rest = text[m.end():]
    if not rest.strip():
        return True
    if rest.lstrip()[:1] in _CAPTION_SEPARATORS:
        return True
    if not rest[:1].isspace():
        return False  # number glued to a word ("Table 3.1Actions…")
    if len(text.split()) > 25:
        return False
    first = rest.strip().split()[0].strip(".,:;()").lower()
    return first not in _CAPTION_PROSE_OPENERS
# Split escaped marker (design D1, follow-up): the converter split the escaped
# sequence across an element boundary, leaving e.g. <sup>&amp;</sup>lt;sup&gt;9
# &lt;/sup&gt;. Parsed, that is a stray <sup> holding "&" followed by a text node
# starting "lt;sup>9</sup>…". The tail pattern matches that text node.
_SPLIT_TAIL_RE = re.compile(
    r"^lt;(?P<tag>sup|sub|em|strong)>(?P<content>[^<]+)</(?P=tag)>")
# Alt text cannot carry markup: escaped allowlist inline tags in alt text are
# unwrapped to their plain content (design D1 follow-up; CAP2024/EMRA class).
_ALT_SPLIT_RE = re.compile(r"&lt;(sup|sub|em|strong)>([^<]+)</\1>")
_ALT_ESCAPED_RE = re.compile(r"<(sup|sub|em|strong)>([^<]+)</\1>")
INLINE_TAGS = frozenset({"em", "strong", "sub", "sup", "br"})
VOID_TAGS = frozenset({"br", "img"})
# Elements that may stand at the top level of a section and carry data-page/data-ocr.
BLOCK_TAGS = frozenset({"h2", "h3", "h4", "p", "ul", "ol", "table", "figure", "details"})
# Containers whose whitespace-only text children are layout noise.
CONTAINER_TAGS = frozenset({"ul", "ol", "table", "thead", "tbody", "tr", "figure", "details"})
# Converter tags nh3 must see so we can map them ourselves before dropping the rest.
_PRE_TAGS = ALLOWED_TAGS | {"b", "i", "h1", "h5", "h6"}
_ATTR_ORDER = ("colspan", "rowspan", "scope", "src", "alt", "data-page", "data-ocr")
_NH3_ATTRIBUTES = {
    **{t: {"data-page", "data-ocr"} for t in BLOCK_TAGS | {"h1", "h5", "h6"}},
    "th": {"colspan", "rowspan", "scope"},
    "td": {"colspan", "rowspan", "scope"},
    "tr": {"data-page"},
    "img": {"src", "alt"},
}


def _attribute_filter(tag: str, attr: str, value: str) -> str | None:
    if attr in ("colspan", "rowspan", "data-page"):
        return value if value.isdigit() else None
    if attr == "data-ocr":
        return "true" if value == "true" else None
    if attr == "src":
        return value if _relative_src(value) else None
    return value


def _relative_src(src: str) -> bool:
    """True for a plain relative path: no scheme, no host, no leading slash or `..`."""
    s = src.strip()
    if not s or s.startswith(("/", "\\")) or ".." in s.split("/"):
        return False
    head = s.split("/", 1)[0]
    return ":" not in head and "?" not in s and "#" not in s


class Node:
    def __init__(self, tag: str | None, attrs: dict | None = None, text: str = ""):
        self.tag = tag            # None for a text node
        self.attrs: dict = attrs or {}
        self.text = text
        self.children: list["Node"] = []

    def serialise(self) -> str:
        if self.tag is None:
            return escape(self.text, quote=False)
        attrs = "".join(
            f' {k}="{escape(str(self.attrs[k]), quote=True)}"'
            for k in _ATTR_ORDER if k in self.attrs)
        if self.tag in VOID_TAGS:
            return f"<{self.tag}{attrs}>"
        inner = "".join(c.serialise() for c in self.children)
        return f"<{self.tag}{attrs}>{inner}</{self.tag}>"


class _Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: v or "" for k, v in attrs})
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        node = Node(tag, {k: v or "" for k, v in attrs})
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(Node(None, text=data))


def _parse(html: str) -> Node:
    builder = _Builder()
    builder.feed(html)
    builder.close()
    return builder.root


def _nh3(html: str) -> str:
    return nh3.clean(
        escape_bogus_end_tags(html or ""),
        tags=set(_PRE_TAGS),
        attributes={k: set(v) for k, v in _NH3_ATTRIBUTES.items()},
        attribute_filter=_attribute_filter,
        url_schemes=set(),
        link_rel=None,
        strip_comments=True,
        clean_content_tags={"script", "style"},
    )


def _repair_text(text: str) -> tuple[list[Node], int]:
    """Split text into nodes, turning paired escaped inline tags into elements."""
    out: list[Node] = []
    pos = count = 0
    for m in _ESCAPED_INLINE_RE.finditer(text):
        if not m.group("content").strip():
            continue
        if m.start() > pos:
            out.append(Node(None, text=text[pos:m.start()]))
        el = Node(m.group("tag"))
        el.children.append(Node(None, text=m.group("content")))
        out.append(el)
        pos = m.end()
        count += 1
    if not count:
        return [Node(None, text=text)], 0
    if pos < len(text):
        out.append(Node(None, text=text[pos:]))
    return out, count


def _plain_alt(text: str) -> str:
    """Alt text carries no markup: unwrap escaped (or split-escaped) allowlist
    inline tags to their plain content, e.g. ``<sup>112</sup>`` -> ``112``."""
    text = _ALT_SPLIT_RE.sub(lambda m: m.group(2), text)
    return _ALT_ESCAPED_RE.sub(lambda m: m.group(2), text)


def _merge_split_repairs(kept: list[Node], repairs: list | None) -> list[Node]:
    """Repair split escaped inline markup across sibling boundaries: a stray
    inline element holding only ``&`` (the first half of ``&lt;``) immediately
    followed by a text node starting ``lt;<tag>>…</tag>`` (the rest) becomes
    one real element holding the tail's content. Anything else is untouched."""
    out: list[Node] = []
    i = 0
    while i < len(kept):
        child = kept[i]
        nxt = kept[i + 1] if i + 1 < len(kept) else None
        if (child.tag in ("sup", "sub", "em", "strong") and nxt is not None
                and nxt.tag is None and _node_text(child).strip() == "&"):
            m = _SPLIT_TAIL_RE.match(nxt.text)
            if m and m.group("tag") == child.tag and m.group("content").strip():
                el = Node(child.tag)
                el.children.append(Node(None, text=m.group("content")))
                out.append(el)
                if repairs is not None:
                    repairs[0] += 1
                rest = nxt.text[m.end():]
                if rest:
                    if repairs is not None:
                        nodes, n = _repair_text(rest)
                        repairs[0] += n
                        out.extend(nodes)
                    else:
                        out.append(Node(None, text=rest))
                i += 2
                continue
        out.append(child)
        i += 1
    return out


# Text made only of these characters (plus whitespace) counts as no text:
# zero-width space and byte-order mark artefacts from the converter.
_INVISIBLE_TEXT = dict.fromkeys(map(ord, "\u200b\ufeff"))


def _text_is_empty(text: str) -> bool:
    return not text.translate(_INVISIBLE_TEXT).strip()


# Recursive empty-artefact kinds counted during the walk (design D3).
_EMPTY_KINDS = ("empty_paragraph", "empty_list_item", "empty_list", "empty_figure",
                "empty_table_row", "cell_span_trimmed", "footnote_marker_restored",
                "footnote_marker_skipped", "hyphen_restored", "continuation_row_merged",
                "key_id_normalised", "prose_id_normalised", "heading_renumbered",
                "status_glyph_replaced", "unmapped_status_glyph", "kpi_cell_ambiguous")


def _has_content(node: Node) -> bool:
    """Text (zero-width aware) or an image anywhere below `node`."""
    return _has_img(node) or not _text_is_empty(_node_text(node))


def _has_live_list_item(node: Node) -> bool:
    if node.tag == "li":
        return _has_content(node)
    return any(_has_live_list_item(c) for c in node.children)


def _empty_kind(child: Node) -> str | None:
    """The recursive-empty kind `child` qualifies for, or None (design D3)."""
    if child.tag == "p" and not _has_content(child):
        return "empty_paragraph"
    if child.tag == "li" and not _has_content(child):
        return "empty_list_item"
    if child.tag in ("ul", "ol") and not _has_live_list_item(child):
        return "empty_list"
    if child.tag == "figure" and not _has_content(child):
        return "empty_figure"
    return None


_MERGE_TAGS = ("em", "strong", "sub", "sup")


def _is_blank(node: Node) -> bool:
    return node.tag is None and not node.text.strip()


def _merge_inline(children: list, counter: list | None) -> list:
    """Drop empty inline elements and merge adjacent same-type inline siblings
    separated only by whitespace (design D6; spec "Split and empty inline
    markup is merged"). Text is unchanged; idempotent. Counts each event in
    `counter[1]`."""
    def bump():
        if counter is not None:
            counter[1] += 1

    kept: list = []
    for c in children:
        if c.tag in _MERGE_TAGS and not _has_img(c) and not _node_text(c):
            bump()          # no text at all: dropped
            continue
        if c.tag in _MERGE_TAGS and not _has_img(c) and not c.attrs \
                and not _node_text(c).strip() and _node_text(c):
            bump()          # whitespace-only: keep the space, lose the element
            kept.append(Node(None, text=_node_text(c)))
            continue
        kept.append(c)
    out: list = []
    for c in kept:
        if c.tag in _MERGE_TAGS and not c.attrs:
            j = len(out)
            while j > 0 and _is_blank(out[j - 1]):
                j -= 1
            if j > 0 and out[j - 1].tag == c.tag and not out[j - 1].attrs:
                prev = out[j - 1]
                prev.children.extend(n for n in out[j:])
                prev.children.extend(c.children)
                del out[j:]
                bump()
                continue
        out.append(c)
    return out


def _unwrap_heading_strong(heading: Node, counter: list | None) -> None:
    """A `strong` wrapping the whole text of a heading is removed."""
    heading.children = _merge_inline(heading.children, counter)
    live = [c for c in heading.children if not _is_blank(c)]
    if len(live) == 1 and live[0].tag == "strong":
        heading.children = live[0].children
        if counter is not None:
            counter[1] += 1


def _row_width(row: Node) -> int:
    return sum(int(c.attrs.get("colspan", "1") or 1)
               for c in row.children if c.tag in ("td", "th"))


def _trim_spans(table: Node, empties: dict | None) -> None:
    """A cell whose `colspan` pushes its row past the table's first-row width
    loses the excess span (design: overhanging cells). Tables with `rowspan`
    are left alone: row widths there depend on cells in earlier rows."""
    rows = [r for r in _iter_rows(table)]
    if not rows or any(c.attrs.get("rowspan", "1") != "1"
                       for r in rows for c in r.children):
        return
    width = _row_width(rows[0])
    for row in rows[1:]:
        over = _row_width(row) - width
        if over <= 0:
            continue
        for cell in reversed([c for c in row.children if c.tag in ("td", "th")]):
            span = int(cell.attrs.get("colspan", "1") or 1)
            if span > 1 and over > 0:
                cut = min(span - 1, over)
                new = span - cut
                if new == 1:
                    cell.attrs.pop("colspan", None)
                else:
                    cell.attrs["colspan"] = str(new)
                over -= cut
                if empties is not None:
                    empties["cell_span_trimmed"] = empties.get("cell_span_trimmed", 0) + 1


def _drop_empty_rows(table: Node, empties: dict | None) -> None:
    """Drop all-empty `tr`s, but only from a table that has other content (a
    table with no cell text is dropped whole as `empty_table`), and never in a
    table using `rowspan`."""
    rows = list(_iter_rows(table))
    if any(c.attrs.get("rowspan", "1") != "1" for r in rows for c in r.children):
        return
    empty = [r for r in rows if not _has_content(r)]
    if not empty or len(empty) == len(rows):
        return
    ids = {id(r) for r in empty}
    for container in [table] + [c for c in table.children if c.tag in ("thead", "tbody", "tfoot")]:
        container.children = [c for c in container.children if id(c) not in ids]
    if empties is not None:
        empties["empty_table_row"] = empties.get("empty_table_row", 0) + len(empty)


def _iter_rows(node: Node):
    for c in node.children:
        if c.tag == "tr":
            yield c
        elif c.tag in ("thead", "tbody", "tfoot"):
            yield from _iter_rows(c)


def _walk(node: Node, *, keep_images: bool, repairs: list | None = None,
          empties: dict | None = None, flags: dict | None = None) -> None:
    """In place: b/i to strong/em, drop src-less or disallowed images, drop
    layout whitespace in containers, repair double-escaped inline markup,
    and drop empty artefacts (p/li/ul/ol/figure) at any depth."""
    kept: list[Node] = []
    for child in node.children:
        if child.tag == "img" and (not keep_images or not child.attrs.get("src")):
            continue
        if child.tag == "b":
            child.tag = "strong"
        elif child.tag == "i":
            child.tag = "em"
        if child.tag == "img" and child.attrs.get("alt"):
            child.attrs["alt"] = _plain_alt(child.attrs["alt"])
        if (child.tag is None and not child.text.strip()
                and (node.tag in CONTAINER_TAGS or node.tag == "root")):
            continue
        _walk(child, keep_images=keep_images, repairs=repairs, empties=empties,
              flags=flags)
        if child.tag is None and repairs is not None:
            nodes, n = _repair_text(child.text)
            if n:
                repairs[0] += n
                kept.extend(nodes)
                continue
        kind = _empty_kind(child)
        if kind is not None:
            if empties is not None:
                empties[kind] = empties.get(kind, 0) + 1
            continue
        kept.append(child)
    node.children = _merge_split_repairs(kept, repairs)
    if node.tag not in ("table", "thead", "tbody", "tr", "ul", "ol", "root", "figure", "details"):
        if _repair.flag_on(flags, "inline_merge"):
            node.children = _merge_inline(node.children, repairs)
    elif node.tag == "table":
        if _repair.flag_on(flags, "empty_rows"):
            _drop_empty_rows(node, empties)
        if _repair.flag_on(flags, "colspan_trim"):
            _trim_spans(node, empties)


def _flatten_inline(node: Node) -> list[Node]:
    """Children reduced to inline content: block wrappers (including headings
    and paragraphs) are unwrapped, separated by a space."""
    out: list[Node] = []
    for child in node.children:
        if child.tag is None:
            out.append(child)
        elif child.tag in INLINE_TAGS:
            clone = Node(child.tag, dict(child.attrs))
            clone.children = _flatten_inline(child)
            out.append(clone)
        elif child.tag == "img":
            continue
        else:
            if out:
                out.append(Node(None, text=" "))
            out.extend(_flatten_inline(child))
    return out


def _heading_tag_default(n: str) -> str:
    return "h2" if n <= "2" else "h3" if n == "3" else "h4"


def _rewrite_headings(node: Node, mapper: Callable[[Node], Node | None]) -> None:
    out: list[Node] = []
    for child in node.children:
        if child.tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            replaced = mapper(child)
            if replaced is not None:
                out.append(replaced)
            continue
        _rewrite_headings(child, mapper)
        out.append(child)
    node.children = out


def _default_heading(child: Node) -> Node | None:
    tag = child.tag or ""
    node = Node(_heading_tag_default(tag[1:]), dict(child.attrs))
    node.children = _flatten_inline(child)
    return node


def _demote_heading(child: Node) -> Node | None:
    """A heading element inside a non-heading block becomes bold text."""
    strong = Node("strong")
    strong.children = _flatten_inline(child)
    para = Node("p", {k: v for k, v in child.attrs.items() if k in ("data-page", "data-ocr")})
    para.children = [strong]
    return para


def _clean_tree(html: str, *, keep_images: bool = True,
                repairs: list | None = None, empties: dict | None = None,
                flags: dict | None = None) -> Node:
    root = _parse(_nh3(html))
    _walk(root, keep_images=keep_images, repairs=repairs, empties=empties, flags=flags)
    return root


def _cell_text_is_empty(node: Node) -> bool:
    """True when no `th`/`td` descendant carries text (caption text judged
    separately: a caption alone never saves a cell-less table, design D3)."""
    if node.tag in ("th", "td"):
        return _text_is_empty(_node_text(node))
    return all(_cell_text_is_empty(c) for c in node.children)


def _node_text(node: Node) -> str:
    if node.tag is None:
        return node.text
    return "".join(_node_text(c) for c in node.children)


def _has_img(node: Node) -> bool:
    return node.tag == "img" or any(_has_img(c) for c in node.children)


def sanitise_fragment(html: str) -> str:
    """Reduce converter HTML to the spec subset, keeping text.

    Disallowed elements are unwrapped (text kept); `script`/`style` are removed
    with their content. `b`/`i` become `strong`/`em`. `h1`/`h2` become `h2`,
    `h3` stays, `h4`-`h6` become `h4` (section-level rank mapping lives in
    `render_section`). An `img` without a bundle-relative `src` is dropped."""
    root = _clean_tree(html, repairs=[0, 0])
    _rewrite_headings(root, _default_heading)
    return "".join(c.serialise() for c in root.children)


def _top_level(root: Node) -> list[Node]:
    """Top-level elements, with bare text and inline runs wrapped in `<p>`."""
    out: list[Node] = []
    run: list[Node] = []

    def flush():
        if run and "".join(n.serialise() for n in run).strip():
            para = Node("p")
            para.children = list(run)
            out.append(para)
        run.clear()

    for child in root.children:
        if child.tag is None or child.tag in INLINE_TAGS:
            run.append(child)
        elif child.tag in BLOCK_TAGS:
            flush()
            out.append(child)
        else:
            # li/tr/... stranded at the top level: wrap in a paragraph of its text.
            run.extend(_flatten_inline(child))
    flush()
    return out


def _stamp(node: Node, block: dict) -> Node:
    node.attrs.pop("data-page", None)
    node.attrs.pop("data-ocr", None)
    node.attrs["data-page"] = str(block["page"])
    if block.get("ocr"):
        node.attrs["data-ocr"] = "true"
    if node.tag == "table":      # a row's own page is kept only where it differs
        for row in _iter_rows(node):
            if row.attrs.get("data-page") == node.attrs["data-page"]:
                del row.attrs["data-page"]
    return node


def heading_tags(blocks: list) -> tuple[dict, str]:
    """Map the distinct converter levels among this section's headings, ascending,
    to h2, h3, h4 (deeper ranks stay h4). Returns (level -> tag, tag for a heading
    whose level is None: the deepest present level's tag, or h4 if none)."""
    levels = sorted({b["level"] for b in blocks
                     if b.get("level") is not None and not b.get("furniture") and is_heading(b)})
    mapping = {lv: f"h{min(2 + i, 4)}" for i, lv in enumerate(levels)}
    return mapping, (mapping[levels[-1]] if levels else "h4")


_HEADING_NUMBER_RE = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2})*)\.?\s")


def numbered_heading_tags(blocks: list, mapping: dict, fallback: str) -> dict:
    """`{id(block): tag}` for the section's headings when any is numbered (D7).

    A numbered heading's depth (`4.2.1` is 3) relative to the shallowest
    numbered heading in the section gives its rank (h2, h3, h4; deeper stays
    h4), whatever level the converter reported. An unnumbered heading keeps its
    converter-level tag but sits at most one rank below the last numbered
    heading, so the outline never skips a level. Printed gaps are kept; nothing
    is invented. No numbered heading: an empty dict (rank-order mapping)."""
    heads = [b for b in blocks if not b.get("furniture") and is_heading(b)]
    depth = {}
    for b in heads:
        m = _HEADING_NUMBER_RE.match(html_text(b.get("html") or ""))
        if m:
            depth[id(b)] = m.group(1).count(".") + 1
    if not depth:
        return {}
    base = min(depth.values())
    out: dict = {}
    last_rank = None
    for b in heads:
        if id(b) in depth:
            rank = min(2 + depth[id(b)] - base, 4)
            last_rank = rank
        else:
            rank = int(mapping.get(b.get("level"), fallback)[1:])
            if last_rank is not None:
                rank = min(rank, last_rank + 1, 4)
        out[id(b)] = f"h{rank}"
    return out


def render_section(blocks: list, *,
                   asset_src: Callable[[dict, str], str | None],
                   on_cleanup: Callable[[str, int, int], None] | None = None,
                   repair: "_repair.RepairContext | None" = None,
                   flags: dict | None = None) -> str:
    """Render a section's blocks to its final HTML fragment.

    Furniture blocks are skipped. Every top-level element carries `data-page`
    (1-based) and, for machine-read blocks, `data-ocr="true"`. Image blocks
    become `<figure><img src=...></figure>`, with `asset_src(block, path)`
    supplying the bundle-relative `src` (None skips that image). Images in
    other blocks' html are dropped: assets come only from `block["images"]`.

    Semantic cleanup (design D4), each reported via
    `on_cleanup(kind, page, count)` when given: top-level paragraphs with no
    text and tables with no cell text are dropped (`empty_paragraph` /
    `empty_table`); double-escaped paired inline markup is repaired
    (`escaped_markup_repair`); a same-page paragraph beginning with
    `Table <number>` immediately before a table binds as its `<caption>`
    (`caption_bound`). Nothing else is rewritten.

    Follow-up (designs D1/D3/D4): emptiness is zero-width/BOM-aware and
    recursive — empty `p`/`li`/`ul`/`ol`/`figure` nodes are dropped in the
    tree walk at any depth (`empty_list_item` / `empty_list` /
    `empty_figure` kinds, plus nested `empty_paragraph`); a table is empty
    when its *cells* carry no text (caption text does not save it, and the
    drop happens before caption binding so a bound caption only ever lands
    on a live table); caption binding requires a separator after the table
    number, or a short title whose first word is not a prose opener; split
    escaped inline markup is repaired across siblings."""
    def emit(kind: str, block: dict, count: int = 1) -> None:
        if on_cleanup is not None:
            on_cleanup(kind, int(block["page"]), count)

    if flags is None and repair is not None:
        flags = repair.flags
    mapping, fallback = heading_tags(blocks)
    numbered = (numbered_heading_tags(blocks, mapping, fallback)
                if _repair.flag_on(flags, "heading_numbering") else {})
    staged: list[tuple[Node, dict]] = []
    for block in blocks:
        if block.get("furniture"):
            continue
        repairs = [0, 0]
        empties: dict = {}
        nodes = _render_block(block, mapping, fallback, asset_src, repairs, empties,
                              repair=repair, flags=flags, numbered=numbered)
        if id(block) in numbered and numbered[id(block)] != mapping.get(
                block.get("level"), fallback):
            empties["heading_renumbered"] = empties.get("heading_renumbered", 0) + 1
        if repairs[0]:
            emit("escaped_markup_repair", block, repairs[0])
        if repairs[1]:
            emit("inline_merge", block, repairs[1])
        for kind in _EMPTY_KINDS:
            if empties.get(kind):
                emit(kind, block, empties[kind])
        for node in nodes:
            if node.tag == "p" and _text_is_empty(_node_text(node)) and not _has_img(node):
                emit("empty_paragraph", block)
                continue
            if node.tag == "table" and _cell_text_is_empty(node):
                emit("empty_table", block)
                continue
            staged.append((node, block))
    # Caption binding: paragraph immediately before its table, same page.
    bound: list[tuple[Node, dict]] = []
    i = 0
    while i < len(staged):
        node, block = staged[i]
        nxt = staged[i + 1] if i + 1 < len(staged) else None
        if (node.tag == "p" and nxt is not None and nxt[0].tag == "table"
                and int(nxt[1]["page"]) == int(block["page"])
                and _binds_as_caption(_node_text(node))
                and not any(c.tag == "caption" for c in nxt[0].children)):
            caption = Node("caption")
            caption.children = node.children
            nxt[0].children.insert(0, caption)
            emit("caption_bound", block)
            bound.append(nxt)
            i += 2
            continue
        bound.append((node, block))
        i += 1
    return "\n".join(_stamp(n, b).serialise() for n, b in bound)


def _graphic_figure(block: dict) -> Node:
    """`figure[data-page] > img, details > summary + p..., figcaption` for a
    rasterised page (synthetic `GraphicPage` block, see assets.py)."""
    caption = str(block.get("caption") or "").strip()
    figure = Node("figure")
    figure.children.append(Node("img", {"src": f"assets/{block['asset_id']}.webp",
                                        "alt": caption}))
    # Child order below is img, details, figcaption: a <figcaption> must be
    # the first or last child of <figure> (html-validate
    # element-permitted-order, found by the corpus validation gate).
    lines = [ln.strip() for ln in str(block.get("long_description") or "").splitlines()]
    lines = [ln for ln in lines if ln]
    if lines:
        details = Node("details")
        summary = Node("summary")
        summary.children.append(Node(None, text="Text on this page"))
        details.children.append(summary)
        for line in lines:
            para = Node("p")
            para.children.append(Node(None, text=line))
            details.children.append(para)
        figure.children.append(details)
    if caption:
        cap = Node("figcaption")
        cap.children.append(Node(None, text=caption))
        figure.children.append(cap)
    return figure


def _render_block(block, mapping, fallback, asset_src, repairs=None, empties=None,
                  repair=None, flags=None, numbered=None) -> list[Node]:
    if block.get("type") == "GraphicPage":
        return [_graphic_figure(block)]
    html = block.get("html") or ""
    if block.get("images"):
        alt = (_plain_alt(block["alt_override"]) if "alt_override" in block
               else _plain_alt(html_text(html)))
        figure = Node("figure")
        for path in block["images"]:
            src = asset_src(block, path)
            if src and _relative_src(src):
                figure.children.append(Node("img", {"src": src, "alt": alt}))
        return [figure] if figure.children else []
    root = _clean_tree(html, keep_images=False, repairs=repairs, empties=empties, flags=flags)
    if repair is not None:
        _apply_repairs(root, int(block["page"]), repair, empties if empties is not None else {})
    if is_heading(block):
        tag = (numbered or {}).get(id(block)) or mapping.get(block.get("level"), fallback)
        heading = Node(tag)
        heading.children = _flatten_inline(root)
        if _repair.flag_on(flags, "inline_merge"):
            _unwrap_heading_strong(heading, repairs)
        return [heading] if heading.serialise() != f"<{tag}></{tag}>" and html_text(
            heading.serialise()) else []
    _rewrite_headings(root, _demote_heading)
    return _top_level(root)


# --- text-layer repairs (design D2, D3, D6) ---

_WS_SPLIT = re.compile(r"(\s+)")


def _bump(counts: dict, kind: str, n: int = 1) -> None:
    counts[kind] = counts.get(kind, 0) + n


_KPI_AMBIGUOUS = re.compile(r"^\d{1,3}(?:,\d{3})+\d$")
_GLYPH_ONLY = re.compile(r"^[^\w\s]+(?:\s+[^\w\s]+)*$")


def _repair_text_node(node: Node, page: int, ctx, counts: dict, *,
                      in_table: bool) -> list[Node]:
    """Footnote markers (wrapped in `<sup>`), restored hyphens and, outside
    tables, spaced action IDs, for one text node."""
    glyphs = getattr(ctx, "status_glyphs", None)
    if glyphs:
        whole = node.text.strip()
        if in_table and whole in glyphs:
            _bump(counts, "status_glyph_replaced")
            return [Node(None, text=f"[{glyphs[whole]}]")]
        if in_table and whole and _GLYPH_ONLY.match(whole):
            tokens = whole.split()
            if tokens and all(t in glyphs for t in tokens):
                _bump(counts, "status_glyph_replaced", len(tokens))
                return [Node(None, text=" ".join(f"[{glyphs[t]}]" for t in tokens))]
            _bump(counts, "unmapped_status_glyph")
            return [node]
        if not in_table:
            text = node.text
            for glyph, word in glyphs.items():
                text, n = re.subn(rf"(?<!\S){re.escape(glyph)}(?!\S)", f"[{word}]", text)
                if n:
                    _bump(counts, "status_glyph_replaced", n)
            node = Node(None, text=text) if text != node.text else node
    pieces: list[Node] = [node]
    if ctx.on("footnote_markers"):
        text_of_page = ctx.page_text.get(page, "")
        for token, digits in ctx.markers.get(page, []):
            fused = token + digits
            rx = re.compile(re.escape(fused) + r"(?!\d)")
            hits = [m for n_ in pieces if n_.tag is None for m in rx.finditer(n_.text)]
            if not hits:
                continue
            if len(rx.findall(text_of_page)) != 1:
                _bump(counts, "footnote_marker_skipped")
                continue
            out: list[Node] = []
            for n_ in pieces:
                m = rx.search(n_.text) if n_.tag is None else None
                if not m:
                    out.append(n_)
                    continue
                cut = m.start() + len(token)
                out.append(Node(None, text=n_.text[:cut]))
                sup = Node("sup")
                sup.children.append(Node(None, text=digits))
                out.append(sup)
                if m.end() < len(n_.text):
                    out.append(Node(None, text=n_.text[m.end():]))
                _bump(counts, "footnote_marker_restored")
            pieces = out
    result: list[Node] = []
    for n_ in pieces:
        if n_.tag is not None:
            result.append(n_)
            continue
        text = n_.text
        if ctx.on("hyphens"):
            parts = _WS_SPLIT.split(text)
            for i, part in enumerate(parts):
                if part and not part.isspace():
                    fixed = ctx.hyphens.restore(page, part)
                    if fixed is not None and fixed != part:
                        parts[i] = fixed
                        _bump(counts, "hyphen_restored")
            text = "".join(parts)
        if ctx.on("key_ids") and not in_table:
            text, n = _repair.normalise_action_ids(text)
            if n:
                _bump(counts, "prose_id_normalised", n)
        result.append(Node(None, text=text))
    return result


def _cells(row: Node) -> list[Node]:
    return [c for c in row.children if c.tag in ("td", "th")]


def _repair_table(table: Node, page: int, ctx, counts: dict) -> None:
    rows = list(_iter_rows(table))
    if not rows:
        return
    for r in rows:
        for c in _cells(r):
            # A thousands-grouped number with one extra trailing digit ("280,0006")
            # is a number with a fused footnote marker or a garble. The text layer
            # did not settle it as a marker, so leave it and say so.
            if (_KPI_AMBIGUOUS.match(_node_text(c).strip())
                    and not any(x.tag == "sup" for x in c.children)):
                _bump(counts, "kpi_cell_ambiguous")
    body = [r for r in rows
            if not (r.children and all(c.tag == "th" for c in _cells(r)) and _cells(r))]
    first = [_node_text(_cells(r)[0]) if _cells(r) else "" for r in body]
    first = [_repair.normalise_action_ids(t)[0] for t in first]
    if not _repair.is_keyed(first):
        return
    if ctx.on("key_ids"):
        for r in body:
            cells = _cells(r)
            if not cells:
                continue
            for n_ in _all_text(cells[0]):
                fixed, n = _repair.normalise_action_ids(n_.text)
                if n:
                    n_.text = fixed
                    _bump(counts, "key_id_normalised", n)
    if not ctx.on("continuation_rows"):
        return
    kept: list[Node] = []
    for r in rows:
        cells = _cells(r)
        rpage = int(r.attrs["data-page"]) if r.attrs.get("data-page", "").isdigit() else page
        prev = kept[-1] if kept else None
        if (prev is not None and r in body and cells and not _node_text(cells[0]).strip()
                and any(_node_text(c).strip() for c in cells[1:])
                and len(cells) == len(_cells(prev)) and prev in body):
            ppage = (int(prev.attrs["data-page"])
                     if prev.attrs.get("data-page", "").isdigit() else page)
            spans = ctx.spans.get(rpage, [])
            key_x0 = _repair.key_column_x0(spans)
            text = " ".join(_node_text(c) for c in cells[1:] if _node_text(c).strip())
            located = (_repair.starts_in_non_key_column(spans, text, key_x0)
                       if key_x0 is not None and rpage == ppage else None)
            if located:
                for pc, c in zip(_cells(prev), cells):
                    if _node_text(c).strip():
                        if _node_text(pc).strip():
                            pc.children.append(Node(None, text=" "))
                        pc.children.extend(c.children)
                _bump(counts, "continuation_row_merged")
                _remove_row(table, r)
                continue
        kept.append(r)


def _remove_row(table: Node, row: Node) -> None:
    for container in [table] + [c for c in table.children if c.tag in ("thead", "tbody", "tfoot")]:
        container.children = [c for c in container.children if c is not row]


def _all_text(node: Node) -> list[Node]:
    if node.tag is None:
        return [node]
    return [t for c in node.children for t in _all_text(c)]


def _apply_repairs(node: Node, page: int, ctx, counts: dict, *,
                   in_table: bool = False) -> None:
    out: list[Node] = []
    for child in node.children:
        if child.tag is None:
            if node.tag in ("sup", "sub"):
                out.append(child)
            else:
                out.extend(_repair_text_node(child, page, ctx, counts, in_table=in_table))
            continue
        if child.tag == "table":
            _repair_table(child, page, ctx, counts)
        row_page = page
        if child.tag == "tr" and child.attrs.get("data-page", "").isdigit():
            row_page = int(child.attrs["data-page"])
        _apply_repairs(child, row_page, ctx, counts, in_table=in_table or child.tag == "table")
        out.append(child)
    node.children = out
