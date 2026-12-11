"""Corpus regression scan over the committed published bundles (design D2
of document-html-cleanup-fixes): no escaped allowlist inline markup, no empty
<p>/<li> at any depth, and <caption> only as a table's first child, anywhere
under public/documents/**. This is the arbiter for the split-markup repair and
the recursive empty-artefact rule: it fails on the pre-fix corpus for exactly
those classes and must stay green after republication.

Files that are unmaterialised Git LFS pointers (code-only clone) are skipped;
CI checks out with `lfs: true`, so the scan is real there. If the whole tree
is pointers/absent, the test skips rather than passing vacuously.
"""
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
PUBLIC_DOCS = REPO_ROOT / "public" / "documents"

_ESCAPED_INLINE_RE = re.compile(r"&lt;/?(sup|sub|em|strong)&gt;")
_INVISIBLE = "\u200b\ufeff"
_LFS_POINTER = "version https://git-lfs.github.com/spec/v1"


class _Scanner(HTMLParser):
    """Flags empty p/li (any depth) and misplaced captions in one pass."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[dict] = []
        self.empty_p = 0
        self.empty_li = 0
        self.bad_captions = 0

    def handle_starttag(self, tag, attrs):
        parent = self.stack[-1] if self.stack else None
        if tag == "caption":
            if parent is None or parent["tag"] != "table" or parent["children"]:
                self.bad_captions += 1
        if parent is not None:
            parent["children"] += 1
            if tag == "img":
                parent["has_img"] = True
                for frame in self.stack:
                    frame["has_img"] = True
        if tag not in ("br", "img", "meta", "link", "hr", "input"):
            self.stack.append({"tag": tag, "has_text": False,
                               "has_img": tag == "img", "children": 0})

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_data(self, data):
        if data.translate({ord(c): None for c in _INVISIBLE}).strip():
            for frame in self.stack:
                frame["has_text"] = True

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]["tag"] == tag:
                frame = self.stack[i]
                del self.stack[i:]
                if tag == "p" and not frame["has_text"] and not frame["has_img"]:
                    self.empty_p += 1
                elif tag == "li" and not frame["has_text"] and not frame["has_img"]:
                    self.empty_li += 1
                return


def _bundle_files() -> list[Path]:
    if not PUBLIC_DOCS.is_dir():
        return []
    files = sorted(PUBLIC_DOCS.glob("*/full.html"))
    files += sorted(PUBLIC_DOCS.glob("*/sections/**/*.html"))
    return files


def test_published_corpus_has_no_escaped_empty_or_misplaced_markup():
    files = _bundle_files()
    if not files:
        pytest.skip("no published bundles under public/documents/**")
    scanned = skipped = 0
    violations: dict[str, int] = {"escaped_inline_markup": 0, "empty_p": 0,
                                  "empty_li": 0, "misplaced_caption": 0}
    offenders: list[str] = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="ignore")
        if text.startswith(_LFS_POINTER):
            skipped += 1
            continue
        scanned += 1
        scanner = _Scanner()
        scanner.feed(text)
        scanner.close()
        found = {
            "escaped_inline_markup": len(_ESCAPED_INLINE_RE.findall(text)),
            "empty_p": scanner.empty_p,
            "empty_li": scanner.empty_li,
            "misplaced_caption": scanner.bad_captions,
        }
        for kind, count in found.items():
            if count:
                violations[kind] += count
                offenders.append(f"{path.relative_to(REPO_ROOT)}: {kind} x{count}")
    if scanned == 0:
        pytest.skip("all published bundles are unmaterialised LFS pointers "
                    f"({skipped} skipped); run `git lfs pull` to scan locally")
    total = sum(violations.values())
    assert total == 0, (
        f"published corpus scan found {total} violation(s) {violations}:\n"
        + "\n".join(offenders[:40]))
