import copy
import json
from pathlib import Path

import pytest

from domain_model import candidate_key
from steps.import_research_seed.process import (
    import_seed,
    load_seed,
    main as seed_main,
    validate_seed,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _seed():
    return json.loads((FIXTURES / "seed_valid.json").read_text())


def test_well_formed_seed_imports_with_source_kind_research_seed():
    candidates = validate_seed(_seed())
    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate["source_kind"] == "research_seed"
    assert candidate["title_as_listed"] == "Example National Pesticide Action Plan"
    assert candidate["date_evidence"] == "seed"
    assert candidate["lifecycle_stage"] == "action-plan"
    assert candidate["document_type"] == "plan"
    assert candidate["geographic_scope"] == "national"
    assert candidate["candidate_id"] == candidate_key({"url": candidate["url"]})
    assert candidate["origins"][0]["note"] == "Table B row 1"


def test_undated_seed_row_keeps_not_stated_evidence():
    seed = _seed()
    seed["candidates"][0]["published_date"] = None
    seed["candidates"][0]["date_evidence"] = "not_stated"
    candidate = validate_seed(seed)[0]
    assert candidate["published_date"] is None
    assert candidate["date_evidence"] == "not_stated"


def test_malformed_seed_raises():
    malformed = json.loads((FIXTURES / "seed_malformed.json").read_text())
    with pytest.raises(ValueError):
        validate_seed(malformed)


def test_seed_domain_hint_may_be_list_for_cross_domain_membership():
    seed = _seed()
    seed["candidates"][0]["domain_hint"] = ["pesticides-weed-control", "health"]
    candidate = validate_seed(seed)[0]
    assert candidate["domain_hint"] == ["pesticides-weed-control", "health"]


def test_seed_date_evidence_consistency_is_enforced():
    seed = _seed()
    seed["candidates"][0]["published_date"] = None
    seed["candidates"][0]["date_evidence"] = "seed"
    with pytest.raises(ValueError):
        validate_seed(seed)


def test_seed_with_invalid_stage_raises():
    seed = _seed()
    seed["candidates"][0]["lifecycle_stage"] = "not-a-stage"
    with pytest.raises(ValueError):
        validate_seed(seed)


def test_load_seed_missing_file_raises(tmp_path):
    with pytest.raises(ValueError):
        load_seed(tmp_path / "missing.json")


def test_malformed_seed_cli_exits_fatal(tmp_path, monkeypatch):
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps({"results": []}))
    output_path = tmp_path / "output.json"
    monkeypatch.setattr("sys.argv", [
        "process.py", "--input", str(input_path), "--output", str(output_path),
        "--seed", str(FIXTURES / "seed_malformed.json"),
    ])
    with pytest.raises(SystemExit) as exc:
        seed_main()
    assert exc.value.code != 0
    assert not output_path.exists()


def test_committed_research_seed_validates_and_traces_to_report_table_b():
    pipeline_dir = Path(__file__).parent.parent
    candidates = load_seed(pipeline_dir / "research_seed.json")
    assert len(candidates) == 29
    assert all(c["source_kind"] == "research_seed" for c in candidates)
    assert all(any("Table B row" in (o.get("note") or "")
                   for o in c["origins"]) for c in candidates)
    assert all(c["domain_hint"] == "pesticides-weed-control" for c in candidates)
    assert all(c["geographic_scope"] is not None for c in candidates)
    by_title = {c["title_as_listed"]: c for c in candidates}
    assert by_title["Naas Local Area Plan 2021–2027 "
                    "(also Plean Ceantair Áitiúil an Nás)"]["reports_on_candidate"] is not None
    nap_2019 = next(c for c in candidates
                    if "Irish National Action Plan" in c["title_as_listed"])
    assert "15 September 2026" in nap_2019["origins"][0]["note"]
    nbap_report = next(c for c in candidates
                       if "Implementation Report 2025" in c["title_as_listed"])
    assert "24% of the 50% target" in nbap_report["origins"][0]["note"]
    assert "ambiguous" in nbap_report["origins"][0]["note"]


def test_import_seed_carries_enumerated_sources_forward(tmp_path):
    input_data = {"results": [{"source_id": "dept-agri", "listing_url": "https://example.ie"}]}
    output = import_seed(input_data, FIXTURES / "seed_valid.json")
    assert output["sources"] == input_data["results"]
    assert len(output["results"]) == 1
    assert output["results"][0]["source_kind"] == "research_seed"


def test_seed_duplicate_urls_are_left_for_merge_stage():
    seed = _seed()
    row = copy.deepcopy(seed["candidates"][0])
    row["title_as_listed"] = "Same document listed with another title"
    seed["candidates"].append(row)
    candidates = validate_seed(seed)
    assert len(candidates) == 2
    assert candidates[0]["candidate_id"] == candidates[1]["candidate_id"]
