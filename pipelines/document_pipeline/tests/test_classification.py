"""Policy areas and document classification (change classify-documents)."""
import pytest

import policy_areas as pa
from documents import load_documents

POLICY = "greater-dublin-area-transport-strategy"
VOCAB = {
    "walking-and-cycling": {"status": "active", "replaced_by": []},
    "old-area": {"status": "deprecated", "replaced_by": ["walking-and-cycling", "public-transport"]},
    "public-transport": {"status": "active", "replaced_by": []},
}


def _areas(tmp_path, text):
    path = tmp_path / "policy_areas.yml"
    path.write_text(text, encoding="utf-8")
    return pa.load_policy_areas(path, vocabulary=VOCAB, policy_ids={POLICY})


def test_areas_file_maps_policy_to_area(tmp_path):
    assert _areas(tmp_path, f"{POLICY}: public-transport\n") == {POLICY: "public-transport"}


@pytest.mark.parametrize("text, match", [
    (f"{POLICY}: nowhere\n", rf"{POLICY}.*unknown area 'nowhere'"),
    (f"{POLICY}: old-area\n", rf"{POLICY}.*deprecated.*walking-and-cycling, public-transport"),
    ("no-such-policy: public-transport\n", "no-such-policy"),
    (f"{POLICY}: public-transport\n{POLICY}: walking-and-cycling\n", "twice"),
])
def test_areas_file_rejects(tmp_path, text, match):
    with pytest.raises(ValueError, match=match):
        _areas(tmp_path, text)


def _document(tmp_path, *, role="primary", areas=None, **lines):
    lines.setdefault("doc_type", "progress-report" if role == "progress-report" else "plan")
    plan = ""
    if role == "progress-report":  # a report must name its plan
        lines = {**lines, "role": "report", "reports_on": "the-plan"}
        plan = ("  - doc_slug: the-plan\n    title: P\n    url: https://example.org/p.pdf\n"
                f"    policy_id: {POLICY}\n    policy_role: primary\n    doc_type: plan\n")
    extra = "".join(f"    {key}: {value}\n" for key, value in lines.items() if value is not None)
    path = tmp_path / "documents.yml"
    path.write_text(
        "converter_default: marker\ndocuments:\n"
        f"{plan}"
        "  - doc_slug: the-doc\n    title: T\n    url: https://example.org/a.pdf\n"
        f"    policy_id: {POLICY}\n    policy_role: {role}\n{extra}", encoding="utf-8")
    return load_documents(path, policy_ids={POLICY},
                          policy_areas={POLICY: "public-transport"} if areas is None else areas)[-1]


def test_document_takes_its_policys_area_and_classification(tmp_path):
    record = _document(tmp_path, role="progress-report", period="{start_year: 2025, end_year: 2025}",
                       reported_parts="{unit: quarter, covered: [2, 3], total: 4}")
    assert record["policy_area"] == "public-transport"
    assert record["doc_type"] == "progress-report"
    assert record["period"] == {"start_year": 2025, "end_year": 2025}
    assert record["reported_parts"] == {"unit": "quarter", "covered": [2, 3], "total": 4}


def test_no_period_and_end_only_period(tmp_path):
    assert _document(tmp_path)["period"] is None
    assert _document(tmp_path)["reported_parts"] is None
    assert _document(tmp_path, period="{end_year: 2050}")["period"] == {"start_year": None, "end_year": 2050}


def test_policy_without_an_area_is_named(tmp_path):
    with pytest.raises(ValueError, match=rf"{POLICY}.*no policy area"):
        _document(tmp_path, areas={})


def test_document_cannot_state_its_own_area(tmp_path):
    with pytest.raises(ValueError, match="policy_area"):
        _document(tmp_path, policy_area="public-transport")


@pytest.mark.parametrize("role, lines", [
    ("primary", {"doc_type": None}),
    ("primary", {"doc_type": "review"}),
    ("progress-report", {"doc_type": "plan"}),
    ("primary", {"doc_type": "progress-report"}),
    ("primary", {"period": "2025"}),
    ("primary", {"period": "{start_year: 2025}"}),
    ("primary", {"period": "{start_year: 2026, end_year: 2025}"}),
    ("primary", {"period": "{start_year: 25, end_year: 2025}"}),
    ("primary", {"period": "{end_year: 2025, month: 4}"}),
    ("primary", {"reported_parts": "{unit: quarter, covered: [1], total: 4}"}),
    ("progress-report", {"reported_parts": "{unit: month, covered: [1], total: 4}"}),
    ("progress-report", {"reported_parts": "{unit: quarter, covered: [5], total: 4}"}),
    ("progress-report", {"reported_parts": "{unit: quarter, covered: [0], total: 4}"}),
    ("progress-report", {"reported_parts": "{unit: quarter, covered: [3, 2], total: 4}"}),
    ("progress-report", {"reported_parts": "{unit: quarter, covered: [2, 2], total: 4}"}),
    ("progress-report", {"reported_parts": "{unit: quarter, covered: [], total: 4}"}),
    ("progress-report", {"reported_parts": "{unit: quarter, covered: [1]}"}),
])
def test_bad_classification_names_the_document(tmp_path, role, lines):
    with pytest.raises(ValueError, match="the-doc"):
        _document(tmp_path, role=role, **lines)


def test_the_committed_files_load():
    records = load_documents()
    assert all(r["doc_type"] and r["policy_area"] for r in records)
