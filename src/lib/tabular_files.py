"""Readers for disclosure logs published as CSV or ODS.

Such a file is read only when find_disclosure_files/override.json lists it: some
bodies publish the same log as PDF and CSV, and crawling both would repeat rows.
"""
import csv
import io
import zipfile
from xml.etree import ElementTree

_BOM = b"\xef\xbb\xbf"


def read_csv(data: bytes) -> tuple[list[list[str | None]], str]:
    """(rows, encoding). Strict: UTF-8, with or without BOM, else cp1252."""
    if b"\x00" in data:
        raise ValueError("NUL byte: not a text CSV")
    encoding = "utf-8-sig" if data.startswith(_BOM) else "utf-8"
    try:
        text = data.decode(encoding)
    except UnicodeDecodeError:
        encoding = "cp1252"
        text = data.decode(encoding)
    try:
        rows = [[cell if cell.strip() else None for cell in row]
                for row in csv.reader(io.StringIO(text, newline=""), strict=True)]
    except csv.Error as error:
        raise ValueError(f"not a readable CSV: {error}") from error
    while rows and not any(rows[-1]):
        rows.pop()
    return rows, encoding


_ODF = "urn:oasis:names:tc:opendocument:xmlns:"
_TABLE, _TEXT, _OFFICE, _STYLE = (f"{{{_ODF}{n}:1.0}}" for n in ("table", "text", "office", "style"))
_MAX_XML = 50_000_000
_MAX_ROWS, _MAX_COLUMNS = 100_000, 1_000


def read_ods(data: bytes) -> list[tuple[str, bool, list[list]]]:
    """(name, hidden, rows) of each sheet. Raises ValueError when it cannot be read."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            info = archive.getinfo("content.xml")
            if info.file_size > _MAX_XML:
                raise ValueError("content.xml is too large")
            with archive.open(info) as part:
                xml = part.read(_MAX_XML + 1)
        # Entities can only be declared in a DOCTYPE; decoding first stops another
        # encoding from hiding one
        text = xml.decode("utf-8")
        if "<!DOCTYPE" in text or "<!ENTITY" in text:
            raise ValueError("content.xml declares a document type")
        root = ElementTree.fromstring(text)
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as error:
        raise ValueError(f"not a readable ODS: {error}") from error

    hidden = {style.get(f"{_STYLE}name") for style in root.iter(f"{_STYLE}style")
              for prop in style.iter(f"{_STYLE}table-properties")
              if prop.get(f"{_TABLE}display") == "false"}
    return [(table.get(f"{_TABLE}name", ""), table.get(f"{_TABLE}style-name") in hidden,
             _ods_rows(table)) for table in root.iter(f"{_TABLE}table")]


def _ods_rows(table) -> list[list]:
    """Rows up to the last one with a value, padded to one width."""
    rows: list[list] = []
    blank = 0  # empty rows not yet written: the sheet ends in a million of them
    for element in table.iter(f"{_TABLE}table-row"):
        row, gap = [], 0
        for cell in element:
            if cell.tag not in (f"{_TABLE}table-cell", f"{_TABLE}covered-table-cell"):
                continue
            count = int(cell.get(f"{_TABLE}number-columns-repeated", 1))
            value = _ods_value(cell)
            if value is not None and cell.tag == f"{_TABLE}covered-table-cell":
                raise ValueError("text in a merged-away cell")
            if value is None:
                gap += count
                continue
            if len(row) + gap + count > _MAX_COLUMNS:
                raise ValueError("too many columns")
            row += [None] * gap + [value] * count
            gap = 0
        repeated = int(element.get(f"{_TABLE}number-rows-repeated", 1))
        if not row:
            blank += repeated
            continue
        if len(rows) + blank + repeated > _MAX_ROWS:
            raise ValueError("too many rows")
        rows += [[] for _ in range(blank)] + [list(row) for _ in range(repeated)]
        blank = 0
    width = max((len(r) for r in rows), default=0)
    return [r + [None] * (width - len(r)) for r in rows]


def _ods_value(cell):
    kind = cell.get(f"{_OFFICE}value-type")
    if kind == "date":
        return cell.get(f"{_OFFICE}date-value")
    if kind in ("float", "currency", "percentage"):
        number = float(cell.get(f"{_OFFICE}value"))
        return int(number) if number.is_integer() else number
    if kind == "boolean":
        return cell.get(f"{_OFFICE}boolean-value") == "true"
    # Direct paragraphs only, so a comment on the cell is not read
    paragraphs = [_ods_text(p) for p in cell if p.tag == f"{_TEXT}p"]
    return "\n".join(paragraphs).strip() or None


def _ods_text(element) -> str:
    parts = [element.text or ""]
    for child in element:
        if child.tag == f"{_TEXT}s":
            parts.append(" " * min(int(child.get(f"{_TEXT}c", 1)), 1000))
        elif child.tag == f"{_TEXT}tab":
            parts.append("\t")
        elif child.tag == f"{_TEXT}line-break":
            parts.append("\n")
        elif child.tag != f"{_OFFICE}annotation":
            parts.append(_ods_text(child))
        parts.append(child.tail or "")
    return "".join(parts)
