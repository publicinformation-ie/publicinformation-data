"""Undo one exact encoding fault: UTF-8 bytes that a web page read as Latin-1.

"manager’s" then shows as "managerâ\\x80\\x99s". The fault leaves control
characters (\\x80-\\x9f) that real text never has, and it reverses exactly.
Text without them is never changed, and bytes that do not decode are left as
they are.
"""
from __future__ import annotations

import re

_CONTROL = re.compile("[\x80-\x9f]")
# A UTF-8 sequence holding a control character, or a plain accented letter.
_SEQUENCE = re.compile("[\xe0-\xef][\x80-\xbf]{2}|[\xc2-\xdf][\x80-\x9f]|\xc3[\xa0-\xbf]")


def _decode(match):
    try:
        return match.group(0).encode("latin-1").decode("utf-8")
    except UnicodeDecodeError:
        return match.group(0)


def repair(text):
    if not text or not _CONTROL.search(text):
        return text
    return _SEQUENCE.sub(_decode, text)
