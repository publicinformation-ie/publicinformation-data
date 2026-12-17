"""public/llms.txt is generated, complete and link-checked."""
import json
import shutil
from pathlib import Path

import pytest

from scripts import build_semantics as bs
from src.lib import llms_index as li

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def text():
    return (REPO / "public/llms.txt").read_text(encoding="utf-8")


def test_follows_the_llms_txt_format(text):
    lines = text.splitlines()
    assert lines[0].startswith("# ") and lines[2].startswith("> ")
    assert any(line.startswith("## ") for line in lines)


def test_every_dataset_in_status_json_is_listed(text):
    for d in json.loads((REPO / "public/status.json").read_text())["datasets"]:
        assert f"`{d['id']}`" in text, d["id"]
        assert f"{li.HOST}latest/{d['id']}/README.md" in text


def test_dataset_links_include_schema_catalogue_bindings_and_metrics(text):
    line = next(x for x in text.splitlines() if "`motions`" in x)
    for part in ("schemas/motions.schema.json", "catalog/dataset-motions.ttl", "semantics/bindings.json", "semantics/metrics.json"):
        assert part in line
    other = next(x for x in text.splitlines() if "`who-does-what`" in x)
    assert "semantics/metrics.json" not in other and "semantics/bindings.json" not in other


def test_registry_glossary_and_status_are_linked(text):
    for rel in ("vocabularies/registry.json", "vocabularies/glossary.md", "status.json"):
        assert f"]({li.HOST}{rel})" in text


def test_the_four_rules_are_present_each_linking_to_its_source(text):
    rules = [x for x in text.splitlines() if x[:2] in ("1.", "2.", "3.", "4.")]
    assert len(rules) == 4
    assert "partial" in rules[0] and "status.json" in rules[0]
    assert "zero" in rules[1] and "missingness" in rules[1]
    assert "same field name" in rules[2] and "glossary" in rules[2]
    assert "published definitions" in rules[3] and "metrics.json" in rules[3]


def test_every_link_maps_to_a_file_in_public(text):
    assert li.broken_links(REPO, text) == []


def test_a_removed_file_fails_the_link_check(text, tmp_path):
    shutil.copytree(REPO / "public/schemas", tmp_path / "public/schemas")
    for rel in ("semantics", "vocabularies", "catalog", "status-errors"):
        shutil.copytree(REPO / "public" / rel, tmp_path / "public" / rel)
    for rel in ("status.json",):
        shutil.copy(REPO / "public" / rel, tmp_path / "public" / rel)
    for ds in json.loads((REPO / "public/status.json").read_text())["datasets"]:
        dst = tmp_path / "public/latest" / ds["id"]
        dst.mkdir(parents=True)
        shutil.copy(REPO / "public/latest" / ds["id"] / "README.md", dst / "README.md")
    assert li.broken_links(tmp_path, text) == []
    (tmp_path / "public/schemas/motions.schema.json").unlink()
    assert li.broken_links(tmp_path, text) == [f"{li.HOST}schemas/motions.schema.json"]


def test_published_file_is_current():
    assert bs.check(REPO, require_review=False) == []
