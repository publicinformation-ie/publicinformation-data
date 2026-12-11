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

from steps.assemble_html.cut import html_text, is_heading

ALLOWED_TAGS = frozenset({
    "h2", "h3", "h4", "p", "ul", "ol", "li", "table", "caption", "thead", "tbody",
    "tr", "th", "td", "figure", "img", "figcaption", "details", "summary", "em",
    "strong", "sub", "sup", "br"})
# Double-escaped paired inline markup in text ("<sup>150</sup>" as literal text,
# from a converter's "&lt;sup&gt;"): repaired to real elements in _walk. Content
# must be tag-free, so legitimate literal text does not match.
_ESCAPED_INLINE_RE = re.compile(r"<(?P<tag>sup|sub|em|strong)>(?P<content>[^<]+)</(?P=tag)>")
# A paragraph unambiguously captioning the following table (design D4).
_CAPTION_RE = re.compile(r"^\s*Table\s+\d+(?:\.\d+)*\b")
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
        html or "",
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


def _walk(node: Node, *, keep_images: bool, repairs: list | None = None) -> None:
    """In place: b/i to strong/em, drop src-less or disallowed images, drop
    layout whitespace in containers, repair double-escaped inline markup."""
    kept: list[Node] = []
    for child in node.children:
        if child.tag == "img" and (not keep_images or not child.attrs.get("src")):
            continue
        if child.tag == "b":
            child.tag = "strong"
        elif child.tag == "i":
            child.tag = "em"
        if (child.tag is None and not child.text.strip()
                and (node.tag in CONTAINER_TAGS or node.tag == "root")):
            continue
        _walk(child, keep_images=keep_images, repairs=repairs)
        if child.tag is None and repairs is not None:
            nodes, n = _repair_text(child.text)
            if n:
                repairs[0] += n
                kept.extend(nodes)
                continue
        kept.append(child)
    node.children = kept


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
                repairs: list | None = None) -> Node:
    root = _parse(_nh3(html))
    _walk(root, keep_images=keep_images, repairs=repairs)
    return root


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
    root = _clean_tree(html, repairs=[0])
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
    return node


def heading_tags(blocks: list) -> tuple[dict, str]:
    """Map the distinct converter levels among this section's headings, ascending,
    to h2, h3, h4 (deeper ranks stay h4). Returns (level -> tag, tag for a heading
    whose level is None: the deepest present level's tag, or h4 if none)."""
    levels = sorted({b["level"] for b in blocks
                     if b.get("level") is not None and not b.get("furniture") and is_heading(b)})
    mapping = {lv: f"h{min(2 + i, 4)}" for i, lv in enumerate(levels)}
    return mapping, (mapping[levels[-1]] if levels else "h4")


def render_section(blocks: list, *,
                   asset_src: Callable[[dict, str], str | None],
                   on_cleanup: Callable[[str, int, int], None] | None = None) -> str:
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
    (`caption_bound`). Nothing else is rewritten."""
    def emit(kind: str, block: dict, count: int = 1) -> None:
        if on_cleanup is not None:
            on_cleanup(kind, int(block["page"]), count)

    mapping, fallback = heading_tags(blocks)
    staged: list[tuple[Node, dict]] = []
    for block in blocks:
        if block.get("furniture"):
            continue
        repairs = [0]
        nodes = _render_block(block, mapping, fallback, asset_src, repairs)
        if repairs[0]:
            emit("escaped_markup_repair", block, repairs[0])
        for node in nodes:
            if node.tag == "p" and not _node_text(node).strip() and not _has_img(node):
                emit("empty_paragraph", block)
                continue
            if node.tag == "table" and not _node_text(node).strip():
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
                and _CAPTION_RE.match(_node_text(node))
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
    """`figure[data-page] > img, figcaption, details > summary + p...` for a
    rasterised page (synthetic `GraphicPage` block, see assets.py)."""
    caption = str(block.get("caption") or "").strip()
    figure = Node("figure")
    figure.children.append(Node("img", {"src": f"assets/{block['asset_id']}.webp",
                                        "alt": caption}))
    if caption:
        cap = Node("figcaption")
        cap.children.append(Node(None, text=caption))
        figure.children.append(cap)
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
    return figure


def _render_block(block, mapping, fallback, asset_src, repairs=None) -> list[Node]:
    if block.get("type") == "GraphicPage":
        return [_graphic_figure(block)]
    html = block.get("html") or ""
    if block.get("images"):
        alt = html_text(html)
        figure = Node("figure")
        for path in block["images"]:
            src = asset_src(block, path)
            if src and _relative_src(src):
                figure.children.append(Node("img", {"src": src, "alt": alt}))
        return [figure] if figure.children else []
    root = _clean_tree(html, keep_images=False, repairs=repairs)
    if is_heading(block):
        tag = mapping.get(block.get("level"), fallback)
        heading = Node(tag)
        heading.children = _flatten_inline(root)
        return [heading] if heading.serialise() != f"<{tag}></{tag}>" and html_text(
            heading.serialise()) else []
    _rewrite_headings(root, _demote_heading)
    return _top_level(root)
