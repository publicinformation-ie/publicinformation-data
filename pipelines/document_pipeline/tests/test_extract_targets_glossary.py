import json

import pytest

from steps.extract_targets_glossary.targets import (
    TargetExtractionError,
    extract_targets,
    render_targets,
)

DOC = "climate-action-plan-2024"


def _section(html, chapter="electricity", title="Electricity", slug="overview",
             chapter_title="Electricity"):
    return {
        "key": f"{chapter}/{slug}", "chapter": chapter, "chapter_title": chapter_title,
        "slug": slug, "title": title, "file": f"sections/{chapter}/{slug}.html",
        "source_pages": [40, 41], "order": 1, "html": html,
    }


def _pages(texts, page=40):
    spans = [{"text": text, "bbox": [0, i * 10, 10, i * 10 + 5], "block": i,
              "line": 0, "span": 0} for i, text in enumerate(texts)]
    return {page: {"number": page, "spans": spans, "tables": []}}


def _config(**kw):
    out = {"reviewed_on": None, "metric_aliases": [], "target_tables": [],
           "target_overrides": [], "glossary_overrides": []}
    out.update(kw)
    return out


EXPLICIT = """
<table data-page="40"><caption>Table 3.1 – Key Targets</caption>
<tr><th>Metric</th><th>Year</th><th>Value</th><th>Unit</th>
<th>Baseline year</th><th>Baseline value</th></tr>
<tr><td>Heat pumps installed</td><td>2030</td><td>280,000</td><td>dwellings</td>
<td>2025</td><td>170,000</td></tr>
<tr><td>Retrofit</td><td></td><td>500,000</td><td></td><td></td><td></td></tr>
<tr><td>Garbled heat pumps</td><td>2030</td><td>280,0006</td><td>dwellings</td>
<td></td><td></td></tr>
</table>
"""
EXPLICIT_TEXTS = [
    "Table 3.1 – Key Targets", "Heat pumps installed", "280,000", "dwellings",
    "170,000", "Retrofit", "500,000", "Garbled heat pumps", "280,0006",
]


def test_clean_garbled_missing_and_deterministic_target_rows():
    content, audit = extract_targets(
        DOC, [_section(EXPLICIT)], _pages(EXPLICIT_TEXTS), _config(), "3.6.0")
    rows = content["targets"]
    assert [r["metric"] for r in rows] == [
        "Heat pumps installed", "Retrofit", "Garbled heat pumps"]
    clean = rows[0]
    assert clean == {
        "metric": "Heat pumps installed",
        "metric_key": "heat-pumps-installed",
        "sector": "electricity",
        "year": 2030,
        "value": 280000,
        "unit": "dwellings",
        "baseline_year": 2025,
        "baseline_value": 170000,
        "source_cell": "Heat pumps installed · Value",
        "source_table": "Table 3.1 – Key Targets",
        "source_page": 40,
        "confidence": "high",
    }
    missing = rows[1]
    assert missing["year"] is None
    assert missing["baseline_year"] is None and missing["baseline_value"] is None
    assert missing["value"] == 500000 and missing["confidence"] == "high"
    garbled = rows[2]
    assert garbled["value"] is None
    assert garbled["confidence"] == "low"
    assert garbled["source_table"] == "Table 3.1 – Key Targets"
    assert garbled["source_cell"] == "Garbled heat pumps · Value"
    assert garbled["source_page"] == 40
    # Building twice from the same inputs gives identical bytes.
    again, _ = extract_targets(
        DOC, [_section(EXPLICIT)], _pages(EXPLICIT_TEXTS), _config(), "3.6.0")
    assert render_targets(content) == render_targets(again)
    # Fallback keys are listed in the audit, never silently hidden.
    assert {a["metric_key"] for a in audit["fallback_metric_keys"]} >= {
        "heat-pumps-installed", "retrofit", "garbled-heat-pumps"}


def test_a_clean_cell_without_a_text_layer_reading_is_low_and_null():
    content, _ = extract_targets(
        DOC, [_section(EXPLICIT)], _pages(["Heat pumps installed", "Retrofit"]),
        _config(), "3.6.0")
    assert content["targets"][0]["value"] is None
    assert content["targets"][0]["confidence"] == "low"


def test_target_override_fixes_a_garbled_cell_with_evidence():
    override = {
        "doc": DOC, "source_table": "Table 3.1",
        "source_cell": "Garbled heat pumps · Value", "source_page": 40,
        "value": 280000, "unit": "dwellings", "metric": "Heat pumps installed 2030",
        "evidence": "PDF p.40 text: 280,000 dwellings", "reviewed_on": "2026-12-17",
    }
    content, _ = extract_targets(
        DOC, [_section(EXPLICIT)], _pages(EXPLICIT_TEXTS),
        _config(target_overrides=[override]), "3.6.0")
    fixed = next(r for r in content["targets"]
                 if r["source_cell"] == "Garbled heat pumps · Value")
    assert fixed["metric"] == "Heat pumps installed 2030"
    assert fixed["value"] == 280000
    assert fixed["confidence"] == "high"
    assert fixed["source_cell"] == "Garbled heat pumps · Value"
    assert fixed["source_table"] == "Table 3.1 – Key Targets"
    assert fixed["source_page"] == 40


def test_override_for_a_missing_cell_is_fatal():
    override = {
        "doc": DOC, "source_table": "Table 3.1", "source_cell": "No such cell",
        "source_page": 40, "value": 1, "evidence": "x", "reviewed_on": "2026-12-17",
    }
    with pytest.raises(TargetExtractionError, match="No such cell"):
        extract_targets(DOC, [_section(EXPLICIT)], _pages(EXPLICIT_TEXTS),
                        _config(target_overrides=[override]), "3.6.0")


def test_metric_alias_uses_sector_context_and_keeps_edition_wording():
    html = """
<table data-page="40"><caption>Table 3.1 – Key Targets</caption>
<tr><th>Metric</th><th>Year</th><th>Value</th><th>Unit</th></tr>
<tr><td>Installed capacity</td><td>2030</td><td>250</td><td>MW</td></tr>
<tr><td>Mystery new target</td><td>2030</td><td>10</td><td>%</td></tr>
</table>
"""
    config = _config(metric_aliases=[{
        "raw": "Installed capacity", "sector": "electricity",
        "doc": None, "metric_key": "installed-capacity",
        "reason": "same metric wording",
    }])
    content, audit = extract_targets(
        DOC, [_section(html)], _pages(["Installed capacity", "250", "MW",
                                       "Mystery new target", "10", "%"]),
        config, "3.6.0")
    rows = content["targets"]
    assert rows[0]["metric"] == "Installed capacity"
    assert rows[0]["metric_key"] == "installed-capacity"
    assert rows[1]["metric"] == "Mystery new target"
    assert rows[1]["metric_key"] == "mystery-new-target"
    assert audit["fallback_metric_keys"] == [{
        "doc_slug": DOC, "metric": "Mystery new target",
        "metric_key": "mystery-new-target",
    }]

    wrong_context = _config(metric_aliases=[{
        "raw": "Installed capacity", "sector": "transport", "doc": None,
        "metric_key": "installed-capacity", "reason": "wrong sector",
    }])
    content2, audit2 = extract_targets(
        DOC, [_section(html)], _pages(["Installed capacity", "250", "MW",
                                       "Mystery new target", "10", "%"]),
        wrong_context, "3.6.0")
    assert content2["targets"][0]["metric_key"] == "installed-capacity"
    # The fallback is still deterministic; the sector mismatch did not alias
    # the second row and the audit lists it.
    assert any(a["metric_key"] == "mystery-new-target"
               for a in audit2["fallback_metric_keys"])


def test_wide_year_table_parses_clean_value_and_garble_in_kpi_cell():
    html = """
<table data-page="40"><caption>Table 4.1 – Key Targets</caption>
<tr><th>National Target</th><th>2030</th></tr>
<tr><td>Renewable Electricity Share</td><td>80%</td></tr>
</table>
<table data-page="41"><caption>Table 4.2 – Key Metrics</caption>
<tr><th>Theme</th><th>2030 KPI</th><th>2030 abatement MtCO2 eq.</th></tr>
<tr><td>Standards</td><td>280,0006 new dwellings</td><td>0.4</td></tr>
</table>
"""
    pages = _pages(["Renewable Electricity Share", "80%"], page=40)
    pages[41] = _pages(["Standards", "280,0006 new dwellings", "0.4"], page=41)[41]
    content, _ = extract_targets(
        DOC, [_section(html)], pages, _config(), "3.6.0")
    rows = content["targets"]
    assert rows[0]["metric"] == "Renewable Electricity Share"
    assert rows[0]["year"] == 2030 and rows[0]["value"] == 80
    assert rows[0]["unit"] == "%" and rows[0]["confidence"] == "high"
    assert rows[1]["metric"] == "280,0006 new dwellings"
    assert rows[1]["value"] is None and rows[1]["confidence"] == "low"
    assert rows[1]["source_cell"] == "Standards · 2030 KPI"


def test_descriptive_kpi_cell_with_one_number_and_unit_is_high():
    html = """
<table data-page="40"><caption>Table 4.3 – Key Metrics</caption>
<tr><th>Theme</th><th>2030 KPI</th><th>2030 abatement MtCO2 eq.</th></tr>
<tr><td>Heating</td><td>Up to 2.5 TWh of district heating</td><td>0.6</td></tr>
</table>
"""
    pages = _pages(["Heating", "Up to 2.5 TWh of district heating", "0.6"], page=40)
    content, _ = extract_targets(DOC, [_section(html)], pages, _config(), "3.6.0")
    row = content["targets"][0]
    assert row["metric"] == "Up to 2.5 TWh of district heating"
    assert row["value"] == 2.5 and row["unit"] == "TWh"
    assert row["confidence"] == "high"
    assert row["source_cell"] == "Heating · 2030 KPI"


from steps.extract_targets_glossary.glossary import (  # noqa: E402
    GlossaryExtractionError,
    extract_glossary,
    render_glossary,
)


def _glossary_section(html, title="Glossary of Acronyms", slug="overview",
                      chapter="glossary-of-acronyms"):
    return {
        "key": f"{chapter}/{slug}", "chapter": chapter, "chapter_title": title,
        "slug": slug, "title": title, "source_pages": [10, 11], "order": 2,
        "file": f"sections/{chapter}/{slug}.html", "html": html,
    }


GLOSSARY_HTML = """
<table data-page="10"><tbody>
<tr><th>AA</th><th>Appropriate Assessment</th></tr>
<tr><td>ACRES</td><td>Agri-Climate<br>Rural Environment Scheme</td></tr>
<tr><td>COP28<br>COVID-19</td><td>28th Conference of the Parties<br>SARS-CoV-2</td></tr>
<tr><td></td><td>Continuation text</td></tr>
</tbody></table>
<table data-page="11"><tbody>
<tr><td>BE</td><td>Built Environment</td></tr>
</tbody></table>
"""


def test_glossary_extraction_keeps_source_order_and_line_continuations():
    content, _ = extract_glossary(
        DOC, [_glossary_section(GLOSSARY_HTML)], {}, _config(), "3.6.0")
    assert content["doc_slug"] == DOC
    assert content["contract_version"] == "3.6.0"
    assert content["terms"] == [
        {"term": "AA", "definition": "Appropriate Assessment", "source_page": 10},
        {"term": "ACRES",
         "definition": "Agri-Climate Rural Environment Scheme", "source_page": 10},
        {"term": "COP28", "definition": "28th Conference of the Parties",
         "source_page": 10},
        {"term": "COVID-19", "definition": "SARS-CoV-2 Continuation text",
         "source_page": 10},
        {"term": "BE", "definition": "Built Environment", "source_page": 11},
    ]
    again, _ = extract_glossary(
        DOC, [_glossary_section(GLOSSARY_HTML)], {}, _config(), "3.6.0")
    assert render_glossary(content) == render_glossary(again)


def test_document_with_no_glossary_section_publishes_no_file():
    content, _ = extract_glossary(
        DOC, [_section("<p>No glossary here.</p>")], {}, _config(), "3.6.0")
    assert content is None


def test_glossary_override_fixes_and_adds_terms_without_changing_source_html():
    html = GLOSSARY_HTML
    override_fix = {
        "doc": DOC, "term": "ACRES",
        "definition": "Agri-Climate Rural Environment Scheme (fixed)",
        "source_page": 10, "evidence": "PDF p.10", "reviewed_on": "2026-12-17",
    }
    override_add = {
        "doc": DOC, "term": "ZZ", "definition": "Added definition",
        "source_page": 11, "evidence": "PDF p.11", "reviewed_on": "2026-12-17",
    }
    before = html
    content, _ = extract_glossary(
        DOC, [_glossary_section(html)], {},
        _config(glossary_overrides=[override_fix, override_add]), "3.6.0")
    assert html == before
    rows = {row["term"]: row for row in content["terms"]}
    assert rows["ACRES"]["definition"] == "Agri-Climate Rural Environment Scheme (fixed)"
    assert rows["ZZ"] == {"term": "ZZ", "definition": "Added definition",
                          "source_page": 11}
    assert [t["term"] for t in content["terms"]][-2:] == ["BE", "ZZ"]


def test_glossary_override_without_a_glossary_section_is_fatal():
    override = {
        "doc": DOC, "term": "ZZ", "definition": "x", "source_page": 1,
        "evidence": "x", "reviewed_on": "2026-12-17",
    }
    with pytest.raises(GlossaryExtractionError, match="no glossary section"):
        extract_glossary(
            DOC, [_section("<p>No glossary</p>")], {}, 
            _config(glossary_overrides=[override]), "3.6.0")


from steps.extract_targets_glossary.aliases import (  # noqa: E402
    build_term_aliases,
    render_term_aliases,
)


def test_term_aliases_shape_order_and_deterministic_bytes():
    config = {
        "reviewed_on": "2026-12-17",
        "aliases": [
            {"key": "private-wires", "kind": "term", "metric_key": None,
             "terms": [
                 {"doc_slug": "climate-action-plan-2026-2027",
                  "term": "privately owned electricity wires", "note": "later"},
                 {"doc_slug": "climate-action-plan-2024",
                  "term": "Private wires", "note": "earlier"},
             ]},
            {"key": "installed-capacity-words", "kind": "metric",
             "metric_key": "installed-capacity",
             "terms": [
                 {"doc_slug": "climate-action-plan-2024",
                  "term": "installed capacity", "note": ""},
                 {"doc_slug": "climate-action-plan-2026-2027",
                  "term": "per year", "note": ""},
             ]},
        ],
    }
    editions = [
        {"doc_slug": "climate-action-plan-2024", "published_date": "2023-12-20"},
        {"doc_slug": "climate-action-plan-2026-2027",
         "published_date": "2026-12-16"},
    ]
    content = build_term_aliases(config, editions, "3.6.0")
    assert list(content) == ["series", "contract_version", "reviewed_on", "aliases"]
    assert content["series"] == "climate-action-plan"
    assert content["contract_version"] == "3.6.0"
    assert content["reviewed_on"] == "2026-12-17"
    terms = content["aliases"][0]["terms"]
    assert [t["doc_slug"] for t in terms] == [
        "climate-action-plan-2024", "climate-action-plan-2026-2027"]
    assert terms[0] == {"doc_slug": "climate-action-plan-2024",
                        "term": "Private wires", "note": "earlier"}
    assert content["aliases"][1]["kind"] == "metric"
    assert content["aliases"][1]["metric_key"] == "installed-capacity"
    again = build_term_aliases(config, editions, "3.6.0")
    assert render_term_aliases(content) == render_term_aliases(again)


from pathlib import Path  # noqa: E402

from steps.extract_targets_glossary import process as step  # noqa: E402


def _setup_process(tmp_path):
    documents = [
        {"doc_slug": "climate-action-plan-2024", "policy_id": "climate-action-plan",
         "policy_role": "primary", "role": "plan", "published_date": "2023-12-20"},
        {"doc_slug": "climate-action-plan-2026-2027",
         "policy_id": "climate-action-plan", "policy_role": "primary",
         "role": "plan", "published_date": "2026-12-16"},
    ]
    fetched = {
        "climate-action-plan-2024": {"doc_slug": "climate-action-plan-2024",
                                      "published_date": "2023-12-20"},
        "climate-action-plan-2026-2027": {"doc_slug": "climate-action-plan-2026-2027",
                                           "published_date": "2026-12-16"},
    }
    assemble = tmp_path / "assemble_html"
    records = []
    html_by_doc = {
        "climate-action-plan-2024": (EXPLICIT, GLOSSARY_HTML),
        "climate-action-plan-2026-2027": (
            '<table data-page="40"><caption>Table 3.1 – Key Targets</caption>'
            '<tr><th>Metric</th><th>Year</th><th>Value</th><th>Unit</th></tr>'
            '<tr><td>Heat pumps installed</td><td>2030</td><td>300,000</td>'
            '<td>dwellings</td></tr></table>',
            GLOSSARY_HTML),
    }
    for slug, (targets_html, glossary_html) in html_by_doc.items():
        bundle = assemble / "bundles" / slug
        (bundle / "sections" / "electricity").mkdir(parents=True, exist_ok=True)
        (bundle / "sections" / "electricity" / "overview.html").write_text(
            targets_html, encoding="utf-8")
        (bundle / "sections" / "glossary-of-acronyms").mkdir(
            parents=True, exist_ok=True)
        (bundle / "sections" / "glossary-of-acronyms" / "overview.html").write_text(
            glossary_html, encoding="utf-8")
        records.append({
            "doc_slug": slug, "publishable": True, "bundle_dir": f"bundles/{slug}",
            "sections": [
                {"key": "electricity/overview", "chapter": "electricity",
                 "chapter_title": "Electricity", "slug": "overview", "title": "Electricity",
                 "file": "sections/electricity/overview.html", "source_pages": [40, 40],
                 "order": 1},
                {"key": "glossary-of-acronyms/overview",
                 "chapter": "glossary-of-acronyms", "chapter_title": "Glossary of Acronyms",
                 "slug": "overview", "title": "Glossary of Acronyms",
                 "file": "sections/glossary-of-acronyms/overview.html",
                 "source_pages": [10, 11], "order": 2},
            ],
        })
    pages = {
        "climate-action-plan-2024": _pages(EXPLICIT_TEXTS, page=40),
        "climate-action-plan-2026-2027": _pages(
            ["Heat pumps installed", "300,000", "dwellings"], page=40),
    }
    return documents, fetched, assemble, records, pages


def test_process_writes_targets_glossary_and_newest_only_term_aliases(tmp_path):
    documents, fetched, assemble, records, pages = _setup_process(tmp_path)
    term_aliases = tmp_path / "term_aliases.yml"
    term_aliases.write_text("""
reviewed_on: "2026-12-17"
aliases:
  - key: heat-pumps
    kind: metric
    metric_key: heat-pumps-installed
    terms:
      - {doc_slug: climate-action-plan-2026-2027, term: "Heat pumps installed"}
      - {doc_slug: climate-action-plan-2024, term: "Heat pumps installed"}
""", encoding="utf-8")
    config = _config(metric_aliases=[{
        "raw": "Heat pumps installed", "sector": "electricity", "doc": None,
        "metric_key": "heat-pumps-installed", "reason": "test"}])
    step_dir = tmp_path / "step"
    results, audit = step.process(
        records, fetched, documents, pages, assemble, step_dir, config,
        term_aliases_path=term_aliases, contract_version="3.6.0")
    assert (step_dir / "climate-action-plan-2024" / "targets.json").is_file()
    assert (step_dir / "climate-action-plan-2024" / "glossary.json").is_file()
    assert (step_dir / "climate-action-plan-2026-2027" / "targets.json").is_file()
    assert (step_dir / "climate-action-plan-2026-2027" / "glossary.json").is_file()
    assert not (step_dir / "climate-action-plan-2024" / "term-aliases.json").exists()
    newest_aliases = step_dir / "climate-action-plan-2026-2027" / "term-aliases.json"
    assert newest_aliases.is_file()
    alias_doc = json.loads(newest_aliases.read_text())
    assert alias_doc["series"] == "climate-action-plan"
    terms = alias_doc["aliases"][0]["terms"]
    assert [t["doc_slug"] for t in terms] == [
        "climate-action-plan-2024", "climate-action-plan-2026-2027"]
    assert {r["doc_slug"]: r["has_term_aliases"] for r in results} == {
        "climate-action-plan-2024": False,
        "climate-action-plan-2026-2027": True,
    }
    assert (step_dir / "audit.json").is_file()


def test_process_removes_stale_files_and_skips_held_or_unpublishable(tmp_path):
    documents, fetched, assemble, records, pages = _setup_process(tmp_path)
    step_dir = tmp_path / "step"
    stale = step_dir / "climate-action-plan-2024"
    stale.mkdir(parents=True)
    (stale / "targets.json").write_text("{}")
    fetched["climate-action-plan-2024"] = {**fetched["climate-action-plan-2024"],
                                            "hold": "held"}
    results, _ = step.process(
        records, fetched, documents, pages, assemble, step_dir, _config(),
        term_aliases_config={"reviewed_on": "2026-12-17", "aliases": []},
        contract_version="3.6.0")
    assert not (stale / "targets.json").exists()
    assert {r["doc_slug"]: r.get("reason") for r in results}["climate-action-plan-2024"] == "held"


def test_process_dry_run_writes_nothing(tmp_path):
    documents, fetched, assemble, records, pages = _setup_process(tmp_path)
    step_dir = tmp_path / "step"
    step.process(records, fetched, documents, pages, assemble, step_dir, _config(),
                 term_aliases_config={"reviewed_on": "2026-12-17", "aliases": []},
                 contract_version="3.6.0", dry_run=True)
    assert not step_dir.exists()


def test_merged_header_cell_keeps_a_split_table_low_and_null():
    html = """
<table data-page="40"><caption>Table 15.5 – Key Metrics to Deliver Abatement in Transport</caption>
<tr><th>2025 KPI 2025 abatement MtCO2 eq.</th><th>2030 KPI</th></tr>
<tr><td>50% reduction in fuel usage</td><td>Up to 2.5 TWh</td></tr>
</table>
"""
    pages = _pages(["50% reduction in fuel usage", "Up to 2.5 TWh"], page=40)
    content, _ = extract_targets(DOC, [_section(html)], pages, _config(), "3.6.0")
    assert content["targets"]
    assert all(r["value"] is None and r["confidence"] == "low"
               for r in content["targets"])
