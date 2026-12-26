import json
from pathlib import Path

PIPELINE_DIR = Path(__file__).parent.parent

EXPECTED_STEPS = [
    "build_cofog_nace_crosswalk",
    "enumerate_sources",
    "import_research_seed",
    "fetch_listings",
    "extract_candidates",
    "normalize_candidates",
    "apply_exclusion_rules",
    "map_domains",
    "link_motion_topics",
    "audit_lifecycle",
    "export_inventory",
]


def test_pipeline_json_has_expected_step_order():
    config = json.loads((PIPELINE_DIR / "pipeline.json").read_text())
    assert config["steps"] == EXPECTED_STEPS


def test_every_step_has_process_and_readme():
    config = json.loads((PIPELINE_DIR / "pipeline.json").read_text())
    for step in config["steps"]:
        step_dir = PIPELINE_DIR / "steps" / step
        assert (step_dir / "process.py").exists(), f"missing process.py for {step}"
        assert (step_dir / "README.md").exists(), f"missing README.md for {step}"


def test_input_steps_covers_all_non_first_steps():
    config = json.loads((PIPELINE_DIR / "pipeline.json").read_text())
    steps = config["steps"]
    input_steps = config.get("input_steps", {})
    assert set(input_steps) == set(steps[1:])
    for i in range(1, len(steps)):
        assert input_steps[steps[i]] == steps[i - 1]


def test_committed_input_files_exist_with_base_shape():
    sources = json.loads((PIPELINE_DIR / "sources.json").read_text())
    assert isinstance(sources, dict) and isinstance(sources.get("sources"), list)
    cofog_groups = json.loads((PIPELINE_DIR / "cofog_groups.json").read_text())
    assert isinstance(cofog_groups, list) and len(cofog_groups) >= 1
    domains = json.loads((PIPELINE_DIR / "domains.json").read_text())
    assert isinstance(domains, list)
