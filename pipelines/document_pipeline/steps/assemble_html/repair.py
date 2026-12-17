"""Text-layer-guided repairs (design D2, D3). Pure functions: they take PDF
text-layer spans (from extract_pages) and plain strings, never HTML trees, so
`sanitise.py` can apply them to nodes and `audit_text_defects.py` can count
the same defects. Every rule needs evidence from the text layer; where the
evidence is missing or ambiguous the caller leaves the text unchanged.
"""
import re
from collections import defaultdict

# D2 thresholds (documented in the step README).
MARKER_MAX_SIZE_RATIO = 0.8     # marker size <= 0.8 x preceding span size
MARKER_MIN_RAISE_PT = 1.0       # marker bottom is >= 1pt above the preceding span's
MARKER_MAX_DIGITS = 3
CONTINUATION_KEY_TOLERANCE_PT = 5.0   # text must start this far right of the key column
KEYED_MIN_CELLS = 3
KEYED_MIN_SHARE = 0.8

ACTION_ID_RE = re.compile(r"^[A-Z]{2,4}\s?/\s?\d{2}\s?/\s?\d+[A-Za-z]?$")
_SPACED_ID_RE = re.compile(
    r"(?<![A-Za-z0-9/])([A-Z]{2,4}) ?/ ?(\d{2}) ?/ ?(\d+[A-Za-z]?)(?![A-Za-z0-9])")


def _ordered(spans: list) -> list:
    return sorted(spans, key=lambda s: (s.get("block", 0), s.get("line", 0), s.get("span", 0)))


def find_footnote_markers(spans: list) -> list:
    """`[(token, digits)]`: small raised digit spans that directly follow a
    non-space character of the preceding span in the same line. `token` is the
    last whitespace-free run of the preceding span's text."""
    out = []
    ordered = _ordered(spans)
    for prev, cur in zip(ordered, ordered[1:]):
        if (prev.get("block"), prev.get("line")) != (cur.get("block"), cur.get("line")):
            continue
        digits = cur["text"].strip()
        text = prev["text"]
        if (not digits.isdigit() or len(digits) > MARKER_MAX_DIGITS or not text
                or text[-1].isspace() or cur["text"][:1].isspace()):
            continue
        ps, cs = prev.get("size") or 0, cur.get("size") or 0
        if not ps or cs > MARKER_MAX_SIZE_RATIO * ps:
            continue
        if prev["bbox"][3] - cur["bbox"][3] < MARKER_MIN_RAISE_PT:
            continue
        token = re.split(r"\s", text)[-1]
        if token:
            out.append((token, digits))
    return out


def _core(token: str) -> str:
    return token.strip("()[]{}.,;:!?\"'“”‘’")


def _page_lines(spans: list) -> list:
    """One string per (block, line), spans joined in order."""
    lines: dict = defaultdict(list)
    for s in _ordered(spans):
        lines[(s.get("block", 0), s.get("line", 0))].append(s["text"])
    return ["".join(v) for _, v in sorted(lines.items())]


class HyphenIndex:
    """Per-document evidence for hyphens lost at line breaks (D2).

    `pairs[page]` maps the joined core form (casefolded) to the hyphenated
    form to publish. A pair is kept only when the document prints the
    hyphenated compound mid-line at least once and never prints the joined
    word outside a line-end break."""
    def __init__(self, pages: dict):
        mid, joined = set(), set()
        breaks: dict = defaultdict(list)
        for number, spans in pages.items():
            lines = [ln for ln in (s.strip() for s in _page_lines(spans)) if ln]
            frag = set()           # (line idx, "first"|"last") tokens belonging to a break
            for i, ln in enumerate(lines[:-1]):
                nxt = lines[i + 1].split()
                if re.search(r"\w-$", ln) and nxt:
                    a, b = ln.split()[-1][:-1], nxt[0]
                    frag.add((i, -1))
                    frag.add((i + 1, 0))
                    breaks[number].append((a, b))
            for i, ln in enumerate(lines):
                toks = ln.split()
                for j, tok in enumerate(toks):
                    if (i, j) in frag or ((i, -1) in frag and j == len(toks) - 1) \
                            or ((i, 0) in frag and j == 0):
                        continue
                    core = _core(tok).casefold()
                    if "-" in core.strip("-"):
                        mid.add(core)
                    joined.add(core)
        self.pairs: dict = {}
        for number, items in breaks.items():
            found = {}
            for a, b in items:
                hyph = (_core(a + "-" + b)).casefold()
                join = _core(a + b).casefold()
                if hyph in mid and join not in joined:
                    cut = len(_core(a + "-" + b).split("-")[0]) if False else len(_core(a))
                    found[join] = cut
            if found:
                self.pairs[number] = found

    def restore(self, page: int, word: str) -> str | None:
        """The word with its hyphen restored, or None."""
        core = _core(word)
        cut = self.pairs.get(page, {}).get(core.casefold())
        if cut is None:
            return None
        start = word.find(core)
        pos = start + cut
        return word[:pos] + "-" + word[pos:]


def normalise_action_ids(text: str) -> tuple[str, int]:
    """`IN/26/ 1` -> `IN/26/1`; only tokens containing a space change."""
    count = 0

    def sub(m):
        nonlocal count
        if " " not in m.group(0):
            return m.group(0)
        count += 1
        return f"{m.group(1)}/{m.group(2)}/{m.group(3)}"
    return _SPACED_ID_RE.sub(sub, text), count


def is_keyed(first_column: list) -> bool:
    """D3: >= 3 non-empty first-column cells and >= 80% match the action-ID shape."""
    cells = [c.strip() for c in first_column if c.strip()]
    if len(cells) < KEYED_MIN_CELLS:
        return False
    hits = sum(1 for c in cells if ACTION_ID_RE.match(c))
    return hits >= KEYED_MIN_CELLS and hits / len(cells) >= KEYED_MIN_SHARE


ALL_FLAGS = ("footnote_markers", "hyphens", "inline_merge", "heading_numbering",
             "continuation_rows", "page_joins", "empty_rows", "colspan_trim", "key_ids")


def flag_on(flags: dict | None, name: str) -> bool:
    """Repairs are on unless `config.json` `repairs` switches them off."""
    return True if flags is None else bool(flags.get(name, True))


def _collapse(text: str) -> str:
    return " ".join(text.split())


def key_column_x0(spans: list) -> float | None:
    """Left edge of the key column on a page: the smallest x0 among spans that
    start with an action-identifier prefix (`BE/26/`)."""
    xs = [s["bbox"][0] for s in spans
          if re.match(r"^[A-Z]{2,4}\s?/\s?\d{2}\s?/", s["text"].strip())]
    return min(xs) if xs else None


def starts_in_non_key_column(spans: list, cell_text: str, key_x0: float) -> bool | None:
    """True when the cell's first text line starts right of the key column,
    False when it starts at the key column's left edge, None when the line
    cannot be located (or is ambiguous). D2: the evidence is the text layer."""
    words = _collapse(cell_text).split()
    if not words:
        return None
    prefix = " ".join(words[:4])
    xs = set()
    for s in spans:
        t = _collapse(s["text"])
        if not t:
            continue
        if t.startswith(prefix) or (len(t.split()) >= 2 and prefix.startswith(t)):
            xs.add(round(s["bbox"][0], 1))
    if not xs:
        return None
    if max(xs) - min(xs) > 1.0:
        return None
    x0 = min(xs)
    return x0 > key_x0 + CONTINUATION_KEY_TOLERANCE_PT


class RepairContext:
    """Per-document evidence for `render_section` repairs."""
    def __init__(self, text_pages: dict, page_text: dict, flags: dict | None = None,
                 status_glyphs: dict | None = None):
        self.status_glyphs = dict(status_glyphs or {})
        self.flags = {k: True for k in ALL_FLAGS}
        self.flags.update(flags or {})
        self.spans = text_pages
        self.page_text = page_text
        self.markers = {n: find_footnote_markers(sp) for n, sp in text_pages.items()}
        self.hyphens = HyphenIndex(text_pages)

    def on(self, name: str) -> bool:
        return flag_on(self.flags, name)
