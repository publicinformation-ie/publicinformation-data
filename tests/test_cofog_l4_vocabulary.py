"""Tests for the COFOG level 4 extension vocabulary."""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

import pytest
import rdflib
from rdflib.namespace import SKOS

from scripts import build_cofog_l4_vocabulary as gen
from scripts.build_cofog_l4_vocabulary import (
    NO_ANCHOR,
    build,
    load_cofog,
    load_groupings,
)

REPO = Path(__file__).resolve().parent.parent
VOCAB = REPO / "public" / "vocabularies"
NAME = "cofog-1999-x-transport"
NS = "https://data.publicinformation.ie/ns/cofog-1999-x-transport"


@pytest.fixture(scope="module")
def outputs() -> dict[Path, bytes]:
    return build(load_groupings(), load_cofog())


@pytest.fixture(scope="module")
def payload(outputs: dict[Path, bytes]) -> dict:
    return json.loads(outputs[VOCAB / f"{NAME}.json"])


@pytest.fixture(scope="module")
def graph(outputs: dict[Path, bytes]) -> rdflib.Graph:
    parsed = rdflib.Graph()
    parsed.parse(data=outputs[VOCAB / f"{NAME}.ttl"].decode("utf-8"),
                 format="turtle")
    return parsed


def _row(rows: list[dict[str, str]], grouping_id: str) -> dict[str, str]:
    return next(row for row in rows if row["grouping_id"] == grouping_id)


def _concept(payload: dict, notation: str) -> dict:
    return next(c for c in payload["concepts"] if c["notation"] == notation)


# --- Validation -------------------------------------------------------------


def _assert_refused(rows: list[dict[str, str]], needle: str) -> None:
    before = {path: path.read_bytes()
              for path in (VOCAB / f"{NAME}.json", VOCAB / f"{NAME}.csv",
                           VOCAB / f"{NAME}.ttl")}
    with pytest.raises(ValueError, match=needle):
        build(rows, load_cofog())
    assert {path: path.read_bytes() for path in before} == before


def test_a_group_anchor_is_refused() -> None:
    rows = copy.deepcopy(load_groupings())
    _row(rows, "RT1")["cofog_class"] = "04.5"
    _assert_refused(rows, "not a class")


def test_a_duplicate_notation_is_refused() -> None:
    rows = copy.deepcopy(load_groupings())
    _row(rows, "RT2")["l4_code"] = "04.5.1.1"
    _assert_refused(rows, "both use the notation")


def test_an_unknown_placement_is_refused() -> None:
    rows = copy.deepcopy(load_groupings())
    _row(rows, "RT1")["cofog_status"] = "probable"
    _assert_refused(rows, "unknown placement")


def test_an_unknown_anchor_is_refused() -> None:
    rows = copy.deepcopy(load_groupings())
    _row(rows, "RT1")["cofog_class"] = "04.5.9"
    _assert_refused(rows, "not in the published COFOG vocabulary")


def test_a_digit_only_subject_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gen, "SUBJECT", "451")
    with pytest.raises(ValueError, match="COFOG code"):
        build(load_groupings(), load_cofog())


# --- JSON -------------------------------------------------------------------


def test_json_holds_every_term(payload: dict) -> None:
    assert len(payload["concepts"]) == 31
    notations = [c["notation"] for c in payload["concepts"]]
    dotted = [n for n in notations if n.count(".") == 3]
    assert len(dotted) == 30
    assert [n for n in notations if n.count(".") != 3] == [NO_ANCHOR]


def test_json_names_the_reanchored_and_unanchored_terms(payload: dict) -> None:
    x6 = _concept(payload, "09.6.0.1")
    assert x6["grouping_id"] == "X6"
    assert x6["anchor"] == "09.6.0"
    assert x6["anchor_level"] == "class"
    assert x6["placement"] == "candidate"
    x7 = _concept(payload, NO_ANCHOR)
    assert x7["grouping_id"] == "X7"
    assert x7["anchor"] == ""
    assert x7["anchor_level"] is None
    assert x7["placement"] == "none"


def test_json_declares_no_official_cofog_concept(
        payload: dict, ) -> None:
    cofog = load_cofog()
    for concept in payload["concepts"]:
        assert concept["uri"] not in {f"https://data.publicinformation.ie/ns/cofog#{code}"
                                      for code in cofog}
        assert concept["notation"] not in cofog


def test_candidate_placement_is_described(payload: dict) -> None:
    assert "Placement is a candidate." in _concept(payload, "09.6.0.1")["description"]
    assert "Placement is a candidate." not in _concept(payload, "04.5.1.1")["description"]


def test_scheme_states_the_provenance(payload: dict) -> None:
    scheme = payload["scheme"]
    assert scheme["version"] == "0.1.0"
    assert scheme["namespace"] == f"{NS}#"
    assert "not official COFOG" in scheme["definition"]
    assert scheme["source"] == "reference/cofog-l4/transport_groupings.csv"


# --- CSV --------------------------------------------------------------------


def test_csv_shape(outputs: dict[Path, bytes], payload: dict) -> None:
    text = outputs[VOCAB / f"{NAME}.csv"].decode("utf-8")
    rows = list(csv.DictReader(text.splitlines()))
    assert list(rows[0]) == ["uri", "notation", "name", "description"]
    assert len(rows) == 31
    assert {row["notation"] for row in rows} == {
        c["notation"] for c in payload["concepts"]}


def test_csvw_contract(outputs: dict[Path, bytes]) -> None:
    metadata = json.loads(
        outputs[VOCAB / f"{NAME}.csv-metadata.json"].decode("utf-8"))
    schema = metadata["tableSchema"]
    assert schema["primaryKey"] == "uri"
    assert schema["aboutUrl"] == "{uri}"
    assert metadata["url"] == f"{NAME}.csv"


# --- Turtle -----------------------------------------------------------------


def test_turtle_concept_scheme_and_count(graph: rdflib.Graph) -> None:
    schemes = list(graph.subjects(rdflib.RDF.type, SKOS.ConceptScheme))
    assert [str(s) for s in schemes] == [NS]
    concepts = list(graph.subjects(rdflib.RDF.type, SKOS.Concept))
    assert len(concepts) == 31


def test_confirmed_term_is_a_child(graph: rdflib.Graph) -> None:
    subject = rdflib.URIRef(f"{NS}#04.5.1.1")
    assert (subject, SKOS.broader,
            rdflib.URIRef("https://data.publicinformation.ie/ns/cofog#04.5.1")) \
        in graph


def test_candidate_term_is_related_not_broader(graph: rdflib.Graph) -> None:
    subject = rdflib.URIRef(f"{NS}#09.6.0.1")
    assert (subject, SKOS.related,
            rdflib.URIRef("https://data.publicinformation.ie/ns/cofog#09.6.0")) \
        in graph
    assert not list(graph.objects(subject, SKOS.broader))


def test_unanchored_term_claims_no_cofog(graph: rdflib.Graph) -> None:
    subject = rdflib.URIRef(f"{NS}#{NO_ANCHOR}")
    cofog_objects = [o for o in graph.objects(subject, None)
                     if str(o).startswith("https://data.publicinformation.ie/ns/cofog#")]
    assert cofog_objects == []


def test_every_term_matches_its_grouping(graph: rdflib.Graph) -> None:
    for grouping in load_groupings():
        subject = rdflib.URIRef(f"{NS}#{grouping['l4_code']}")
        assert (subject, SKOS.exactMatch,
                rdflib.URIRef("https://data.publicinformation.ie/ns/"
                              f"transport-activity#{grouping['grouping_id']}")) \
            in graph


# --- Resolver and README ----------------------------------------------------


def test_resolver_page_links_every_distribution(
        outputs: dict[Path, bytes]) -> None:
    page = outputs[REPO / "public" / "ns" / NAME / "index.html"].decode("utf-8")
    assert "not</strong> official COFOG terms" in page
    for suffix in ("json", "csv", "csv-metadata.json", "ttl"):
        assert f"{NAME}.{suffix}" in page
        assert (VOCAB / f"{NAME}.{suffix}").exists()


def test_readme_names_the_pattern_and_the_commands() -> None:
    text = (VOCAB / f"{NAME}.md").read_text(encoding="utf-8")
    assert "cofog-1999-x-<subject>" in text
    assert "scripts/build_cofog_l4_vocabulary.py" in text
    for suffix in ("json", "csv", "ttl"):
        assert f"{NAME}.{suffix}" in text


# --- Check mode -------------------------------------------------------------


def test_check_mode_reports_drift(tmp_path: Path,
                                  monkeypatch: pytest.MonkeyPatch,
                                  capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(gen, "OUT_DIR", tmp_path / "vocabularies")
    monkeypatch.setattr(gen, "NS_DIR", tmp_path / "ns")
    monkeypatch.setattr(gen, "CATALOG", tmp_path / "catalog.ttl")
    assert gen.main([]) == 0
    assert gen.main(["--check"]) == 0
    turtle = tmp_path / "vocabularies" / f"{NAME}.ttl"
    turtle.write_bytes(turtle.read_bytes() + b"\n")
    assert gen.main(["--check"]) == 1
    assert "differing" in capsys.readouterr().err


# --- Catalogue and discovery ------------------------------------------------


def test_extension_catalogue_describes_every_distribution() -> None:
    graph = rdflib.Graph()
    graph.parse(REPO / "public" / "catalog" / f"dataset-{NAME}.ttl",
                format="turtle")
    from rdflib.namespace import DCAT, DCTERMS, OWL
    dataset = rdflib.URIRef(f"https://data.publicinformation.ie/dataset/{NAME}")
    assert (dataset, rdflib.RDF.type, DCAT.Dataset) in graph
    assert len(list(graph.objects(dataset, DCAT.distribution))) == 3
    assert [str(v) for v in graph.objects(dataset, OWL.versionInfo)] == ["0.1.0"]
    assert [str(v) for v in graph.objects(dataset, DCTERMS.license)] == [
        "https://creativecommons.org/licenses/by/4.0/"]
    description = " ".join(str(v) for v in graph.objects(
        dataset, DCTERMS.description))
    assert "analysis compiled by PublicInformation.ie" in description
    assert "not official COFOG" in description


def test_official_catalogue_relates_the_extension() -> None:
    graph = rdflib.Graph()
    graph.parse(REPO / "public" / "catalog" / "dataset-cofog-1999.ttl",
                format="turtle")
    from rdflib.namespace import DCTERMS
    dataset = rdflib.URIRef("https://data.publicinformation.ie/dataset/cofog-1999")
    related = {str(v) for v in graph.objects(dataset, DCTERMS.relation)}
    assert f"https://data.publicinformation.ie/dataset/{NAME}" in related


def test_official_readme_and_resolver_link_the_extension() -> None:
    readme = (VOCAB / "cofog-1999.md").read_text(encoding="utf-8")
    assert f"cofog-1999-x-transport.md" in readme
    assert "Level 4 extensions" in readme
    page = (REPO / "public" / "ns" / "cofog" / "index.html").read_text(
        encoding="utf-8")
    assert f"ns/{NAME}" in page or f"vocabularies/{NAME}.md" in page


def test_data_sources_names_the_extension() -> None:
    text = (REPO / "DATA_SOURCES.md").read_text(encoding="utf-8")
    assert f"{NAME}.json" in text
    assert f"{NAME}.csv" in text
    assert f"{NAME}.ttl" in text
    assert "analysis compiled by PublicInformation.ie" in text
    assert "official COFOG" in text


def test_changelog_records_both_releases() -> None:
    text = (REPO / "public" / "CHANGELOG.md").read_text(encoding="utf-8")
    for needle in (f"{NAME}.json", f"{NAME}.ttl", f"ns/{NAME}",
                   "No change to `cofog-1999.json`", "188 terms",
                   "skos:exactMatch", "09.6.0",
                   "No published SPC record changes"):
        assert needle in text, needle


# --- Integration ------------------------------------------------------------


def test_extension_notations_never_collide_with_official_codes(
        payload: dict) -> None:
    cofog = load_cofog()
    extension = {c["notation"] for c in payload["concepts"]
                 if c["notation"] != NO_ANCHOR}
    # Four segments is what makes collision impossible; a code retyped as
    # three segments would land in the official set and fail here.
    assert all(notation.count(".") == 3 for notation in extension)
    assert extension & set(cofog) == set()


def test_a_three_segment_code_is_refused() -> None:
    rows = copy.deepcopy(load_groupings())
    _row(rows, "RT1")["l4_code"] = "04.5.1"
    with pytest.raises(ValueError, match="is not <anchor>.<n>"):
        build(rows, load_cofog())


def test_publishing_the_extension_leaves_the_official_vocabulary_alone(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from scripts import build_cofog_vocabulary as official

    official_paths = [
        official.OUT_DIR / f"cofog-1999.{suffix}"
        for suffix in ("json", "csv", "csv-metadata.json", "ttl")]
    schema = REPO / "public" / "schemas" / "spc-meetings.schema.json"
    before = {path: path.read_bytes() for path in official_paths}
    schema_before = schema.read_bytes()

    monkeypatch.setattr(gen, "OUT_DIR", tmp_path / "vocabularies")
    monkeypatch.setattr(gen, "NS_DIR", tmp_path / "ns")
    monkeypatch.setattr(gen, "CATALOG", tmp_path / "catalog.ttl")
    assert gen.main([]) == 0

    assert {path: path.read_bytes() for path in before} == before
    assert schema.read_bytes() == schema_before
    # The official generator still reproduces its committed bytes exactly.
    assert official.main(["--check"]) == 0

    enum = json.loads(schema.read_text(encoding="utf-8"))[
        "$defs"]["item"]["properties"]["cofog"]["items"]["enum"]
    assert len(enum) == 188
    assert set(enum) == set(load_cofog())
