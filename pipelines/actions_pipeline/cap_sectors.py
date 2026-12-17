"""The cap-sectors vocabulary: stable sector codes for Climate Action Plan actions.

`cap_sectors.yml` is curated by hand. This module loads it strictly (a
malformed file is process-fatal, like documents.yml) and answers two
questions: which sector does a reference prefix belong to, and which sector
does a printed section heading belong to. An unknown prefix or heading
returns None. The caller logs it. Nothing is guessed.
"""
import re
import unicodedata
from pathlib import Path

import yaml

SECTORS_PATH = Path(__file__).resolve().parent / "cap_sectors.yml"
_CODE_RE = re.compile(r"^[a-z][a-z0-9-]*$")
_PREFIX_RE = re.compile(r"^[A-Z]{2}$")
_BOX = "│┃|"
_REFERENCE_PREFIX_RE = re.compile(r"^([A-Z]{2})/\d{2}/")


class InvalidSectors(ValueError):
    """cap_sectors.yml breaks its schema."""


def normalise_heading(text) -> str:
    """Fold a printed heading: NFKC, box-drawing bar to one space-free bar,
    collapsed whitespace, bell characters dropped."""
    text = unicodedata.normalize("NFKC", str(text or "")).replace("\x07", " ")
    text = re.sub(rf"\s*[{re.escape(_BOX)}]\s*", "|", text)
    return " ".join(text.split()).casefold()


def load_sectors(path=SECTORS_PATH) -> list:
    """The validated sector list, in file order."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    sectors = raw.get("sectors")
    if not isinstance(sectors, list) or not sectors:
        raise InvalidSectors(f"{path}: `sectors` must be a non-empty list")
    seen_codes, seen_prefixes, seen_headings = set(), {}, {}
    out = []
    for index, entry in enumerate(sectors):
        where = f"{path}: sectors[{index}]"
        if not isinstance(entry, dict):
            raise InvalidSectors(f"{where} must be a mapping")
        code = entry.get("code")
        if not isinstance(code, str) or not _CODE_RE.match(code):
            raise InvalidSectors(f"{where} has code {code!r}; must be a lowercase slug")
        if code in seen_codes:
            raise InvalidSectors(f"{where} repeats code {code!r}")
        seen_codes.add(code)
        if not isinstance(entry.get("name"), str) or not entry["name"].strip():
            raise InvalidSectors(f"{where} ({code}) needs a name")
        prefixes = entry.get("prefixes")
        if (not isinstance(prefixes, list) or not prefixes
                or any(not isinstance(p, str) or not _PREFIX_RE.match(p) for p in prefixes)):
            raise InvalidSectors(f"{where} ({code}) needs `prefixes`, a list of two-letter codes")
        for prefix in prefixes:
            if prefix in seen_prefixes:
                raise InvalidSectors(
                    f"{where} ({code}) lists prefix {prefix}, already mapped to "
                    f"{seen_prefixes[prefix]!r}")
            seen_prefixes[prefix] = code
        headings = entry.get("headings") or []
        if not isinstance(headings, list) or any(not isinstance(h, str) for h in headings):
            raise InvalidSectors(f"{where} ({code}) has malformed `headings`")
        for heading in headings:
            key = normalise_heading(heading)
            if seen_headings.get(key, code) != code:
                raise InvalidSectors(
                    f"{where} ({code}) lists heading {heading!r}, already mapped to "
                    f"{seen_headings[key]!r}")
            seen_headings[key] = code
        out.append({"code": code, "name": entry["name"].strip(),
                    "prefixes": list(prefixes), "headings": list(headings)})
    return out


class SectorMap:
    def __init__(self, sectors=None):
        self.sectors = sectors if sectors is not None else load_sectors()
        self._by_prefix = {p: s["code"] for s in self.sectors for p in s["prefixes"]}
        self._by_heading = {normalise_heading(h): s["code"]
                            for s in self.sectors for h in s["headings"]}

    def codes(self) -> set:
        return {s["code"] for s in self.sectors}

    def for_prefix(self, prefix):
        return self._by_prefix.get(prefix)

    def for_heading(self, heading):
        return self._by_heading.get(normalise_heading(heading))

    def for_reference(self, number):
        """`(sector_or_None, prefix_or_None)` for a canonical action number.

        A number with no `XX/YY/` prefix (a transport ordinal) has no prefix
        and no sector, and is not an error."""
        match = _REFERENCE_PREFIX_RE.match(str(number or ""))
        if not match:
            return None, None
        return self._by_prefix.get(match.group(1)), match.group(1)
