#!/usr/bin/env python3
"""Build the data site's homepage, public/index.html, from public/README.md.

Only the Markdown the README uses is supported: headings (levels 1 to 3),
paragraphs, pipe tables, `-` lists with one level of nesting, inline links and
code spans. Anything else raises ``UnsupportedMarkdown``, so content is never
dropped or shown as raw syntax. Extend this script (and its tests) to add more.

Usage:
    uv run python scripts/build_homepage.py          # write
    uv run python scripts/build_homepage.py --check  # exit 1 if stale
"""
import argparse
import re
import sys
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

REPO = Path(__file__).resolve().parent.parent
SOURCE = REPO / "public" / "README.md"
OUTPUT = REPO / "public" / "index.html"
CANONICAL = "https://data.publicinformation.ie/"

INLINE = re.compile(r"`([^`]+)`|\[([^\[\]]+)\]\(([^()\s]+)\)")
# Markup left over in plain text after links and code spans are taken out.
UNSUPPORTED_TEXT = re.compile(
    r"[`*<\[\]\\]|~~|&#?\w+;|(?<![A-Za-z0-9])_|_(?![A-Za-z0-9])")
# Line starts that open a block this script does not render.
UNSUPPORTED_LINE = re.compile(r"\s|>|#|```|~~~|[*+] |\d+[.)] |(-{3,}|={1,}|_{3,})\s*$")
HEADING = re.compile(r"(#{1,3}) +(.+)")
ITEM = re.compile(r"( *)- +(.+)")

STYLE = """\
:root { color-scheme: light dark; }
body { margin: 0; font-family: system-ui, sans-serif; line-height: 1.5; }
main { max-width: 52rem; margin: 0 auto; padding: 1rem; overflow-wrap: break-word; }
code { overflow-wrap: anywhere; }
table { border-collapse: collapse; width: 100%; }
th, td { border: 1px solid GrayText; padding: 0.4rem 0.6rem; text-align: left; vertical-align: top; }
"""


class UnsupportedMarkdown(ValueError):
    pass


def _text(text: str) -> str:
    bad = UNSUPPORTED_TEXT.search(text)
    if bad:
        raise UnsupportedMarkdown(f"unsupported markup {bad.group()!r} in {text!r}")
    return escape(text)


def _inline(text: str) -> str:
    out, end = [], 0
    for match in INLINE.finditer(text):
        before = text[end:match.start()]
        code, label, target = match.groups()
        if code is not None:
            out += [_text(before), f"<code>{escape(code)}</code>"]
        else:
            if before.endswith("!"):
                raise UnsupportedMarkdown(f"images are not supported: {text!r}")
            if urlsplit(target).scheme not in ("", "http", "https", "mailto"):
                raise UnsupportedMarkdown(f"unsupported link target {target!r}")
            out += [_text(before), f'<a href="{escape(target)}">{_inline(label)}</a>']
        end = match.end()
    out.append(_text(text[end:]))
    return "".join(out)


def _cells(row: str) -> list[str]:
    if len(row) < 2 or not row.startswith("|") or not row.endswith("|"):
        raise UnsupportedMarkdown(f"table row must start and end with '|': {row!r}")
    return [cell.strip() for cell in row[1:-1].split("|")]


def _table(rows: list[str]) -> str:
    if len(rows) < 2 or not all(re.fullmatch(r"-{3,}", c) for c in _cells(rows[1])):
        raise UnsupportedMarkdown(f"table needs a plain '|---|' second row: {rows[0]!r}")
    header = _cells(rows[0])
    body = [_cells(row) for row in rows[2:]]
    if any(len(cells) != len(header) for cells in [_cells(rows[1]), *body]):
        raise UnsupportedMarkdown(f"table rows differ in length: {rows[0]!r}")
    head = "".join(f'<th scope="col">{_inline(c)}</th>' for c in header)
    lines = ["<table>", f"<thead>\n<tr>{head}</tr>\n</thead>", "<tbody>"]
    lines += ["<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in cells) + "</tr>"
              for cells in body]
    return "\n".join([*lines, "</tbody>", "</table>"])


def _list(lines: list[str]) -> str:
    items: list[tuple[list[str], list[list[str]]]] = []  # (text, nested items)
    current: list[str] = []
    depth = 0
    for line in lines:
        item = ITEM.fullmatch(line)
        if item:
            indent = len(item[1])
            if indent == 0:
                current, depth = [item[2]], 0
                items.append((current, []))
            elif indent == 2 and items:
                current, depth = [item[2]], 2
                items[-1][1].append(current)
            else:
                raise UnsupportedMarkdown(f"unsupported list nesting: {line!r}")
        elif (len(line) - len(line.lstrip(" ")) == depth + 2
              and not UNSUPPORTED_LINE.match(line.lstrip(" "))):
            current.append(line.lstrip(" "))
        else:
            raise UnsupportedMarkdown(f"unsupported line in a list: {line!r}")
    out = ["<ul>"]
    for text, nested in items:
        inner = _inline("\n".join(text))
        if nested:
            sub = "".join(f"<li>{_inline(chr(10).join(n))}</li>\n" for n in nested)
            inner += f"\n<ul>\n{sub}</ul>\n"
        out.append(f"<li>{inner}</li>")
    return "\n".join([*out, "</ul>"])


def _blocks(markdown: str) -> list[list[str]]:
    """Split into blocks: at blank lines, around headings, and where a table or list starts."""
    blocks: list[list[str]] = []
    block: list[str] = []
    for line in markdown.splitlines():
        if line != line.rstrip():
            raise UnsupportedMarkdown(f"trailing whitespace (hard break): {line!r}")
        kind_changes = block and (
            (line.startswith("|") != block[0].startswith("|"))
            or (line.startswith("- ") and not block[0].startswith("- ")))
        if not line or line.startswith("#") or kind_changes:
            if block:
                blocks.append(block)
            block = []
        if line.startswith("#"):
            blocks.append([line])
        elif line:
            block.append(line)
    if block:
        blocks.append(block)
    return blocks


def render(markdown: str) -> str:
    """Return the whole HTML page for the README text."""
    title = None
    body = []
    for block in _blocks(markdown):
        first = block[0]
        heading = HEADING.fullmatch(first)
        if heading:
            level = len(heading[1])
            if (level == 1) != (title is None):
                raise UnsupportedMarkdown("the page needs one '# ' title, first")
            if level == 1:
                title = _text(heading[2])
            body.append(f"<h{level}>{_inline(heading[2])}</h{level}>")
        elif title is None:
            raise UnsupportedMarkdown("the page needs one '# ' title, first")
        elif first.startswith("|"):
            body.append(_table(block))
        elif first.startswith("- "):
            body.append(_list(block))
        else:
            for line in block:
                if UNSUPPORTED_LINE.match(line):
                    raise UnsupportedMarkdown(f"unsupported block: {line!r}")
            body.append(f"<p>{_inline(chr(10).join(block))}</p>")
    if title is None:
        raise UnsupportedMarkdown("the page needs one '# ' title, first")
    content = "\n".join(body)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="canonical" href="{CANONICAL}">
<style>
{STYLE}</style>
</head>
<body>
<!-- Generated from README.md by scripts/build_homepage.py. Do not edit. -->
<main>
{content}
</main>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="compare the committed page with what this script "
                             "would write, without writing")
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    try:
        page = render(args.source.read_text(encoding="utf-8")).encode("utf-8")
    except UnsupportedMarkdown as exc:
        print(f"error: {args.source}: {exc}", file=sys.stderr)
        return 1
    current = args.out.read_bytes() if args.out.is_file() else None
    if args.check:
        if current != page:
            print(f"error: {args.out} is stale; run `uv run python "
                  "scripts/build_homepage.py`", file=sys.stderr)
            return 1
        print("homepage is current")
        return 0
    if current != page:
        args.out.write_bytes(page)
        print(f"Wrote {args.out}")
    else:
        print("homepage unchanged, nothing written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
