"""Tests for the published transport RACI dataset."""
from __future__ import annotations

import csv
import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from scripts import build_transport_raci as generator
from src.lib.public_links import absolutize_data_links
from src.lib.transport_raci import load_master
from src.lib.transport_raci.crosswalk import load_crosswalk
from src.lib.transport_raci.model import INTERNAL_REF, LEAK_REF

REPO = Path(__file__).resolve().parent.parent
PUBLIC = REPO / "public"
LATEST = PUBLIC / "latest" / "transport-raci"
VERSIONED = PUBLIC / "v0.17.0" / "transport-raci"
SCOPE = (
    "The assignments have been analysed for Meath County Council only. They "
    "may differ for other councils. Meath is in the Greater Dublin Area.")
MEATH = "https://data.publicinformation.ie/body/meath-county-council"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_latest_and_versioned_trees_are_identical() -> None:
    names = sorted(path.name for path in LATEST.iterdir() if path.is_file())
    assert names == sorted(
        path.name for path in VERSIONED.iterdir() if path.is_file())
    for name in names:
        if name == "README.md":
            assert (LATEST / name).read_text(encoding="utf-8") == absolutize_data_links(
                (VERSIONED / name).read_text(encoding="utf-8"),
                "latest/transport-raci",
            )
        else:
            assert (LATEST / name).read_bytes() == (VERSIONED / name).read_bytes(), name


def test_roles_reference_party_vocabulary_uris() -> None:
    roles = read_csv(LATEST / "assignment-roles.csv")
    assert roles
    for role in roles:
        assert role["party"].startswith(
            "https://data.publicinformation.ie/ns/transport-raci-party#")
        assert role["role"] in {"R", "A", "C", "I"}


def test_every_assignment_is_scoped_to_meath() -> None:
    assignments = read_csv(LATEST / "assignments.csv")
    assert assignments
    assert {row["applies_to"] for row in assignments} == {MEATH}


def test_coverage_totals_and_a_not_assessed_row() -> None:
    rows = read_csv(LATEST / "rows.csv")
    assert len(rows) == 613
    assert sum(1 for row in rows if row["coverage"] == "Assessed") == 605
    assert sum(1 for row in rows if row["coverage"] == "Not assessed") == 8
    gap = next(row for row in rows if row["row_id"] == "RT-17.S3")
    assert gap["coverage"] == "Not assessed"
    assert gap["assessed_lines"] == "0"


def test_wide_view_reads_the_expected_line() -> None:
    wide = read_csv(LATEST / "raci-wide.csv")
    assert len(wide) == 655
    line = next(row for row in wide if row["row_id"] == "RT-09.S12")
    assert line["A"] == (
        "Chief Executive and executive of Meath County Council")
    assert line["evidence"] == "Set by law"


def test_rows_and_wide_view_carry_the_primary_grouping_cofog_class() -> None:
    row = next(row for row in read_csv(LATEST / "rows.csv")
               if row["row_id"] == "RT-02.S2")
    expected = ("RT1", "04.5.1", "Road transport")
    assert (row["grouping_id"], row["cofog_code"], row["cofog_label"]) == expected
    line = next(row for row in read_csv(LATEST / "raci-wide.csv")
                if row["assignment_id"] == "RT-02.S2")
    assert (line["grouping_id"], line["cofog_code"], line["cofog_label"]) == expected


def test_a_grouping_without_a_cofog_class_leaves_the_cells_empty() -> None:
    # X7 has no COFOG class in the master; the build must not invent one.
    lines = [row for row in read_csv(LATEST / "raci-wide.csv")
             if row["grouping_id"] == "X7"]
    assert lines
    assert {(row["cofog_code"], row["cofog_label"]) for row in lines} == {("", "")}


def test_the_level_4_notation_follows_the_cofog_columns() -> None:
    with (LATEST / "rows.csv").open(encoding="utf-8", newline="") as handle:
        assert next(csv.reader(handle))[:7] == [
            "row_id", "activity", "grouping_id", "cofog_code", "cofog_label",
            "l4_code", "l4_label"]
    with (LATEST / "raci-wide.csv").open(encoding="utf-8", newline="") as handle:
        assert next(csv.reader(handle))[:9] == [
            "row_id", "assignment_id", "activity_id", "activity", "grouping_id",
            "cofog_code", "cofog_label", "l4_code", "l4_label"]
    row = next(row for row in read_csv(LATEST / "rows.csv")
               if row["row_id"] == "RT-02.S2")
    assert (row["l4_code"], row["l4_label"]) == (
        "04.5.1.1", "Road network infrastructure")
    line = next(row for row in read_csv(LATEST / "raci-wide.csv")
                if row["assignment_id"] == "RT-02.S2")
    assert (line["l4_code"], line["l4_label"]) == (
        "04.5.1.1", "Road network infrastructure")


def test_an_unanchored_grouping_reads_x_none() -> None:
    for activity_id in ("X-06", "X-17"):
        line = next(row for row in read_csv(LATEST / "raci-wide.csv")
                    if row["activity_id"] == activity_id)
        assert line["l4_code"] == "x-none"
        assert (line["cofog_code"], line["cofog_label"]) == ("", "")


def test_json_groupings_carry_the_level_4_term() -> None:
    payload = json.loads(
        (LATEST / "transport-raci.json").read_text(encoding="utf-8"))
    groupings = [grouping for activity in payload["activities"]
                 for grouping in activity["groupings"]]
    rt1 = next(grouping for grouping in groupings
               if grouping["grouping_id"] == "RT1")
    assert rt1["l4_code"] == "04.5.1.1"
    assert rt1["l4_uri"] == (
        "https://data.publicinformation.ie/ns/cofog-1999-x-transport#04.5.1.1")
    x7 = next(grouping for grouping in groupings
              if grouping["grouping_id"] == "X7")
    assert x7["l4_code"] == "x-none"


def test_wide_view_puts_row_id_first_and_keeps_assignment_id_unique() -> None:
    with (LATEST / "raci-wide.csv").open(encoding="utf-8", newline="") as handle:
        header = next(csv.reader(handle))
    assert header[:2] == ["row_id", "assignment_id"]
    wide = read_csv(LATEST / "raci-wide.csv")
    assert len({row["assignment_id"] for row in wide}) == len(wide)
    assert any(row["row_id"] != row["assignment_id"] for row in wide)


PROPER_NAMES_IN_LOWER_CASE = {"daa", "daa plc"}
# A label may open with a legal section reference ("s.38 route"); the
# citation keeps its own form.
SECTION_REFERENCE = re.compile(r"^ss?\.\d")


def _starts_with_capital(value: str) -> bool:
    return (value in PROPER_NAMES_IN_LOWER_CASE
            or bool(SECTION_REFERENCE.match(value))
            or value[:1].isupper() or value[:1].isdigit())


def test_human_readable_labels_start_with_a_capital() -> None:
    wide = read_csv(LATEST / "raci-wide.csv")
    values = [(column, row[column]) for row in wide
              for column in ("activity", "cofog_label", "stage", "variant",
                             "evidence", "jurisdiction") if row[column]]
    for row in wide:
        for role in ("R", "A", "C", "I"):
            values += [(role, party) for party in row[role].split("; ") if party]
    for row in read_csv(LATEST / "rows.csv"):
        values += [("coverage", row["coverage"])]
        if row["cofog_label"]:
            values.append(("cofog_label", row["cofog_label"]))
    values += [("variants.label", row["label"])
               for row in read_csv(LATEST / "variants.csv")]
    for name in ("transport-raci-party", "raci-evidence-level"):
        concepts = json.loads((PUBLIC / "vocabularies" / f"{name}.json")
                              .read_text(encoding="utf-8"))["concepts"]
        for concept in concepts:
            for field in ("name", "plain_label"):
                values.append((f"{name}.{field}", concept[field]))
    bad = sorted({(column, value) for column, value in values
                  if not _starts_with_capital(value)})
    assert bad == []


def test_no_party_cell_starts_with_an_article() -> None:
    for row in read_csv(LATEST / "raci-wide.csv"):
        for role in ("R", "A", "C", "I"):
            for party in filter(None, row[role].split("; ")):
                assert not party.lower().startswith("the "), (
                    row["assignment_id"], role, party)


def test_json_and_csv_tables_agree() -> None:
    payload = json.loads(
        (LATEST / "transport-raci.json").read_text(encoding="utf-8"))
    json_assignments = set()
    json_roles = set()
    for activity in payload["activities"]:
        for stage in activity["stages"]:
            for assignment in stage["assignments"]:
                json_assignments.add(assignment["assignment_id"])
                for role in assignment["roles"]:
                    json_roles.add((assignment["assignment_id"],
                                    role["role"], role["party_id"],
                                    role["qualifier"]))
    csv_assignments = {
        row["assignment_id"] for row in read_csv(LATEST / "assignments.csv")}
    csv_roles = {
        (row["assignment_id"], row["role"],
         row["party"].rsplit("#", 1)[1], row["qualifier"])
        for row in read_csv(LATEST / "assignment-roles.csv")}
    assert json_assignments == csv_assignments
    assert json_roles == csv_roles


def test_no_local_authority_role_is_derived() -> None:
    wide = {row["assignment_id"]: row
            for row in read_csv(LATEST / "raci-wide.csv")}
    national_roads = wide["RT-25.S13a~national-managed-roads"]
    assert national_roads["no_local_authority_role"] == "true"
    assert "Meath County Council" not in (
        national_roads["R"] + national_roads["A"]
        + national_roads["C"] + national_roads["I"])
    active_travel = wide["RT-09.S12"]
    assert active_travel["no_local_authority_role"] == "false"
    # A council organ with a role reads false even on a thin line.
    assert wide["RT-10.S11"]["no_local_authority_role"] == "false"
    # No Accountable party: not established, never "no role".
    for assignment_id in (
            "RT-10.S11~royal-canal-greenway-waterways-ireland-land",
            "RT-10.S12~royal-canal-greenway-waterways-ireland-land",
            "RT-13.S12~nta-delivered-busconnects"):
        assert wide[assignment_id]["no_local_authority_role"] == "unknown"
        assert wide[assignment_id]["A"] == ""
    assert {row["no_local_authority_role"] for row in wide.values()} == {
        "true", "false", "unknown"}


def test_no_local_authority_role_is_typed_in_json_and_csvw() -> None:
    wide = {row["assignment_id"]: row["no_local_authority_role"]
            for row in read_csv(LATEST / "raci-wide.csv")}
    assert set(wide.values()) == {"true", "false", "unknown"}
    payload = json.loads(
        (LATEST / "transport-raci.json").read_text(encoding="utf-8"))
    cell = {True: "true", False: "false", None: "unknown"}
    seen = {}
    for activity in payload["activities"]:
        for stage in activity["stages"]:
            for assignment in stage["assignments"]:
                value = assignment["no_local_authority_role"]
                assert value is None or isinstance(value, bool)
                assert cell[value] == wide[assignment["assignment_id"]]
                seen[assignment["assignment_id"]] = value
    assert len(seen) == len(wide)
    unknown = sorted(key for key, value in seen.items() if value is None)
    assert unknown == sorted([
        "RT-10.S11~royal-canal-greenway-waterways-ireland-land",
        "RT-10.S12~royal-canal-greenway-waterways-ireland-land",
        "RT-13.S5G~nta-delivered-busconnects",
        "RT-13.S12~nta-delivered-busconnects",
    ])
    assert all(wide[key] == "unknown" for key in unknown)
    metadata = json.loads(
        (LATEST / "raci-wide.csv-metadata.json").read_text(encoding="utf-8"))
    column = next(column for column in metadata["tableSchema"]["columns"]
                  if column["name"] == "no_local_authority_role")
    assert column["datatype"] == "boolean"
    assert column["null"] == "unknown"
    assert "format" not in column


def test_organ_labels_name_the_council_from_the_jurisdiction() -> None:
    parties = json.loads((PUBLIC / "vocabularies" / "transport-raci-party.json")
                         .read_text(encoding="utf-8"))
    labels = {concept["notation"]: concept["plain_label"]
              for concept in parties["concepts"]}
    assert labels["LA-M"] == "Elected members of the council"
    assert labels["LA-CE"] == "Chief Executive and executive of the council"
    for concept in parties["concepts"]:
        assert "Meath" not in concept["plain_label"]
    wide = {row["assignment_id"]: row
            for row in read_csv(LATEST / "raci-wide.csv")}
    assert wide["RT-24.S13a"]["A"] == "Elected members of Meath County Council"


def test_catalogue_download_urls_are_versioned() -> None:
    rdflib = pytest.importorskip("rdflib")
    graph = rdflib.Graph()
    graph.parse(PUBLIC / "catalog" / "dataset-transport-raci.ttl",
                format="turtle")
    dcat = rdflib.Namespace("http://www.w3.org/ns/dcat#")
    downloads = [str(value) for value in graph.objects(None, dcat.downloadURL)]
    access = [str(value) for value in graph.objects(None, dcat.accessURL)]
    assert len(downloads) == 11
    for url in downloads:
        assert url.startswith(
            "https://data.publicinformation.ie/v0.17.0/transport-raci/"), url
        relative = url.removeprefix("https://data.publicinformation.ie/")
        assert (PUBLIC / relative).exists(), url
    for url in access:
        assert url.startswith(
            "https://data.publicinformation.ie/latest/transport-raci/"), url


def test_readme_gives_a_correction_route_and_keeps_variant_labels() -> None:
    readme = (LATEST / "README.md").read_text(encoding="utf-8")
    catalogue = (PUBLIC / "catalog" / "dataset-transport-raci.ttl").read_text(
        encoding="utf-8")
    email = re.search(r"vcard:hasEmail <mailto:([^>]+)>", catalogue)
    assert email
    assert f"email {email.group(1)}" in readme
    assert "(Garda-run event closures (e.g. Slane 2026))" in readme
    assert "NTA-delivered (BusConnects, GDA)" in readme
    assert "Royal Canal Greenway (Waterways Ireland land)" in readme


def test_scope_statement_is_in_readme_and_llms() -> None:
    for name in ("README.md", "llms.txt"):
        text = (LATEST / name).read_text(encoding="utf-8")
        assert SCOPE in text, name


def test_llms_links_resolve_in_the_tree() -> None:
    text = (LATEST / "llms.txt").read_text(encoding="utf-8")
    links = re.findall(r"\((https://data\.publicinformation\.ie/[^)]+)\)", text)
    assert links
    for link in links:
        relative = link.removeprefix("https://data.publicinformation.ie/")
        assert (PUBLIC / relative).exists(), link


def test_llms_links_every_version_readme_on_disk() -> None:
    text = (LATEST / "llms.txt").read_text(encoding="utf-8")
    readmes = sorted(PUBLIC.glob("v*/transport-raci/README.md"))
    assert readmes
    for readme in readmes:
        version_dir = readme.parent.parent.name
        link = (f"https://data.publicinformation.ie/{version_dir}"
                "/transport-raci/README.md")
        assert f"({link})" in text, link
    assert "[Version 0.12.0]" in text and "[Version 0.11.0]" in text


def test_methodology_is_hand_written_and_leak_safe() -> None:
    methodology = (LATEST / "METHODOLOGY.md").read_text(encoding="utf-8")
    assert "14 scenarios" in methodology
    assert SCOPE in methodology
    assert not LEAK_REF.search(methodology)


def test_leak_check_passes_on_real_output() -> None:
    master = load_master()
    assert generator.check(master, generator.build_all(master, load_crosswalk())) == []


def test_leak_check_fails_on_an_internal_reference() -> None:
    master = load_master()
    outputs = generator.build_all(master, load_crosswalk())
    outputs[LATEST / "bad.md"] = b"See F9 and Decision 4."
    with pytest.raises(SystemExit):
        generator.check(master, outputs)


@pytest.mark.parametrize("text", [
    "Department of Education (v0.4)", "v0.4: S6 added.", "Retired in v0.3.",
    "Post-construction party UNVERIFIED (v0.4 correction).",
])
def test_leak_check_fails_on_a_version_marker(text: str) -> None:
    master = load_master()
    outputs = generator.build_all(master, load_crosswalk())
    outputs[LATEST / "bad.md"] = text.encode("utf-8")
    with pytest.raises(SystemExit):
        generator.check(master, outputs)


def test_version_pattern_spares_dataset_urls() -> None:
    assert INTERNAL_REF.search("(v0.4)")
    assert INTERNAL_REF.search("v0.4: the order moves")
    assert INTERNAL_REF.search("Retired in v0.3.")
    assert not LEAK_REF.search(
        "https://data.publicinformation.ie/v0.2.0/transport-raci/README.md")
    assert not LEAK_REF.search("owl:versionInfo \"0.12.0\"")


def test_published_files_carry_no_version_marker() -> None:
    master = load_master()
    for path, data in generator.build_all(master, load_crosswalk()).items():
        if path.suffix in {".csv", ".json", ".ttl", ".md", ".html", ".txt"}:
            assert not LEAK_REF.search(data.decode("utf-8")), path


def test_missing_public_note_blocks_the_build() -> None:
    master = load_master()
    assignment = master.assignments[0]
    leaked = replace(assignment, note="See F9.", public_note="")
    broken = replace(master, assignments=[leaked, *master.assignments[1:]])
    outputs = generator.build_all(master, load_crosswalk())
    with pytest.raises(SystemExit):
        generator.check(broken, outputs)


def test_catalogue_parses_with_provenance() -> None:
    rdflib = pytest.importorskip("rdflib")
    from rdflib.namespace import DCTERMS, OWL

    graph = rdflib.Graph()
    graph.parse(PUBLIC / "catalog" / "dataset-transport-raci.ttl",
                format="turtle")
    dataset = rdflib.URIRef(
        "https://data.publicinformation.ie/dataset/transport-raci")
    assert list(graph.objects(dataset, DCTERMS.provenance))
    assert list(graph.objects(dataset, DCTERMS.spatial)) == [
        rdflib.URIRef(MEATH)]
    assert list(graph.objects(dataset, DCTERMS.license)) == [
        rdflib.URIRef("https://creativecommons.org/licenses/by/4.0/")]
    assert [str(value) for value in graph.objects(dataset, OWL.versionInfo)] == [
        "0.17.0"]
    assert list(graph.objects(
        dataset, rdflib.URIRef("http://www.w3.org/ns/adms#status")))
    derived = {str(value) for value in graph.objects(
        dataset, rdflib.URIRef("http://www.w3.org/ns/prov#wasDerivedFrom"))}
    urls = set()
    for source in read_csv(LATEST / "sources.csv"):
        for url in source["urls"].split(";"):
            if url.strip():
                urls.add(url.strip())
    assert derived == urls
    assert any("public-bodies" in str(value)
               for value in graph.objects(dataset, DCTERMS.relation))
    assert any("cofog" in str(value)
               for value in graph.objects(dataset, DCTERMS.relation))


# ---------------------------------------------------------------------------
# CSVW metadata: descriptions, types, separators, foreign keys


def metadata_files(directory: Path) -> dict[str, dict]:
    return {path.name.removesuffix("-metadata.json"):
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(directory.glob("*.csv-metadata.json"))}


def check_foreign_keys(directory: Path) -> list[str]:
    """Return one message per foreign-key value that does not resolve."""
    problems: list[str] = []
    for csv_name, metadata in metadata_files(directory).items():
        schema = metadata["tableSchema"]
        columns = {column["name"]: column for column in schema["columns"]}
        rows = read_csv(directory / csv_name)
        for key in schema.get("foreignKeys", []):
            local = key["columnReference"]
            reference = key["reference"]
            targets = {row[reference["columnReference"]]
                       for row in read_csv(directory / reference["resource"])}
            separator = columns[local].get("separator")
            for row in rows:
                cell = row[local]
                values = ([part.strip() for part in cell.split(separator)]
                          if separator else [cell.strip()])
                for value in values:
                    if value and value not in targets:
                        problems.append(
                            f"{csv_name}.{local}={value!r} not in "
                            f"{reference['resource']}")
    return problems


def test_csvw_tables_and_columns_are_described_and_typed() -> None:
    files = metadata_files(LATEST)
    assert sorted(files) == sorted(f"{n}.csv" for n in generator.DATASET_TABLES)
    for csv_name, metadata in files.items():
        assert metadata["dc:description"].strip(), csv_name
        header = next(csv.reader(
            (LATEST / csv_name).open(encoding="utf-8", newline="")))
        names = [column["name"] for column in metadata["tableSchema"]["columns"]]
        assert names == header, csv_name
        for column in metadata["tableSchema"]["columns"]:
            assert column["dc:description"].strip(), (csv_name, column["name"])
            assert column["datatype"], (csv_name, column["name"])


def test_csvw_assessed_lines_is_integer_and_flag_is_boolean() -> None:
    for csv_name in ("rows.csv", "raci-wide.csv"):
        metadata = metadata_files(LATEST)[csv_name]
        columns = {c["name"]: c for c in metadata["tableSchema"]["columns"]}
        if csv_name == "rows.csv":
            assert columns["assessed_lines"]["datatype"] == "integer"
        else:
            flag = columns["no_local_authority_role"]
            assert flag["datatype"] == "boolean"
            assert flag["null"] == "unknown"


def test_csvw_declares_multi_value_separators() -> None:
    files = metadata_files(LATEST)
    for csv_name, column in (("sources.csv", "urls"),
                             ("raci-wide.csv", "sources")):
        columns = {c["name"]: c for c in files[csv_name]["tableSchema"]["columns"]}
        assert columns[column]["separator"] == ";"


def test_csvw_declares_the_expected_foreign_keys() -> None:
    declared = {
        (csv_name, key["columnReference"], key["reference"]["resource"],
         key["reference"]["columnReference"])
        for csv_name, metadata in metadata_files(LATEST).items()
        for key in metadata["tableSchema"].get("foreignKeys", [])}
    assert declared == {
        ("assignment-roles.csv", "assignment_id", "assignments.csv", "assignment_id"),
        ("assignment-sources.csv", "assignment_id", "assignments.csv", "assignment_id"),
        ("assignment-sources.csv", "source_id", "sources.csv", "source_id"),
        ("assignments.csv", "variant", "variants.csv", "variant_id"),
        ("raci-wide.csv", "assignment_id", "assignments.csv", "assignment_id"),
        ("raci-wide.csv", "row_id", "rows.csv", "row_id"),
    }


def test_csvw_foreign_keys_resolve() -> None:
    assert check_foreign_keys(LATEST) == []


def test_csvw_foreign_key_check_fails_when_a_target_is_removed(
        tmp_path: Path) -> None:
    copy = tmp_path / "transport-raci"
    copy.mkdir()
    for path in LATEST.glob("*.csv*"):
        (copy / path.name).write_bytes(path.read_bytes())
    assert check_foreign_keys(copy) == []
    target = read_csv(copy / "sources.csv")[0]["source_id"]
    rows = [row for row in read_csv(copy / "sources.csv")
            if row["source_id"] != target]
    with (copy / "sources.csv").open("w", encoding="utf-8", newline="") as h:
        writer = csv.DictWriter(h, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    problems = check_foreign_keys(copy)
    assert problems
    assert any(repr(target) in problem for problem in problems)


def test_csvw_required_columns_have_no_empty_cells() -> None:
    seen = 0
    for csv_name, metadata in metadata_files(LATEST).items():
        rows = read_csv(LATEST / csv_name)
        for column in metadata["tableSchema"]["columns"]:
            if column.get("required"):
                seen += 1
                assert all(row[column["name"]].strip() for row in rows), (
                    csv_name, column["name"])
    assert seen


def test_metadata_bytes_rejects_an_undocumented_column() -> None:
    with pytest.raises(ValueError, match="undocumented_column"):
        generator.metadata_bytes(
            "rows.csv", ["row_id", "undocumented_column"], ["row_id"],
            set(), table="rows")


SCHEMA_URL = "https://data.publicinformation.ie/schemas/transport-raci.schema.json"
SCHEMA_PATH = PUBLIC / "schemas" / "transport-raci.schema.json"


def load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def load_published_json() -> dict:
    return json.loads(
        (LATEST / "transport-raci.json").read_text(encoding="utf-8"))


def first_assignment(data: dict) -> dict:
    for activity in data["activities"]:
        for stage in activity["stages"]:
            if stage["assignments"]:
                return stage["assignments"][0]
    raise AssertionError("no assignments")


def test_schema_is_valid_draft_2020_12() -> None:
    from jsonschema import Draft202012Validator

    schema = load_schema()
    Draft202012Validator.check_schema(schema)
    assert schema["$id"] == SCHEMA_URL
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"


def test_schema_file_matches_generator() -> None:
    assert SCHEMA_PATH.read_bytes() == generator.json_bytes(
        generator.json_schema(load_master()))


def test_published_json_validates_against_schema() -> None:
    from jsonschema import Draft202012Validator

    Draft202012Validator(load_schema()).validate(load_published_json())


def test_schema_rejects_an_extra_assignment_property() -> None:
    import copy

    from jsonschema import Draft202012Validator

    data = copy.deepcopy(load_published_json())
    first_assignment(data)["unexpected"] = True
    assert list(Draft202012Validator(load_schema()).iter_errors(data))


def test_schema_allows_an_empty_roles_array() -> None:
    import copy

    from jsonschema import Draft202012Validator

    data = copy.deepcopy(load_published_json())
    first_assignment(data)["roles"] = []
    Draft202012Validator(load_schema()).validate(data)


def test_schema_requires_the_level_4_fields_on_a_grouping() -> None:
    import copy

    from jsonschema import Draft202012Validator

    schema = load_schema()
    grouping = schema["$defs"]["grouping"]
    assert grouping["required"] == list(grouping["properties"])
    assert {"l4_code", "l4_uri"} <= set(grouping["properties"])
    assert grouping["properties"]["l4_uri"]["format"] == "uri"

    data = copy.deepcopy(load_published_json())
    del data["activities"][0]["groupings"][0]["l4_code"]
    assert list(Draft202012Validator(schema).iter_errors(data))


def test_schema_enums_and_descriptions() -> None:
    schema = load_schema()
    defs = schema["$defs"]
    assert defs["role"]["properties"]["role"]["enum"] == ["R", "A", "C", "I"]
    assert defs["stage"]["properties"]["coverage"]["enum"] == [
        "assessed", "not assessed"]
    assert set(defs["activity"]["properties"]["status"]["enum"]) == {
        "active", "retired", "placeholder"}
    assert set(defs["cofog"]["properties"]["status"]["enum"]) == {
        "confirmed", "candidate"}
    assert defs["evidenceId"]["enum"] == [
        level.evidence_id for level in load_master().evidence_levels]
    assert defs["assignment"]["properties"][
        "no_local_authority_role"]["type"] == ["boolean", "null"]

    def walk(node: dict, where: str) -> None:
        if node.get("type") == "object":
            assert node["additionalProperties"] is False, where
            assert node["required"] == list(node["properties"]), where
            assert node["description"], where
            for name, prop in node["properties"].items():
                if "$ref" not in prop:
                    assert prop.get("description"), f"{where}.{name}"
                walk(prop, f"{where}.{name}")
        if node.get("type") == "array":
            walk(node["items"], where + "[]")

    for name, definition in defs.items():
        walk(definition, name)
    walk(schema, "envelope")


def test_catalogue_json_distribution_conforms_to_schema() -> None:
    rdflib = pytest.importorskip("rdflib")
    from rdflib.namespace import DCAT, DCTERMS

    graph = rdflib.Graph()
    graph.parse(PUBLIC / "catalog" / "dataset-transport-raci.ttl",
                format="turtle")
    json_dists = [
        dist for dist in graph.subjects(rdflib.RDF.type, DCAT.Distribution)
        if str(next(graph.objects(dist, DCAT.mediaType), "")) ==
        "application/json"
        and str(next(graph.objects(dist, DCTERMS.title), "")) ==
        "transport-raci.json"]
    assert len(json_dists) == 1
    assert rdflib.URIRef(SCHEMA_URL) in set(
        graph.objects(json_dists[0], DCTERMS.conformsTo))


def test_readme_and_llms_link_the_schema() -> None:
    readme = (LATEST / "README.md").read_text(encoding="utf-8")
    llms = (LATEST / "llms.txt").read_text(encoding="utf-8")
    assert f"({SCHEMA_URL})" in readme
    assert "(../../schemas/transport-raci.schema.json)" in (
        VERSIONED / "README.md").read_text(encoding="utf-8")
    assert (LATEST / "../../schemas/transport-raci.schema.json").resolve(
        ).exists()
    assert f"({SCHEMA_URL})" in llms


@pytest.mark.parametrize("name", [
    "rows.csv", "assignments.csv", "assignment-roles.csv",
    "assignment-sources.csv", "raci-wide.csv", "variants.csv",
    "sources.csv", "boundary-rules.csv"])
def test_0_17_changes_no_row_or_assignment(name: str) -> None:
    previous = PUBLIC / "v0.16.0" / "transport-raci" / name
    assert (PUBLIC / "v0.17.0" / "transport-raci" / name).read_bytes() == previous.read_bytes()
