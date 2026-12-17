"""Pure target/KPI table extraction and metric-key canonicalisation.

The extraction reads the published section HTML tables and confirms each cell
against the PDF text layer (`extract_pages` spans). A value is emitted only
when the cell has one unambiguous reading; otherwise the row keeps its source
citation with `value: null` and `confidence: low`. Curated `target_overrides`
fix a cited cell with evidence and published `confidence: high`.
"""
from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path

from steps.extract_targets_glossary.html_tables import Cell, Table, clean_text, parse_tables

TARGET_HEADING_RE = re.compile(
    r"(key\s+metrics?(?:\s+to\s+deliver)?|key\s+targets?|national\s+target|"
    r"targets?\s+(?:20\d{2}|for\s+20\d{2})|20\d{2}\s+kpis?|2030\s+kpi|"
    r"overview\s+of\s+emissions\s+targets?|abatement)",
    re.IGNORECASE,
)
ACTION_TABLE_RE = re.compile(
    r"(new\s+actions\s+to\s+support\s+delivery|action\s+number|"
    r"key\s+actions\s+to\s+deliver|actions?\s+for\s+20\d{2})",
    re.IGNORECASE,
)
GARBLED_NUMBER_RE = re.compile(r"(?<![\d,])\d{1,3}(?:,\d{3})+\d(?![\d,])")
YEAR_RE = re.compile(r"^(?P<year>(?:19|20)\d{2})\b")
RANGE_RE = re.compile(r"^(?P<start>(?:19|20)\d{2})\s*[-–—]\s*(?P<end>(?:19|20)\d{2})\b")
NUMBER_RE = re.compile(
    r"^\s*(?P<num>-?(?:\d{1,3}(?:,\d{3})*|\d+)(?:\.\d+)?)"
    r"\s*(?P<unit>%|[A-Za-zµ][A-Za-z0-9µ./]*)?\s*$"
)
VS_YEAR_RE = re.compile(r"\bvs\.?\s*((?:19|20)\d{2})\b", re.IGNORECASE)
KPI_UNIT = (r"%|GWh|MWh|TWh|kWh|GW|MW|kt|Mt|Kt|MtCO2(?:eq)?\.?|KtCO2(?:eq)?\.?|"
            r"dwellings|homes|tonnes|ha|kha|km|EVs|buses|vans|HGVs")
KPI_VALUE_RE = re.compile(
    rf"^\s*(?:(?:up to|at least|at most|additional)\s+)?"
    rf"(?P<num>-?(?:\d{{1,3}}(?:,\d{{3}})*|\d+)(?:\.\d+)?)\s*"
    rf"(?P<unit>{KPI_UNIT})(?=\s|$|[.,;:])",
    re.IGNORECASE,
)
NUMERIC_TOKEN_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
PLACEHOLDERS = {"", "-", "–", "—", "n/a", "na", "nil"}


class TargetExtractionError(ValueError):
    """A curated declaration/override cannot be applied to the document."""


def _norm_key(text: str) -> str:
    return clean_text(text).casefold()


def _kebab(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    key = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return key or "target"


def _page_text(pages: dict | list, page: int) -> str:
    record = pages.get(page) if isinstance(pages, dict) else None
    if record is None and isinstance(pages, list):
        record = next((p for p in pages if p.get("number") == page), None)
    if not isinstance(record, dict):
        return ""
    spans = record.get("spans") or []
    return clean_text(" ".join(str(s.get("text") or "") for s in spans))


def _cell_in_layer(cell_text: str, page_text: str) -> bool:
    wanted = _norm_key(cell_text)
    if not wanted:
        return False
    return wanted in _norm_key(page_text)


def _is_placeholder(text: str) -> bool:
    lowered = _norm_key(text)
    return lowered in PLACEHOLDERS or lowered.startswith("n/a")


def _parse_value(text: str, header_unit: str | None = None):
    """Return (value, unit, reading): reading is clean|ambiguous|placeholder."""
    if _is_placeholder(text):
        return None, None, "placeholder"
    if GARBLED_NUMBER_RE.search(text):
        return None, None, "ambiguous"
    # More than one numeric token or a range is not one unambiguous value.
    if re.search(r"(?:19|20)\d{2}\s*[-–—]\s*(?:19|20)\d{2}", text):
        return None, None, "ambiguous"
    if re.search(r"\d\s*[-–—]\s*\d", text):
        return None, None, "ambiguous"
    match = NUMBER_RE.fullmatch(text)
    if not match:
        return None, None, "ambiguous"
    token = match.group("num")
    if "," in token:
        # Validate thousands grouping (the regex already enforces it, but a
        # glued footnote digit like 280,0006 reaches here only as 280,000 + 6
        # and the fullmatch would fail; keep this defensive check explicit).
        if not re.fullmatch(r"-?\d{1,3}(?:,\d{3})*(?:\.\d+)?", token):
            return None, None, "ambiguous"
    number = float(token.replace(",", ""))
    value = int(number) if number.is_integer() and "." not in token else number
    unit = clean_text(match.group("unit") or "") or (clean_text(header_unit) if header_unit else None)
    return value, unit, "clean"


def _parse_kpi_value(text: str):
    """Parse a target quantity from a descriptive KPI cell.

    Only a single number followed by a known unit token counts as clean
    (leading "Up to"/"At least" wording is kept in `metric`). A garbled,
    ranged or multi-number cell returns ambiguous and keeps value null.
    """
    if _is_placeholder(text):
        return None, None, "placeholder"
    if GARBLED_NUMBER_RE.search(text):
        return None, None, "ambiguous"
    if len(NUMERIC_TOKEN_RE.findall(text)) != 1:
        return None, None, "ambiguous"
    match = KPI_VALUE_RE.search(text)
    if not match:
        return None, None, "ambiguous"
    token = match.group("num")
    number = float(token.replace(",", ""))
    value = int(number) if number.is_integer() and "." not in token else number
    return value, match.group("unit"), "clean"


def _header_unit(text: str) -> str | None:
    lower = text.casefold()
    if "abatement" in lower:
        tail = lower.split("abatement", 1)[1]
        tail = re.sub(r"\([^)]*\)", " ", tail)
        tail = re.sub(r"\d+", " ", tail)
        tail = clean_text(tail)
        if "mtco" in tail:
            return "MtCO2 eq."
        if tail:
            return tail
        return None
    if "mtco" in lower:
        return "MtCO2 eq."
    return None


def _metric_header(text: str) -> bool:
    return _norm_key(text) in {
        "metric", "metric name", "target", "targets", "target name",
        "indicator", "measure", "theme", "national target", "kpi",
    }


def _is_year_header(text: str) -> bool:
    return bool(YEAR_RE.match(clean_text(text)) or RANGE_RE.match(clean_text(text)))


def _section_key(section: dict) -> str:
    if section.get("key"):
        return str(section["key"])
    return f"{section.get('chapter', '')}/{section.get('slug', '')}"


def _section_label(section: dict) -> str:
    return str(section.get("chapter_title") or section.get("title") or section.get("chapter") or "")


def _sector_map():
    try:
        actions_pipeline = Path(__file__).resolve().parents[3] / "actions_pipeline"
        if str(actions_pipeline) not in sys.path:
            sys.path.append(str(actions_pipeline))
        from cap_sectors import SectorMap  # pyright: ignore[reportMissingImports]
        return SectorMap()
    except Exception:
        return None


def _audit_note(audit: dict, error_type: str, message: str, context: dict | None = None):
    audit.setdefault("notes", []).append({
        "error_type": error_type, "error_message": message,
        "context": context or {},
    })


def _decl_matches_table(decl: dict, table: Table) -> bool:
    if decl.get("source_pages") is not None:
        if table.page not in decl["source_pages"]:
            return False
        return bool(table.caption or table.heading or not table.caption)
    wanted = _norm_key(decl["source_table"])
    return bool(wanted and (wanted in _norm_key(table.caption)
                            or wanted in _norm_key(table.heading)))


def _selected_tables(doc_slug: str, sections: list[dict], config: dict) -> list[dict]:
    declarations = [d for d in config.get("target_tables", []) if d["doc"] == doc_slug]
    selected = []
    matched_decls = set()
    for section_index, section in enumerate(sections):
        tables = parse_tables(section.get("html") or "")
        previous_candidate = False
        previous_label = None
        for table in tables:
            key = (section_index, table.ordinal)
            row_texts = table.row_texts()
            header = row_texts[0] if row_texts else []
            joined = " ".join([table.caption, table.heading,
                               *[" ".join(r) for r in row_texts[:3]]])
            if ACTION_TABLE_RE.search(joined):
                previous_candidate = False
                previous_label = None
                continue
            label = None
            if declarations:
                for decl_index, decl in enumerate(declarations):
                    if _section_key(section) != decl["section"]:
                        continue
                    if _decl_matches_table(decl, table):
                        label = decl["source_table"]
                        matched_decls.add(decl_index)
                        break
                if label is None and not table.caption and previous_label:
                    label = previous_label
            else:
                if (TARGET_HEADING_RE.search(table.caption or "")
                        or TARGET_HEADING_RE.search(table.heading or "")
                        or (previous_candidate and not table.caption
                            and any(re.search(r"\b(19|20)\d{2}\b.*(kpi|abatement)",
                                              " ".join(h), re.IGNORECASE) for h in header))):
                    label = (table.caption or table.heading
                             or f"Page {table.page} table {table.ordinal}")
            previous_candidate = label is not None
            previous_label = label
            if label is not None:
                if key in [*[ (it["section_index"], it["table"].ordinal) for it in selected ]]:
                    raise TargetExtractionError(
                        f"{doc_slug}: table on page {table.page} in "
                        f"{_section_key(section)} is matched by more than one declaration")
                selected.append({
                    "section": section, "section_index": section_index,
                    "section_key": _section_key(section), "table": table, "label": label,
                })
    if declarations:
        for index, decl in enumerate(declarations):
            if index not in matched_decls:
                raise TargetExtractionError(
                    f"{doc_slug}: target_tables declaration {decl['source_table']!r} in "
                    f"{decl['section']} matched no table")
    return selected

def _explicit_columns(headers: list[str]) -> dict | None:
    lower = [_norm_key(h) for h in headers]
    metric_idx = next((i for i, h in enumerate(lower) if _metric_header(h)), None)
    value_idx = next((i for i, h in enumerate(lower)
                      if h in {"value", "target value", "metric value"}), None)
    if metric_idx is None or value_idx is None:
        return None
    year_idx = next((i for i, h in enumerate(lower) if h in {"year", "target year"}), None)
    unit_idx = next((i for i, h in enumerate(lower) if h == "unit"), None)
    baseline_year_idx = next(
        (i for i, h in enumerate(lower) if h in {"baseline year", "baseline_year"}), None)
    baseline_value_idx = next(
        (i for i, h in enumerate(lower) if h in {"baseline value", "baseline_value"}), None)
    sector_idx = next((i for i, h in enumerate(lower) if h == "sector"), None)
    return {
        "metric": metric_idx, "value": value_idx, "year": year_idx, "unit": unit_idx,
        "baseline_year": baseline_year_idx, "baseline_value": baseline_value_idx,
        "sector": sector_idx,
    }


def _wide_groups(headers: list[str]) -> list[dict]:
    groups: dict[tuple, dict] = {}
    order: list[tuple] = []
    metric_idx = next((i for i, h in enumerate(headers) if _metric_header(h)), None)
    for index, header in enumerate(headers):
        text = clean_text(header)
        lower = text.casefold()
        if _metric_header(text):
            continue
        range_match = RANGE_RE.match(text)
        year_match = YEAR_RE.match(text)
        if range_match:
            year = None
            rest = clean_text(text[range_match.end():])
            key = ("range", index)
        elif year_match:
            year = int(year_match.group("year"))
            rest = clean_text(text[year_match.end():])
            key = (year,)
        else:
            continue
        rest_lower = rest.casefold()
        if "measure" in rest_lower.strip() or rest_lower.strip().startswith("measures"):
            continue
        if "kpi" in rest_lower:
            kind = "kpi"
        elif ("abatement" in rest_lower
              or "emissions reduction target" in rest_lower
              or not rest_lower):
            kind = "value"
        elif re.fullmatch(r"targets?", rest_lower.strip()):
            kind = "value"
        else:
            continue
        if key not in groups:
            groups[key] = {
                "year": year, "kpi_idx": None, "value_idx": None,
                "first_index": index, "kpi_header": "", "value_header": "",
                "header_unit": None, "baseline_year": None,
            }
            order.append(key)
        group = groups[key]
        if kind == "kpi":
            group["kpi_idx"] = index
            group["kpi_header"] = text
        else:
            group["value_idx"] = index
            group["value_header"] = text
            group["header_unit"] = _header_unit(text)
            vs = VS_YEAR_RE.search(text)
            if vs:
                group["baseline_year"] = int(vs.group(1))
    return [groups[k] for k in sorted(order, key=lambda k: groups[k]["first_index"])]


def _cell_at(row: list[Cell], index: int | None) -> str:
    if index is None or index >= len(row):
        return ""
    return row[index].text


def _explicit_rows(table: Table, columns: dict, section: dict, page_texts: dict,
                   doc_slug: str, audit: dict, sector: str | None,
                   table_order: int) -> list[dict]:
    headers = table.row_texts()[0] if table.rows else []
    rows = []
    for row_index, row in enumerate(table.rows[1:], start=1):
        metric = _cell_at(row, columns["metric"])
        if not metric:
            continue
        raw_year = _cell_at(row, columns["year"]) if columns["year"] is not None else ""
        year = int(raw_year) if re.fullmatch(r"(?:19|20)\d{2}", raw_year.strip()) else None
        value_text = _cell_at(row, columns["value"])
        unit_text = _cell_at(row, columns["unit"]) if columns["unit"] is not None else ""
        value, unit, reading = _parse_value(value_text, unit_text or None)
        page = table.page
        layer_ok = _cell_in_layer(value_text, page_texts.get(page, ""))
        if reading == "clean" and layer_ok:
            confidence = "high"
        else:
            value, confidence = None, "low"
            if reading == "clean" and not layer_ok:
                _audit_note(audit, "TargetCellNotInTextLayer",
                            "cell has no single text-layer reading; value set null",
                            {"doc_slug": doc_slug, "source_table": table.caption or table.heading,
                             "source_cell": f"{metric} · {headers[columns['value']]}"})
        def int_or_none(idx):
            raw = _cell_at(row, idx) if idx is not None else ""
            return int(raw) if re.fullmatch(r"-?\d+", raw.strip()) else None
        def num_or_none(idx):
            raw = _cell_at(row, idx) if idx is not None else ""
            match = re.fullmatch(r"-?(?:\d{1,3}(?:,\d{3})*|\d+)(?:\.\d+)?", raw.strip())
            if not match:
                return None
            number = float(raw.strip().replace(",", ""))
            return int(number) if number.is_integer() else number
        row_sector = sector
        if columns["sector"] is not None:
            explicit_sector = _cell_at(row, columns["sector"])
            if explicit_sector:
                row_sector = explicit_sector
        rows.append({
            "metric": metric,
            "metric_key": "", "sector": row_sector, "year": year,
            "value": value, "unit": unit,
            "baseline_year": int_or_none(columns["baseline_year"]),
            "baseline_value": num_or_none(columns["baseline_value"]),
            "source_cell": f"{metric} · {headers[columns['value']]}",
            "source_table": table.caption or table.heading or f"Page {page} table {table.ordinal}",
            "source_page": page, "confidence": confidence,
            "_table_order": table_order, "_row_order": row_index, "_col_order": 0,
            "_evidence_text": value_text,
        })
    return rows


def _malformed_header(headers: list[str]) -> bool:
    """A merged/split header cell makes column alignment unreliable."""
    for header in headers:
        lower = header.casefold()
        if "kpi" in lower and "abatement" in lower:
            return True
        without_ranges = re.sub(
            r"\b(?:19|20)\d{2}\s*[-–—]\s*(?:19|20)\d{2}\b", "", header)
        without_ranges = re.sub(r"\bvs\.?\s*(?:19|20)\d{2}\b", "",
                                without_ranges, flags=re.IGNORECASE)
        years = re.findall(r"\b(?:19|20)\d{2}\b", without_ranges)
        if len(years) > 1:
            return True
    return False


def _wide_rows(table: Table, groups: list[dict], section: dict, page_texts: dict,
               doc_slug: str, audit: dict, sector: str | None,
               table_order: int) -> list[dict]:
    headers = table.row_texts()[0] if table.rows else []
    malformed = _malformed_header(headers)
    metric_col = next((i for i, h in enumerate(headers) if _metric_header(h)), None)
    if metric_col is None and headers:
        metric_col = 0
    rows = []
    current_label = ""
    for row_index, row in enumerate(table.rows[1:], start=1):
        nonempty = [(i, c) for i, c in enumerate(row) if c.text]
        if len(nonempty) == 1 and nonempty[0][0] == 0 and metric_col == 0 and not any(
                g["value_idx"] is not None and _cell_at(row, g["value_idx"]) for g in groups):
            current_label = nonempty[0][1].text
            continue
        row_label = _cell_at(row, metric_col)
        if row_label:
            current_label = row_label
        label = row_label or current_label
        for col_order, group in enumerate(groups):
            kpi_text = _cell_at(row, group["kpi_idx"]) if group["kpi_idx"] is not None else ""
            value_text = (_cell_at(row, group["value_idx"])
                          if group["value_idx"] is not None else "")
            if group["kpi_idx"] is not None:
                if not kpi_text and not value_text:
                    continue
                metric = kpi_text or row_label
                if not metric:
                    continue
                source_label = row_label or metric
                # The target quantity is the KPI cell itself; the separate
                # "abatement" column is not this schema's target value.
                value_text_for_parse = kpi_text
                value, unit, reading = _parse_kpi_value(kpi_text)
                layer_ok = _cell_in_layer(kpi_text or row_label,
                                          page_texts.get(table.page, ""))
                source_header = group["kpi_header"]
            else:
                if not value_text:
                    continue
                metric = label
                if not metric:
                    continue
                source_label = metric
                value_text_for_parse = value_text
                value, unit, reading = _parse_value(value_text, group["header_unit"])
                layer_ok = _cell_in_layer(value_text, page_texts.get(table.page, ""))
                source_header = group["value_header"] or headers[group["value_idx"]]
            if reading == "placeholder":
                continue
            if malformed:
                reading = "ambiguous"
            if reading == "clean" and layer_ok:
                confidence = "high"
            else:
                value, confidence = None, "low"
            source_cell = f"{source_label} · {source_header}"
            rows.append({
                "metric": clean_text(metric),
                "metric_key": "", "sector": sector, "year": group["year"],
                "value": value, "unit": unit,
                "baseline_year": group["baseline_year"],
                "baseline_value": None,
                "source_cell": source_cell,
                "source_table": table.caption or table.heading or f"Page {table.page} table {table.ordinal}",
                "source_page": table.page, "confidence": confidence,
                "_table_order": table_order, "_row_order": row_index,
                "_col_order": col_order, "_evidence_text": value_text_for_parse,
            })
    return rows


def _metric_key(metric: str, doc_slug: str, sector: str | None,
                aliases: list[dict]):
    wanted = _norm_key(metric)
    matches = []
    for index, alias in enumerate(aliases):
        if _norm_key(alias["raw"]) != wanted:
            continue
        if alias.get("doc") is not None and alias["doc"] != doc_slug:
            continue
        if alias.get("sector") is not None and alias["sector"] != sector:
            continue
        score = (1 if alias.get("doc") else 0) + (1 if alias.get("sector") else 0)
        matches.append((score, -index, alias["metric_key"]))
    if matches:
        matches.sort(reverse=True)
        return matches[0][2], True
    return _kebab(metric), False


def _table_matches(override_table: str, row_table: str) -> bool:
    left, right = _norm_key(override_table), _norm_key(row_table)
    return left == right or right.startswith(left) or left.startswith(right)


def _row_matches_override(row: dict, override: dict) -> bool:
    return (
        row["source_page"] == override["source_page"]
        and _table_matches(override["source_table"], row["source_table"])
        and _norm_key(override["source_cell"]) == _norm_key(row["source_cell"])
    )


def extract_targets(doc_slug: str, sections: list[dict], pages: dict | list,
                    config: dict, contract_version: str) -> tuple[dict | None, dict]:
    """Return (`targets.json` content or None, audit record) for one document."""
    audit = {"doc_slug": doc_slug, "fallback_metric_keys": [], "notes": []}
    selected = _selected_tables(doc_slug, sections, config)
    if not selected:
        return None, audit
    sector_map = _sector_map()
    if sector_map is None:
        _audit_note(audit, "CapSectorsUnavailable",
                    "cap-sectors vocabulary not importable; sector is null", {"doc_slug": doc_slug})
    page_texts = {}
    rows: list[dict] = []
    for table_order, item in enumerate(selected):
        section = item["section"]
        table = item["table"]
        section_sector = None
        if sector_map is not None:
            for candidate in (_section_label(section), str(section.get("title") or ""),
                              str(section.get("chapter_title") or "")):
                if candidate:
                    section_sector = sector_map.for_heading(candidate)
                    if section_sector:
                        break
            if section_sector is None:
                _audit_note(audit, "UnknownTargetSector",
                            "no cap-sectors heading match for section; sector is null",
                            {"doc_slug": doc_slug, "section": item["section_key"],
                             "heading": _section_label(section)})
        page = table.page
        if page not in page_texts:
            page_texts[page] = _page_text(pages, page)
        headers = table.row_texts()[0] if table.rows else []
        explicit = _explicit_columns(headers)
        if explicit is not None:
            produced = _explicit_rows(table, explicit, section, page_texts, doc_slug,
                                      audit, section_sector, table_order)
        else:
            groups = _wide_groups(headers)
            produced = _wide_rows(table, groups, section, page_texts, doc_slug,
                                  audit, section_sector, table_order)
        for row in produced:
            row["source_table"] = item["label"]
        rows.extend(produced)

    # Apply curated overrides; every override must target exactly one row.
    for override in [o for o in config.get("target_overrides", []) if o["doc"] == doc_slug]:
        matches = [row for row in rows if _row_matches_override(row, override)]
        if not matches:
            raise TargetExtractionError(
                f"{doc_slug}: target_overrides entry for {override['source_table']!r} "
                f"cell {override['source_cell']!r} on page {override['source_page']} "
                "matched no extracted row")
        if len(matches) > 1:
            raise TargetExtractionError(
                f"{doc_slug}: target_overrides entry for {override['source_table']!r} "
                f"cell {override['source_cell']!r} on page {override['source_page']} "
                "matched more than one row")
        row = matches[0]
        for field in ("value", "unit", "metric", "year", "baseline_year", "baseline_value"):
            if field in override:
                row[field] = override[field]
        row["confidence"] = "high"

    if not rows:
        return None, audit

    rows.sort(key=lambda r: (r["_table_order"], r["_row_order"], r["_col_order"]))
    aliases = config.get("metric_aliases", [])
    fallback_seen = set()
    targets = []
    for row in rows:
        key, matched = _metric_key(row["metric"], doc_slug, row["sector"], aliases)
        row["metric_key"] = key
        if not matched:
            marker = (key, row["metric"], doc_slug)
            if marker not in fallback_seen:
                fallback_seen.add(marker)
                audit["fallback_metric_keys"].append({
                    "doc_slug": doc_slug, "metric": row["metric"], "metric_key": key,
                })
        targets.append({
            "metric": row["metric"],
            "metric_key": row["metric_key"],
            "sector": row["sector"],
            "year": row["year"],
            "value": row["value"],
            "unit": row["unit"],
            "baseline_year": row["baseline_year"],
            "baseline_value": row["baseline_value"],
            "source_cell": row["source_cell"],
            "source_table": row["source_table"],
            "source_page": row["source_page"],
            "confidence": row["confidence"],
        })
    return {
        "doc_slug": doc_slug,
        "contract_version": contract_version,
        "targets": targets,
    }, audit


def render_targets(content: dict) -> bytes:
    """Deterministic targets.json bytes: fixed insertion order, indent 2, newline."""
    import json
    return (json.dumps(content, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
