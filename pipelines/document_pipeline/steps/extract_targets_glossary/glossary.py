"""Pure glossary extraction and curated override application."""
from __future__ import annotations

import json
import re

from steps.extract_targets_glossary.html_tables import (
    Cell,
    Table,
    clean_text,
    parse_blocks,
)

GLOSSARY_RE = re.compile(r"\b(glossary|definitions?|defined\s+terms?|terms)\b", re.IGNORECASE)


class GlossaryExtractionError(ValueError):
    """A glossary override cannot be applied to the document."""


def is_glossary_section(section: dict) -> bool:
    return bool(GLOSSARY_RE.search(str(section.get("title") or ""))
                or GLOSSARY_RE.search(str(section.get("slug") or "")))


def _cell_text(cell: Cell) -> str:
    return clean_text(cell.text)


def _norm_term(text: str) -> str:
    return clean_text(text).casefold()


def _join_lines(lines: list[str], *, term: bool = False) -> str:
    lines = [line.strip() for line in lines if line and line.strip()]
    if not lines:
        return ""
    if not term:
        return clean_text(" ".join(lines))
    # A subscripted chemistry term may break as "CO" + "2" in a PDF table.
    out = lines[0]
    for line in lines[1:]:
        if out and out[-1].isalpha() and line[:1].isdigit():
            out += line
        else:
            out += " " + line
    return clean_text(out)


def _pdf_rows(pages: dict | list, page: int) -> list[list[str]]:
    record = pages.get(page) if isinstance(pages, dict) else None
    if record is None and isinstance(pages, list):
        record = next((p for p in pages if p.get("number") == page), None)
    if not isinstance(record, dict):
        return []
    found = []
    for table in record.get("tables") or []:
        rows = table.get("text") or []
        cleaned = []
        for row in rows:
            if not isinstance(row, list) or len(row) < 2:
                continue
            term = _join_lines(str(row[0]).splitlines(), term=True)
            definition = _join_lines(str(row[1]).splitlines())
            if term or definition:
                cleaned.append([term, definition])
        if cleaned:
            found.append(cleaned)
    return found


def _best_pdf_rows(pages: dict | list, page: int) -> list[tuple[str, str]]:
    candidates = _pdf_rows(pages, page)
    if not candidates:
        return []
    best = max(candidates, key=lambda rows: len(rows))
    return [(row[0], row[1]) for row in best if row[0] and row[1]]


def _html_table_rows(table: Table) -> tuple[list[tuple[str, str]], bool]:
    """Parse a two-column glossary HTML table, returning (rows, malformed)."""
    rows: list[tuple[str, str]] = []
    malformed = False
    entries: list[list[str]] = []
    for cells in table.rows:
        if len(cells) < 2:
            malformed = True
            break
        entries.append([_cell_text(cells[0]), _cell_text(cells[1])])
    if malformed:
        return [], True
    out: list[list[str]] = []
    for left, right in entries:
        if not left and not right:
            continue
        if not left and right:
            if out:
                out[-1][1] = clean_text(out[-1][1] + " " + right)
            else:
                malformed = True
                break
            continue
        if left and not right:
            malformed = True
            break
        # A single HTML row can carry more than one entry separated by <br>
        # (for example "COP28" / "COVID-19"). Pair the lines only when both
        # cells have the same number of non-empty lines.
        left_lines = [line.strip() for line in (left or "").split("\n") if line.strip()]
        right_lines = [line.strip() for line in (right or "").split("\n") if line.strip()]
        # Cell.text has already collapsed newlines; read the original lines from
        # the Cell objects below instead.
        out.append([left, right])
    # Re-read line structure directly from table cells for the multi-entry case.
    out = []
    for cells in table.rows:
        left_cell, right_cell = cells[0], cells[1]
        left_lines = [clean_text(x) for x in left_cell.lines if clean_text(x)]
        right_lines = [clean_text(x) for x in right_cell.lines if clean_text(x)]
        if not left_lines and not right_lines:
            continue
        if not left_lines and right_lines:
            if out:
                out[-1][1] = clean_text(out[-1][1] + " " + " ".join(right_lines))
            else:
                malformed = True
                break
            continue
        if left_lines and not right_lines:
            malformed = True
            break
        if len(left_lines) == len(right_lines) and len(left_lines) > 1:
            for left_line, right_line in zip(left_lines, right_lines):
                out.append([left_line, right_line])
        else:
            out.append([_join_lines(left_lines, term=True), _join_lines(right_lines)])
    for term, definition in out:
        if term and definition:
            rows.append((term, definition))
        elif not term and not definition:
            continue
        else:
            malformed = True
            break
    return rows, malformed


def _details_rows(paragraphs: list[str], section_title: str) -> list[tuple[str, str]]:
    rows = []
    title_norm = _norm_term(section_title)
    for text in paragraphs:
        if _norm_term(text) == title_norm or re.fullmatch(r"\d{1,4}", text.strip()):
            continue
        parts = text.strip().split(None, 1)
        if len(parts) != 2:
            continue
        rows.append((clean_text(parts[0]), clean_text(parts[1])))
    return rows


def _block_rows(block: dict, pages: dict | list, section_title: str) -> list[tuple[str, str]]:
    page = int(block.get("page") or 0)
    if block["kind"] == "table":
        table: Table = block["table"]
        html_rows, malformed = _html_table_rows(table)
        pdf_rows = _best_pdf_rows(pages, page)
        if malformed or (pdf_rows and len(html_rows) < max(1, int(len(pdf_rows) * 0.8))):
            if pdf_rows:
                return pdf_rows
            if malformed:
                return []
        return html_rows
    pdf_rows = _best_pdf_rows(pages, page)
    if pdf_rows:
        return pdf_rows
    return _details_rows(block.get("paragraphs") or [], section_title)


def extract_glossary(doc_slug: str, sections: list[dict], pages: dict | list,
                     config: dict, contract_version: str) -> tuple[dict | None, dict]:
    audit = {"doc_slug": doc_slug, "notes": []}
    glossary_sections = [s for s in sections if is_glossary_section(s)]
    overrides = [o for o in config.get("glossary_overrides", []) if o["doc"] == doc_slug]
    if not glossary_sections:
        if overrides:
            first = overrides[0]
            raise GlossaryExtractionError(
                f"{doc_slug}: glossary_overrides entry for term {first['term']!r} "
                "cannot be applied because the document has no glossary section")
        return None, audit

    terms: list[dict] = []
    for section in glossary_sections:
        html = section.get("html") or ""
        if not html:
            continue
        for block in parse_blocks(html):
            page = int(block.get("page") or 0)
            for term, definition in _block_rows(block, pages, str(section.get("title") or "")):
                if not term.strip():
                    continue
                terms.append({
                    "term": clean_text(term),
                    "definition": clean_text(definition),
                    "source_page": page,
                })

    for override in overrides:
        wanted = _norm_term(override["term"])
        matches = [row for row in terms if _norm_term(row["term"]) == wanted]
        if len(matches) > 1:
            raise GlossaryExtractionError(
                f"{doc_slug}: glossary_overrides term {override['term']!r} matches "
                "more than one glossary row")
        if matches:
            matches[0]["term"] = clean_text(override["term"])
            matches[0]["definition"] = clean_text(override["definition"])
            matches[0]["source_page"] = override["source_page"]
        else:
            new_row = {
                "term": clean_text(override["term"]),
                "definition": clean_text(override["definition"]),
                "source_page": override["source_page"],
            }
            insert_at = next(
                (i for i, row in enumerate(terms)
                 if row["source_page"] > new_row["source_page"]),
                len(terms))
            terms.insert(insert_at, new_row)

    if not terms:
        return None, audit
    # Stable source-page order; ties keep their source order.
    terms = [row for _i, row in sorted(enumerate(terms),
                                       key=lambda pair: (pair[1]["source_page"], pair[0]))]
    return {
        "doc_slug": doc_slug,
        "contract_version": contract_version,
        "terms": [
            {"term": row["term"], "definition": row["definition"],
             "source_page": row["source_page"]}
            for row in terms
        ],
    }, audit


def render_glossary(content: dict) -> bytes:
    return (json.dumps(content, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
