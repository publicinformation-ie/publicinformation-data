import pytest

from plan_targets import (
    InvalidPlanTargets,
    InvalidTermAliases,
    default_plan_edition_slugs,
    load_plan_targets,
    load_term_aliases,
)

DOCS = {"climate-action-plan-2024", "climate-action-plan-2025",
        "climate-action-plan-2026-2027"}


def _write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_load_plan_targets_accepts_valid_curated_sections(tmp_path):
    path = _write(tmp_path, "plan_targets.yml", """
reviewed_on: "2026-12-17"
metric_aliases:
  - raw: "installed capacity"
    sector: EL
    doc: ""
    metric_key: installed-capacity
    reason: "same metric wording"
target_tables:
  - doc: climate-action-plan-2024
    section: built-environment/14-4-2025-and-2030-kpis
    source_table: "Table 14.5"
    source_pages: [208, 209]
target_overrides:
  - doc: climate-action-plan-2024
    source_table: "Table 14.5"
    source_cell: "heat pumps · 2030 KPI"
    source_page: 209
    value: 280000
    unit: "new dwellings using heat pumps"
    metric: "new dwellings using heat pumps"
    evidence: "PDF p.209 text layer: 280,000 new dwellings using heat pumps"
    reviewed_on: "2026-12-17"
glossary_overrides:
  - doc: climate-action-plan-2025
    term: "CAP"
    definition: "Climate Action Plan"
    source_page: 7
    evidence: "Glossary p.7"
""")
    parsed = load_plan_targets(path, document_slugs=DOCS)
    assert parsed["reviewed_on"] == "2026-12-17"
    assert parsed["metric_aliases"] == [{
        "raw": "installed capacity", "metric_key": "installed-capacity",
        "reason": "same metric wording", "sector": "EL", "doc": None}]
    assert parsed["target_tables"][0]["source_pages"] == [208, 209]
    assert parsed["target_overrides"][0]["value"] == 280000
    assert parsed["glossary_overrides"][0]["definition"] == "Climate Action Plan"


def test_unknown_top_level_key_is_fatal(tmp_path):
    path = _write(tmp_path, "plan_targets.yml", "metric_alias: []\n")
    with pytest.raises(InvalidPlanTargets, match="unknown top-level key"):
        load_plan_targets(path, document_slugs=DOCS)


@pytest.mark.parametrize("field", ["reason", "evidence"])
def test_empty_reason_or_evidence_is_fatal(tmp_path, field):
    if field == "reason":
        body = f"""
metric_aliases:
  - raw: x
    metric_key: x
    reason: ""
"""
    else:
        body = """
glossary_overrides:
  - doc: climate-action-plan-2024
    term: X
    definition: "Y"
    source_page: 1
    evidence: "  "
"""
    with pytest.raises(InvalidPlanTargets):
        load_plan_targets(_write(tmp_path, "plan_targets.yml", body), document_slugs=DOCS)


def test_unknown_metric_alias_shape_is_fatal(tmp_path):
    path = _write(tmp_path, "plan_targets.yml", """
metric_aliases:
  - raw: x
    metric_key: x
    reason: okay
    surprise: true
""")
    with pytest.raises(InvalidPlanTargets, match="unknown key"):
        load_plan_targets(path, document_slugs=DOCS)


def test_override_naming_a_missing_document_is_fatal(tmp_path):
    path = _write(tmp_path, "plan_targets.yml", """
target_overrides:
  - doc: no-such-plan
    source_table: "Table 14.5"
    source_cell: "cell"
    source_page: 209
    value: 1
    evidence: "x"
    reviewed_on: "2026-12-17"
""")
    with pytest.raises(InvalidPlanTargets, match="no-such-plan"):
        load_plan_targets(path, document_slugs=DOCS)


@pytest.mark.parametrize("missing", ["source_table", "source_cell", "source_page", "reviewed_on"])
def test_override_missing_required_field_is_fatal(tmp_path, missing):
    fields = {
        "doc": "climate-action-plan-2024",
        "source_table": '"Table 14.5"',
        "source_cell": '"cell"',
        "source_page": "209",
        "reviewed_on": '"2026-12-17"',
        "value": "1",
        "evidence": '"x"',
    }
    del fields[missing]
    body = "target_overrides:\n  - " + "\n    ".join(f"{k}: {v}" for k, v in fields.items()) + "\n"
    with pytest.raises(InvalidPlanTargets, match=missing):
        load_plan_targets(_write(tmp_path, "plan_targets.yml", body), document_slugs=DOCS)


def test_load_term_aliases_accepts_term_and_metric_aliases(tmp_path):
    path = _write(tmp_path, "term_aliases.yml", """
reviewed_on: "2026-12-17"
aliases:
  - key: private-wires
    kind: term
    metric_key: null
    terms:
      - {doc_slug: climate-action-plan-2024, term: "Private wires", note: ""}
      - {doc_slug: climate-action-plan-2026-2027, term: "privately owned electricity wires", note: ""}
  - key: installed-capacity-words
    kind: metric
    metric_key: installed-capacity
    terms:
      - {doc_slug: climate-action-plan-2024, term: "installed capacity"}
      - {doc_slug: climate-action-plan-2026-2027, term: "per year", note: "same metric"}
""")
    parsed = load_term_aliases(path, edition_slugs=DOCS,
                               known_metric_keys={"installed-capacity"})
    assert parsed["reviewed_on"] == "2026-12-17"
    assert [a["key"] for a in parsed["aliases"]] == [
        "private-wires", "installed-capacity-words"]
    assert parsed["aliases"][0]["metric_key"] is None
    assert parsed["aliases"][1]["terms"][0]["note"] == ""


@pytest.mark.parametrize("text,match", [
    ("""
reviewed_on: "2026-12-17"
aliases:
  - key: one
    kind: term
    metric_key: null
    terms: [{doc_slug: climate-action-plan-2024, term: A}]
  - key: one
    kind: term
    metric_key: null
    terms: [{doc_slug: climate-action-plan-2024, term: B}]
""", "repeats alias key"),
    ("""
reviewed_on: "2026-12-17"
aliases:
  - key: one
    kind: other
    metric_key: null
    terms: [{doc_slug: climate-action-plan-2024, term: A}]
""", "kind"),
    ("""
reviewed_on: "2026-12-17"
aliases:
  - key: one
    kind: metric
    terms: [{doc_slug: climate-action-plan-2024, term: A}]
""", "metric_key"),
    ("""
reviewed_on: "2026-12-17"
aliases:
  - key: one
    kind: term
    metric_key: some-key
    terms: [{doc_slug: climate-action-plan-2024, term: A}]
""", "metric_key must be null"),
    ("""
reviewed_on: "2026-12-17"
aliases:
  - key: one
    kind: term
    metric_key: null
    terms: [{doc_slug: no-such-doc, term: A}]
""", "no-such-doc"),
    ("""
reviewed_on: "2026-12-17"
aliases:
  - key: one
    kind: term
    metric_key: null
    terms: [{doc_slug: climate-action-plan-2024, term: ""}]
""", "empty term"),
    ("""
reviewed_on: "2026-12-17"
aliases: []
unknown: true
""", "unknown top-level key"),
    ("""
reviewed_on: "17/12/2026"
aliases: []
""", "reviewed_on"),
])
def test_invalid_term_aliases_are_fatal(tmp_path, text, match):
    with pytest.raises(InvalidTermAliases, match=match):
        load_term_aliases(_write(tmp_path, "term_aliases.yml", text),
                          edition_slugs=DOCS, known_metric_keys={"some-key"})


def test_metric_alias_key_must_exist_in_edition_targets_or_alias_map(tmp_path):
    path = _write(tmp_path, "term_aliases.yml", """
reviewed_on: "2026-12-17"
aliases:
  - key: unknown-metric
    kind: metric
    metric_key: no-such-key
    terms: [{doc_slug: climate-action-plan-2024, term: X}]
""")
    with pytest.raises(InvalidTermAliases, match="no-such-key"):
        load_term_aliases(path, edition_slugs=DOCS, known_metric_keys={"installed-capacity"})
    # A key present in an edition's targets.json or metric_aliases is accepted.
    parsed = load_term_aliases(path, edition_slugs=DOCS, known_metric_keys={"no-such-key"})
    assert parsed["aliases"][0]["metric_key"] == "no-such-key"


def test_term_alias_doc_slug_must_be_a_mapped_plan_edition(tmp_path):
    path = _write(tmp_path, "term_aliases.yml", """
reviewed_on: "2026-12-17"
aliases:
  - key: one
    kind: term
    metric_key: null
    terms: [{doc_slug: climate-action-plan-2024-annex-of-actions, term: A}]
""")
    with pytest.raises(InvalidTermAliases, match="annex-of-actions"):
        load_term_aliases(path, edition_slugs=DOCS)


def test_default_plan_editions_are_the_climate_action_plan_primary_plans():
    slugs = default_plan_edition_slugs()
    assert {"climate-action-plan-2024", "climate-action-plan-2025",
            "climate-action-plan-2026-2027"} <= slugs
    assert "climate-action-plan-2024-annex-of-actions" not in slugs
    assert "climate-action-plan-2025-q1-progress-report" not in slugs
