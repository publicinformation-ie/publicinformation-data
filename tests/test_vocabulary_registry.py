"""Registry: every published vocabulary file family is accounted for."""
from pathlib import Path

import pytest

from scripts import build_semantics as bs
from src.lib import vocab_registry as vr

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def schemes():
    return bs.load_schemes(REPO, require_review=False)


def test_every_vocabulary_file_family_is_registered_or_generated(schemes):
    known = set(vr.load_registry_source(REPO)) | {s.id for s in schemes}
    stems = set(vr.family_stems(REPO / "public"))
    assert stems <= known, f"unregistered vocabulary files: {sorted(stems - known)}"
    assert known <= stems, f"registered but no files: {sorted(known - stems)}"


def test_unregistered_family_fails(schemes, tmp_path):
    (tmp_path / "public/vocabularies").mkdir(parents=True)
    (tmp_path / "public/vocabularies/stray.csv").write_text("uri,notation,name,description\n", encoding="utf-8")
    (tmp_path / "reference/semantics").mkdir(parents=True)
    (tmp_path / "reference/semantics/registry.yml").write_text("vocabularies: {}\n", encoding="utf-8")
    with pytest.raises(Exception, match="stray"):
        vr.load_vocabs(tmp_path, [])


# ---- registry.json and glossary.md ----

import json  # noqa: E402

from src.lib import glossary  # noqa: E402


@pytest.fixture(scope="module")
def registry():
    return {e["id"]: e for e in json.loads((REPO / "public/vocabularies/registry.json").read_text(encoding="utf-8"))["vocabularies"]}


def test_registry_lists_every_vocabulary(registry, schemes):
    assert set(registry) == set(vr.family_stems(REPO / "public"))


def test_csv_only_vocabulary_has_null_resolver_and_the_expected_gaps(registry):
    e = registry["motion-status"]
    assert e["resolver"] is None and e["distributions"]["ttl"] is None and e["distributions"]["csv"]
    # The spec names two gaps; "no catalogue record" is also true today and is computed, not typed.
    assert {"no SKOS serialisation", "no resolver page"} <= set(e["known_gaps"])


def test_generated_vocabulary_has_resolver_and_no_gaps(registry):
    e = registry["missingness"]
    assert e["resolver"].endswith("/ns/missingness/") and e["known_gaps"] == [] and e["all_concepts_defined"]
    assert e["concept_count"] == 9


def test_registry_entry_fields(registry):
    for e in registry.values():
        for k in ("id", "uri", "title", "version", "license", "steward", "status", "distributions", "resolver",
                  "concept_count", "all_concepts_defined", "bound_fields", "known_gaps"):
            assert k in e, (e["id"], k)


def test_bound_fields_are_derived_from_bindings(registry):
    assert {"dataset": "motions", "field": "status", "match_level": "scheme"} in registry["motion-status"]["bound_fields"]


def test_gaps_follow_the_files_not_the_source(tmp_path, schemes):
    """Adding a resolver page drops the gap without editing registry.yml."""
    import shutil
    shutil.copytree(REPO / "public/vocabularies", tmp_path / "public/vocabularies")
    shutil.copytree(REPO / "public/catalog", tmp_path / "public/catalog")
    shutil.copytree(REPO / "reference", tmp_path / "reference")
    (tmp_path / "public/ns").mkdir()
    vocabs = vr.load_vocabs(tmp_path, schemes)
    before = vr.build_registry(tmp_path, vocabs, [])["vocabularies"]
    assert "no resolver page" in next(e for e in before if e["id"] == "body-type")["known_gaps"]
    (tmp_path / "public/ns/body-type").mkdir()
    (tmp_path / "public/ns/body-type/index.html").write_text("<html></html>", encoding="utf-8")
    after = next(e for e in vr.build_registry(tmp_path, vocabs, [])["vocabularies"] if e["id"] == "body-type")
    assert after["resolver"].endswith("/ns/body-type/") and "no resolver page" not in after["known_gaps"]


def test_glossary_warns_about_status(schemes):
    text = (REPO / "public/vocabularies/glossary.md").read_text(encoding="utf-8")
    section = text.split("### `status`")[1].split("## Terms")[0]
    assert "motions" in section and "public-body-actions" in section and "not comparable" in section


def test_glossary_shows_a_changed_definition(schemes):
    vocabs = vr.load_vocabs(REPO, schemes)
    bindings = json.loads((REPO / "public/semantics/bindings.json").read_text(encoding="utf-8"))["bindings"]
    v = vocabs["missingness"]
    v.concepts[0].description = "A NEW DEFINITION FOR THE FIRST CONCEPT."
    assert "A NEW DEFINITION FOR THE FIRST CONCEPT." in glossary.build_glossary(vocabs, bindings)


def test_glossary_lists_every_concept_with_uri(registry, schemes):
    text = (REPO / "public/vocabularies/glossary.md").read_text(encoding="utf-8")
    vocabs = vr.load_vocabs(REPO, schemes)
    for v in vocabs.values():
        for c in v.concepts:
            assert c.uri in text, c.uri
