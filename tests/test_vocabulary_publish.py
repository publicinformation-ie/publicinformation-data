"""Tests for the shared scheme generator (src/lib/vocabulary_publish.py) and build_semantics.py."""
import copy
import csv
import io
import json
import re
from datetime import date
from pathlib import Path

import pytest
import yaml

from scripts import build_semantics as bs
from src.lib import vocabulary_publish as vp

BASE_SOURCE = {
    "scheme": {
        "id": "demo", "title": "Demo scheme", "scope_note": "A demo.", "license": "https://creativecommons.org/licenses/by/4.0/",
        "steward": "PublicInformation.ie", "version": "1.0.0", "issued": "2026-12-17", "status": "active",
        "changelog": [{"version": "1.0.0", "date": "2026-12-17", "note": "First release."}],
    },
    "review": {"reviewed_by": "Tester", "reviewed_on": "2026-12-17"},
    "concepts": [
        {"notation": "alpha", "label": "Alpha", "definition": "The first one.", "status": "active",
         "hidden_labels": ["a-one"], "scope_note": "Not beta."},
        {"notation": "beta", "label": "Beta, the second", "definition": "The second one.", "status": "active"},
    ],
}


def src(**changes):
    d = copy.deepcopy(BASE_SOURCE)
    for k, v in changes.items():
        d[k] = v
    return d


def write_repo(tmp_path: Path, source: dict, name="demo") -> Path:
    (tmp_path / "reference/semantics/schemes").mkdir(parents=True, exist_ok=True)
    (tmp_path / "public").mkdir(exist_ok=True)
    (tmp_path / f"reference/semantics/schemes/{name}.yml").write_text(yaml.safe_dump(source, sort_keys=False))
    return tmp_path


# --- validation (1.1) -------------------------------------------------------

@pytest.mark.parametrize("field", ["id", "title", "scope_note", "license", "steward", "version", "issued", "status", "changelog"])
def test_missing_scheme_field_fails(field):
    s = src()
    del s["scheme"][field]
    with pytest.raises(vp.SchemeError, match=field):
        vp.parse_scheme(s)


def test_missing_steward_names_scheme_and_field():
    s = src()
    s["scheme"]["steward"] = ""
    with pytest.raises(vp.SchemeError, match=r"scheme 'demo'.*steward"):
        vp.parse_scheme(s)


def test_missing_definition_names_concept():
    s = src()
    s["concepts"][1]["definition"] = "  "
    with pytest.raises(vp.SchemeError, match=r"'beta'.*definition"):
        vp.parse_scheme(s)


def test_irish_label_needs_verifier():
    s = src()
    s["concepts"][0]["label_ga"] = "Alfa"
    with pytest.raises(vp.SchemeError, match="verifier"):
        vp.parse_scheme(s)
    s["concepts"][0]["label_ga_verified_by"] = "Reviewer"
    assert vp.parse_scheme(s).concepts[0].label_ga == "Alfa"


def test_alias_claimed_by_two_concepts_names_both():
    s = src()
    s["concepts"][0]["hidden_labels"] = ["shared"]
    s["concepts"][1]["hidden_labels"] = ["  SHARED "]
    with pytest.raises(vp.SchemeError, match=r"alpha.*beta|beta.*alpha"):
        vp.parse_scheme(s)


def test_alias_equal_to_other_concepts_preferred_label_fails():
    s = src()
    s["concepts"][0]["alt_labels"] = ["BETA, THE  SECOND"]
    with pytest.raises(vp.SchemeError, match="claimed by both"):
        vp.parse_scheme(s)


@pytest.mark.parametrize("bad", ["archived", ""])
def test_invalid_status(bad):
    s = src()
    s["concepts"][0]["status"] = bad
    with pytest.raises(vp.SchemeError):
        vp.parse_scheme(s)
    s = src()
    s["scheme"]["status"] = bad or None
    with pytest.raises(vp.SchemeError):
        vp.parse_scheme(s)


def test_duplicate_notation_and_bad_related():
    s = src()
    s["concepts"][1]["notation"] = "alpha"
    with pytest.raises(vp.SchemeError, match="duplicate"):
        vp.parse_scheme(s)
    s = src()
    s["concepts"][0]["related"] = ["gamma"]
    with pytest.raises(vp.SchemeError, match="unknown concept"):
        vp.parse_scheme(s)


def test_review_gate():
    s = src()
    del s["review"]
    with pytest.raises(vp.SchemeError, match="no review record"):
        vp.parse_scheme(s)
    assert vp.parse_scheme(s, require_review=False).reviewed_by is None


def test_code_derived_hidden_labels_join_uniqueness_check():
    with pytest.raises(vp.SchemeError, match="claimed by both"):
        vp.parse_scheme(src(), hidden_labels={"alpha": ["Beta, the second"]})
    sch = vp.parse_scheme(src(), hidden_labels={"alpha": ["ALPHA", "a-one", "Aleph"]})
    assert sch.concepts[0].hidden_labels == ["a-one", "Aleph"]


# --- writers (1.2) ------------------------------------------------------------

def rendered():
    return vp.render_scheme(vp.parse_scheme(src()), bound_datasets=["motions"], modified="2026-12-17")


def test_all_distributions_list_same_concepts():
    r = rendered()
    scheme = vp.parse_scheme(src())
    expected = {(scheme.concept_uri(c.notation), c.notation, c.label) for c in scheme.concepts}
    rows = list(csv.DictReader(io.StringIO(r["vocabularies/demo.csv"].decode())))
    assert {(x["uri"], x["notation"], x["name"]) for x in rows} == expected
    assert list(rows[0])[:4] == ["uri", "notation", "name", "description"]
    js = json.loads(r["vocabularies/demo.json"])
    assert {(c["uri"], c["notation"], c["name"]) for c in js["concepts"]} == expected
    ttl = r["vocabularies/demo.ttl"].decode()
    found = set(re.findall(r'<(\S+#(\w+))>\n    a skos:Concept ;\n    skos:notation "(\w+)" ;\n    skos:prefLabel "([^"]+)"@en', ttl))
    assert {(u, n, lab) for u, _, n, lab in found} == expected
    assert 'skos:hiddenLabel "a-one"' in ttl


def test_resolver_page_has_id_per_notation_and_links():
    page = rendered()["ns/demo/index.html"].decode()
    for n in ("alpha", "beta"):
        assert f'id="{n}"' in page
    assert "The first one." in page and "Not beta." in page
    assert "../../vocabularies/demo.ttl" in page and "Beta, the second" in page


def test_csvw_and_dcat_shape():
    r = rendered()
    csvw = json.loads(r["vocabularies/demo.csv-metadata.json"])
    assert [c["name"] for c in csvw["tableSchema"]["columns"]] == ["uri", "notation", "name", "description"]
    dcat = r["catalog/dataset-demo.ttl"].decode()
    assert 'owl:versionInfo "1.0.0"' in dcat and 'dct:modified "2026-12-17"' in dcat
    assert "dataset/motions" in dcat and "demo.csv-metadata.json" in dcat


def test_absence_flag_adds_column():
    s = src()
    s["concepts"][0]["absence_verified"] = True
    s["concepts"][1]["absence_verified"] = False
    r = vp.render_scheme(vp.parse_scheme(s))
    rows = list(csv.DictReader(io.StringIO(r["vocabularies/demo.csv"].decode())))
    assert [x["absence_verified"] for x in rows] == ["true", "false"]
    assert "pi:absenceVerified false" in r["vocabularies/demo.ttl"].decode()


# --- deprecate-not-delete and idempotence (1.3) --------------------------------

def test_removed_concept_fails_and_says_deprecate(tmp_path):
    repo = write_repo(tmp_path, src())
    bs.write(repo)
    s = src()
    s["concepts"] = s["concepts"][:1]
    write_repo(tmp_path, s)
    with pytest.raises(vp.SchemeError, match="deprecate"):
        bs.write(repo)
    assert any("deprecate" in p for p in bs.check(repo))


def test_deprecated_concept_is_kept(tmp_path):
    repo = write_repo(tmp_path, src())
    bs.write(repo)
    s = src()
    s["concepts"][1]["status"] = "deprecated"
    s["concepts"][1]["replaced_by"] = "alpha"
    write_repo(tmp_path, s)
    bs.write(repo)
    ttl = (repo / "public/vocabularies/demo.ttl").read_text()
    assert "owl:deprecated true" in ttl and "dct:isReplacedBy" in ttl


def snapshot(root: Path):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted((root / "public").rglob("*")) if p.is_file()}


def test_second_run_is_idempotent_including_modified(tmp_path):
    repo = write_repo(tmp_path, src())
    assert bs.write(repo) == ["demo"]
    # backdate dct:modified; an unchanged rerun must not restamp it
    cat = repo / "public/catalog/dataset-demo.ttl"
    cat.write_text(vp.MODIFIED_RE.sub(r"\g<1>2020-01-01\g<3>", cat.read_text()))
    before = snapshot(repo)
    assert bs.write(repo) == []
    assert snapshot(repo) == before
    assert bs.check(repo) == []


def test_change_restamps_modified(tmp_path):
    repo = write_repo(tmp_path, src())
    bs.write(repo)
    cat = repo / "public/catalog/dataset-demo.ttl"
    cat.write_text(vp.MODIFIED_RE.sub(r"\g<1>2020-01-01\g<3>", cat.read_text()))
    s = src()
    s["concepts"][0]["definition"] = "Changed."
    write_repo(tmp_path, s)
    assert bs.write(repo) == ["demo"]
    assert date.today().isoformat() in cat.read_text()


# --- build_semantics (1.4) --------------------------------------------------------

def test_check_with_no_sources_passes(tmp_path):
    (tmp_path / "public").mkdir()
    assert bs.check(tmp_path) == []


def test_check_fails_after_hand_edit(tmp_path):
    repo = write_repo(tmp_path, src())
    bs.write(repo)
    assert bs.check(repo) == []
    f = repo / "public/vocabularies/demo.csv"
    f.write_text(f.read_text() + "x,y,z,w\n")
    problems = bs.check(repo)
    assert problems == ["vocabularies/demo.csv differs from what build_semantics.py generates"]


def test_unreviewed_scheme_blocks_write_and_check(tmp_path):
    s = src()
    del s["review"]
    repo = write_repo(tmp_path, s)
    with pytest.raises(vp.SchemeError):
        bs.write(repo)
    assert bs.check(repo) and not (repo / "public/vocabularies/demo.ttl").exists()
    assert bs.write(repo, require_review=False) == ["demo"]


# --- COFOG mappings and several successors (classify-documents) ----------------

COFOG = {"04.5.2", "04.5.4", "05.6"}


def mapped_source():
    s = src()
    s["scheme"]["cofog_mapping"] = "required"
    s["concepts"][0]["cofog"] = ["04.5.2", "04.5.4"]
    s["concepts"][1]["cofog"] = ["05.6"]
    return s


def test_valid_cofog_codes_are_published_in_every_distribution():
    scheme = vp.parse_scheme(mapped_source(), cofog_codes=COFOG)
    files = {k: v.decode() for k, v in vp.render_scheme(scheme).items()}
    ttl = files["vocabularies/demo.ttl"]
    assert "skos:relatedMatch <https://data.publicinformation.ie/ns/cofog#04.5.2> ;" in ttl
    assert "04.5.4" in files["vocabularies/demo.csv"].splitlines()[1]
    concept = json.loads(files["vocabularies/demo.json"])["concepts"][0]
    assert concept["cofog"] == [f"https://data.publicinformation.ie/ns/cofog#{c}" for c in ("04.5.2", "04.5.4")]
    assert "04.5.4" in files["vocabularies/demo.md"] and "cofog#04.5.4" in files["ns/demo/index.html"]


def test_unknown_cofog_code_names_concept_and_code():
    s = mapped_source()
    s["concepts"][1]["cofog"] = ["99.9"]
    with pytest.raises(vp.SchemeError, match=r"'beta'.*'99\.9'"):
        vp.parse_scheme(s, cofog_codes=COFOG)


def test_active_concept_without_cofog_code_fails():
    s = mapped_source()
    del s["concepts"][1]["cofog"]
    with pytest.raises(vp.SchemeError, match=r"'beta'.*COFOG"):
        vp.parse_scheme(s, cofog_codes=COFOG)


def test_scheme_without_cofog_mapping_is_unchanged():
    files = vp.render_scheme(vp.parse_scheme(src()))
    assert b"cofog" not in b"".join(files.values()).lower()


def test_split_concept_names_both_successors():
    s = src()
    s["concepts"].append({"notation": "gamma", "label": "Gamma", "definition": "The third.", "status": "active"})
    s["concepts"].insert(0, {"notation": "old", "label": "Old", "definition": "Split.", "status": "deprecated",
                             "replaced_by": ["alpha", "gamma"]})
    files = {k: v.decode() for k, v in vp.render_scheme(vp.parse_scheme(s)).items()}
    ttl = files["vocabularies/demo.ttl"]
    assert ttl.count("dct:isReplacedBy") == 2
    old = json.loads(files["vocabularies/demo.json"])["concepts"][0]
    assert [u.rsplit("#")[1] for u in old["replaced_by"]] == ["alpha", "gamma"]
    s["concepts"][0]["replaced_by"] = ["alpha", "nope"]
    with pytest.raises(vp.SchemeError, match="unknown concept 'nope'"):
        vp.parse_scheme(s)


def test_cofog_codes_are_read_from_the_published_vocabulary(tmp_path):
    repo = write_repo(tmp_path, mapped_source())
    (repo / "public/vocabularies").mkdir(parents=True)
    (repo / "public/vocabularies/cofog-1999.csv").write_text("uri,notation,name,description\nu,05.6,Env,x\n")
    with pytest.raises(vp.SchemeError, match=r"'04\.5\.2'"):
        bs.load_schemes(repo)
