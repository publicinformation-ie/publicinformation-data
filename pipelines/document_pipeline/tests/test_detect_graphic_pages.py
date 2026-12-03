"""detect_graphic_pages: classifier fixtures and reconciliation with graphic_pages."""
import gzip
import json
from pathlib import Path

import pytest

from lib.file_utils import IncrementalWriter, read_json, write_json
from steps.detect_graphic_pages import process as dg

FIXTURES = Path(__file__).parent / "fixtures" / "detect_graphic_pages"
TH = dg.load_thresholds()


def _load(name):
    gz = FIXTURES / f"{name}.json.gz"
    if gz.exists():
        return json.loads(gzip.decompress(gz.read_bytes()))
    return json.loads((FIXTURES / f"{name}.json").read_text())


def _route(name):
    return dg.classify(dg.page_features(_load(name), TH), TH)


@pytest.mark.parametrize("name,route", [
    ("cycle_p003", "vector"),
    ("cycle_p004", "vector"),
])
def test_known_graphic_pages_are_candidates(name, route):
    assert _route(name) == route


def test_scanned_page_is_not_a_candidate():
    assert _route("capq4_p012") is None


def test_declared_scanned_page_is_not_candidate_but_rasterised(tmp_path):
    record = {"doc_slug": "d", "page_count": 12,
              "pages": [{"number": 12, "file": "p/012.json"}]}
    (tmp_path / "p").mkdir()
    write_json(tmp_path / "p" / "012.json", {"number": 12, **_load("capq4_p012")})
    result, errors = dg.detect_document(record, tmp_path, [12], TH)
    assert result["candidates"] == [] and result["rasterise_pages"] == [12]
    assert [e["error_type"] for e in errors] == ["GraphicPageNotCandidate"]


@pytest.mark.parametrize("name", ["strategy_p188", "strategy_p218"])
def test_text_pages_with_figures_are_not_candidates(name):
    assert _route(name) is None


def test_text_page_with_many_drawings_is_not_candidate():
    page = _load("strategy_p188")
    page["drawings"] = [{"bbox": [0, 0, page["width"], page["height"]]}] * 1000
    assert dg.classify(dg.page_features(page, TH), TH) is None


def test_features_values():
    f = dg.page_features(_load("strategy_p188"), TH)
    assert f["text_blocks"] == 9 and f["drawing_items"] == 1 and f["body_word_share"] > 0.9


# ---- reconciliation, with synthetic pages -------------------------------

def _write_doc(tmp_path, graphic_pages):
    """Document of 4 pages: 1 text, 2 vector map, 3 text, 4 vector map."""
    pages_dir = tmp_path / "pages" / "d"
    pages_dir.mkdir(parents=True)
    text = {"width": 600, "height": 800, "images": [], "drawings": [],
            "spans": [{"text": "word " * 20, "block": 0}]}
    image = {"width": 600, "height": 800, "images": [],
             "spans": [{"text": f"L{i}", "block": i} for i in range(12)],
             "drawings": [{"bbox": [0, 0, 600, 800]}] * 400}
    entries = []
    for n, page in enumerate([text, image, text, image], start=1):
        write_json(pages_dir / f"{n:03d}.json", {"number": n, **page})
        entries.append({"number": n, "file": f"pages/d/{n:03d}.json"})
    return {"doc_slug": "d", "page_count": 4, "pages": entries}


def _run(tmp_path, graphic_pages):
    record = _write_doc(tmp_path, graphic_pages)
    step_dir = tmp_path / "step"
    step_dir.mkdir()
    writer = IncrementalWriter(step_dir / "output.json", dg.STEP_NAME, key_field="doc_slug",
                               force=True)
    dg.process([record], tmp_path, {"d": graphic_pages} if graphic_pages else {},
               step_dir, writer, thresholds=TH)
    writer.finalize()
    out = read_json(step_dir / "output.json")["results"]
    errors = read_json(step_dir / "errors.json")
    return out, errors


def test_undeclared_candidate_is_informational(tmp_path):
    out, errors = _run(tmp_path, None)
    rec = out[0]
    assert rec["doc_id"] == "d" and rec["page_count"] == 4
    assert rec["candidates"] == [2, 4] and rec["declared"] == [] and rec["rasterise_pages"] == []
    assert rec["publishable"] is True
    assert sorted(e["context"]["page"] for e in errors
                  if e["error_type"] == "UndeclaredGraphicPage") == [2, 4]


def test_declared_non_candidate_is_logged_but_rasterised(tmp_path):
    out, errors = _run(tmp_path, [1, 2])
    rec = out[0]
    assert rec["rasterise_pages"] == [1, 2] and rec["publishable"] is True
    assert [(e["error_type"], e["context"]["page"]) for e in errors] == [
        ("UndeclaredGraphicPage", 4), ("GraphicPageNotCandidate", 1)]


def test_out_of_range_blocks_and_is_excluded(tmp_path):
    out, errors = _run(tmp_path, [2, 4, 9])
    rec = out[0]
    assert rec["declared"] == [2, 4, 9] and rec["rasterise_pages"] == [2, 4]
    assert rec["publishable"] is False
    assert rec["blocking_errors"] == [{"error_type": "GraphicPageOutOfRange", "page": 9}]
    assert [e["error_type"] for e in errors] == ["GraphicPageOutOfRange"]
