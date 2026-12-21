"""Metric definitions: validation, and worked examples recompute from the published data."""
import copy
import csv
import json
import shutil
from pathlib import Path

import pytest
import yaml

from scripts import build_semantics as bs
from src.lib import metric_defs as md
from src.lib import metric_eval as me
from src.lib import semantic_bindings as sb
from src.lib import vocab_registry as vr
from src.lib import vocabulary_publish as vp
from src.lib.motions_sources import body_csv_files

REPO = Path(__file__).resolve().parents[1]
EXPECTED = {"active-travel.total-allocation-eur", "active-travel.recipient-count", "active-travel.project-count",
            "active-travel.active-travel-stream-share", "motions.count", "motions.carried-rate",
            "motions.outcome-recorded-rate", "motions.authorities-with-motions"}


@pytest.fixture(scope="module")
def ctx():
    vocabs = vr.load_vocabs(REPO, bs.load_schemes(REPO, require_review=False))
    return vocabs, sb.parse_bindings(sb.load_source(REPO))


@pytest.fixture(scope="module")
def doc():
    return json.loads((REPO / "public/semantics/metrics.json").read_text(encoding="utf-8"))


def test_the_eight_design_metrics_are_published(doc):
    assert {m["id"] for m in doc["metrics"]} == EXPECTED


def test_each_metric_has_the_documented_fields(doc):
    for m in doc["metrics"]:
        for k in ("id", "dataset", "definition", "formula", "unit", "time_grain", "source_columns", "caveat", "version", "coverage", "examples"):
            assert m[k], f"{m['id']}: {k}"
        assert m["coverage"]["status_json"].endswith("/status.json") and m["coverage"]["dataset"] == m["dataset"]


def test_carried_rate_excludes_not_recorded_and_says_so(doc):
    m = next(x for x in doc["metrics"] if x["id"] == "motions.carried-rate")
    assert m["excluded_missing_values"] == ["not_recorded"] and "not_recorded" in m["definition"]
    rate = next(x for x in doc["metrics"] if x["id"] == "motions.outcome-recorded-rate")
    assert rate["excluded_missing_values"] == [] and rate["formula"]["include_missing"] is True


def test_active_travel_total_caveat_mentions_withheld(doc):
    m = next(x for x in doc["metrics"] if x["id"] == "active-travel.total-allocation-eur")
    assert "withheld" in m["caveat"]


def _primary_rows(dataset: str, data_file: str):
    if dataset == "motions":
        rows = []
        for path in body_csv_files(REPO / "public/latest/motions"):
            rows.extend(me.read_rows(path))
        return rows
    return me.read_rows(REPO / "public" / data_file)


def test_examples_recompute_exactly_and_carry_the_current_hash(doc, ctx):
    vocabs, bindings = ctx
    sources = {m["id"]: m for s in md.load_sources(REPO) for m in s["metrics"]}
    for m in doc["metrics"]:
        rows = _primary_rows(m["dataset"], m["examples"][0]["data_file"])
        missing = md.missing_values(bindings, m["dataset"])
        sha = md.status_entry(REPO, m["dataset"])["content_sha256"]
        for ex, src_ex in zip(m["examples"], sources[m["id"]]["examples"]):
            assert ex["content_sha256"] == sha
            assert md.compute_example(sources[m["id"]], rows, missing, src_ex)["value"] == ex["value"]


def test_check_fails_when_data_and_examples_diverge(tmp_path):
    """Copy the repo inputs, change one published value, and the committed metrics.json is no longer current."""
    for rel in ("public", "reference", "src", "scripts"):
        shutil.copytree(REPO / rel, tmp_path / rel, ignore=shutil.ignore_patterns("latest", "__pycache__"))
    for ds in ("motions", "active-travel-allocations", "foi-disclosures", "public-bodies", "public-body-actions", "spc-meetings", "staff-numbers", "transport-raci"):
        shutil.copytree(REPO / "public/latest" / ds, tmp_path / "public/latest" / ds)
    for d in json.loads((REPO / "public/status.json").read_text())["datasets"]:  # llms.txt links each README
        readme = tmp_path / "public/latest" / d["id"] / "README.md"
        if not readme.exists():
            readme.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / "public/latest" / d["id"] / "README.md", readme)
    assert bs.check(tmp_path, require_review=False) == []
    csv_path = tmp_path / "public/latest/active-travel-allocations/active-travel-allocations.csv"
    rows = me.read_rows(csv_path)
    next(r for r in rows if r["year"] == "2024")["allocation_eur"] = "1"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    problems = bs.check(tmp_path, require_review=False)
    assert any("metrics.json" in p for p in problems), problems


def test_published_files_are_current():
    assert bs.check(REPO, require_review=False) == []


def formula_case(tmp_path, ctx, edit):
    vocabs, bindings = ctx
    src = yaml.safe_load((REPO / md.METRICS_DIR / "motions.yml").read_text(encoding="utf-8"))
    m = copy.deepcopy(src["metrics"][0])
    edit(m)
    md.validate_metric(REPO, "motions", m, bindings, vocabs)


def test_formula_with_unknown_field_is_rejected_naming_metric_and_field(tmp_path, ctx):
    def edit(m):
        m["formula"]["field"] = "no_such_column"
    with pytest.raises(vp.SchemeError, match=r"motions\.count.*no_such_column"):
        formula_case(tmp_path, ctx, edit)


def test_filter_value_outside_the_bound_scheme_is_rejected(tmp_path, ctx):
    def edit(m):
        m["formula"]["filters"] = [{"field": "status", "op": "eq", "value": "passed"}]
    with pytest.raises(vp.SchemeError, match="passed"):
        formula_case(tmp_path, ctx, edit)


def test_metric_without_caveat_is_rejected(tmp_path, ctx):
    def edit(m):
        m["caveat"] = ""
    with pytest.raises(vp.SchemeError, match="caveat"):
        formula_case(tmp_path, ctx, edit)


def test_metrics_are_reviewed():
    for src in md.load_sources(REPO):
        assert (src.get("review") or {}).get("reviewed_by")
