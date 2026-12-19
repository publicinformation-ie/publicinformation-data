"""Errors of skipped documents survive a non-forced resumable rerun.

Every changed step keeps a document's previous errors.json records when the
document is skipped, replaces them when the document is processed, drops
records for documents no longer in its input, and recomputes run-level records.
"""
import json

import pytest

from lib.file_utils import IncrementalWriter, read_json, write_json

from steps.assemble_html.process import process as assemble_html_process
from steps.assemble_sections.process import process as assemble_sections_process
from steps.build_action_files.process import process as build_action_files_process
from steps.check_companions.process import process as check_companions_process
from steps.clean_text.process import process as clean_text_process
from steps.detect_graphic_pages.process import process as detect_graphic_pages_process
from steps.detect_structure.process import process as detect_structure_process
from steps.extract_action_status.process import process as extract_action_status_process
from steps.extract_actions.process import process as extract_actions_process
from steps.extract_annex_status.process import process as extract_annex_status_process
from steps.extract_figures.process import process as extract_figures_process
from steps.extract_pages.process import process as extract_pages_process
from steps.fetch_pdfs.process import process as fetch_pdfs_process
from steps.fetch_status_annexes.process import process as fetch_status_annexes_process
from steps.ocr_pages.process import process as ocr_pages_process
from steps.rasterise_graphic_pages.process import process as rasterise_graphic_pages_process


def _err(slug="keep", message="old", field="doc_slug"):
    return {"step": "old", "timestamp": "2026-01-01T00:00:00+00:00",
            "error_type": "OldError", "error_message": message,
            "context": {field: slug}}


def _seeded_writer(step_dir, results, errors, *, step="old", key="doc_slug",
                   force=False):
    step_dir.mkdir(parents=True, exist_ok=True)
    write_json(step_dir / "output.json", {"metadata": {"step": step}, "results": results})
    write_json(step_dir / "errors.json", errors)
    return IncrementalWriter(step_dir / "output.json", step, key_field=key,
                             force=force)


def test_fetch_pdfs_skipped_document_keeps_errors(tmp_path):
    step_dir = tmp_path / "step"
    old = _err("keep")
    writer = _seeded_writer(step_dir, [{"doc_slug": "keep"}], [old])
    fetch_pdfs_process([{"doc_slug": "keep"}], step_dir, writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == [old]


def test_extract_pages_skipped_document_keeps_errors(tmp_path):
    step_dir = tmp_path / "step"
    old = _err("keep")
    writer = _seeded_writer(step_dir, [{"doc_slug": "keep"}], [old])
    extract_pages_process([{"doc_slug": "keep"}], tmp_path, step_dir, writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == [old]


def test_ocr_pages_skipped_document_keeps_errors(tmp_path):
    step_dir = tmp_path / "step"
    old = _err("keep")
    writer = _seeded_writer(step_dir, [{"doc_slug": "keep"}], [old])
    ocr_pages_process([{"doc_slug": "keep"}], tmp_path, {}, {}, step_dir, writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == [old]


def test_detect_structure_skipped_document_keeps_errors(tmp_path):
    step_dir = tmp_path / "step"
    old = _err("keep")
    writer = _seeded_writer(step_dir, [{"doc_slug": "keep"}], [old])
    detect_structure_process([{"doc_slug": "keep"}], tmp_path, step_dir, writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == [old]


def test_extract_figures_skipped_document_keeps_errors(tmp_path):
    step_dir = tmp_path / "step"
    old = _err("keep")
    writer = _seeded_writer(step_dir, [{"doc_slug": "keep"}], [old])
    extract_figures_process([{"doc_slug": "keep"}], tmp_path, {}, step_dir, writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == [old]


def test_clean_text_skipped_document_keeps_errors(tmp_path):
    step_dir = tmp_path / "step"
    old = _err("keep")
    writer = _seeded_writer(step_dir, [{"doc_slug": "keep"}], [old])
    clean_text_process([{"doc_slug": "keep"}], tmp_path, step_dir, writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == [old]


def test_extract_actions_skipped_document_keeps_errors(tmp_path):
    step_dir = tmp_path / "step"
    old = _err("keep")
    writer = _seeded_writer(step_dir, [{"doc_slug": "keep"}], [old])
    meta = {"keep": {"role": "plan", "policy_role": "action-plan"}}
    extract_actions_process([{"doc_slug": "keep"}], meta, step_dir, writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == [old]


def test_extract_action_status_skipped_document_keeps_errors(tmp_path):
    step_dir = tmp_path / "step"
    old = _err("keep")
    writer = _seeded_writer(step_dir, [{"doc_slug": "keep"}], [old])
    meta = {"keep": {"role": "report"}}
    extract_action_status_process([{"doc_slug": "keep"}], meta, step_dir, writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == [old]


def test_fetch_status_annexes_skipped_document_keeps_errors(tmp_path):
    step_dir = tmp_path / "step"
    annex = {"url": "https://example.org/a.xlsx", "format": "xlsx", "sha256": "a" * 64}
    doc = {"doc_slug": "keep", "status_annex": annex}
    (step_dir / "annexes").mkdir(parents=True)
    (step_dir / "annexes" / "keep.xlsx").write_bytes(b"x")
    old = _err("keep")
    writer = _seeded_writer(step_dir, [{
        "doc_slug": "keep", "status_annex": annex,
        "annex_path": "annexes/keep.xlsx"}], [old], step="fetch_status_annexes")
    fetch_status_annexes_process([doc], step_dir, writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == [old]


def test_extract_annex_status_skipped_document_keeps_errors(tmp_path):
    step_dir = tmp_path / "step"
    old = _err("keep")
    writer = _seeded_writer(step_dir, [{"doc_slug": "keep"}], [old],
                            step="extract_annex_status")
    records = [{"doc_slug": "keep", "annex_path": "keep.xlsx"}]
    extract_annex_status_process(records, {}, tmp_path, step_dir, writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == [old]


def test_detect_graphic_pages_skipped_document_keeps_errors(tmp_path):
    step_dir = tmp_path / "step"
    old = _err("keep")
    writer = _seeded_writer(step_dir, [{"doc_slug": "keep"}], [old])
    detect_graphic_pages_process([{"doc_slug": "keep"}], tmp_path, {}, step_dir,
                                 writer, thresholds={})
    writer.finalize()
    assert read_json(step_dir / "errors.json") == [old]


def test_rasterise_graphic_pages_skipped_document_keeps_errors(tmp_path):
    step_dir = tmp_path / "step"
    old = _err("keep", field="doc_id")
    writer = _seeded_writer(step_dir, [{"doc_id": "keep"}], [old], key="doc_id")
    rasterise_graphic_pages_process([{"doc_id": "keep"}], {}, step_dir, writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == [old]


def test_assemble_sections_skipped_document_keeps_errors(tmp_path):
    step_dir = tmp_path / "step"
    old = _err("keep")
    writer = _seeded_writer(step_dir, [{"doc_slug": "keep"}], [old])
    assemble_sections_process([{"doc_slug": "keep"}], {}, {}, {}, step_dir, writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == [old]


def test_assemble_html_skipped_document_keeps_errors(tmp_path):
    step_dir = tmp_path / "step"
    old = _err("keep")
    writer = _seeded_writer(step_dir, [{"doc_slug": "keep", "publishable": True}], [old])
    assemble_html_process(
        ["keep"], converts={}, structures={}, extracts={}, detect={}, rasterised={},
        declared_ocr={}, declared_graphic={}, override={}, config={},
        store_root=tmp_path, pages_base_dir=tmp_path, rasterise_root=tmp_path,
        step_dir=step_dir, writer=writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == [old]


def test_assemble_html_drops_errors_for_a_document_no_longer_in_input(tmp_path):
    step_dir = tmp_path / "step"
    old = _err("gone")
    writer = _seeded_writer(
        step_dir,
        [{"doc_slug": "keep", "publishable": True},
         {"doc_slug": "gone", "publishable": True}],
        [old])
    assemble_html_process(
        ["keep"], converts={}, structures={}, extracts={}, detect={}, rasterised={},
        declared_ocr={}, declared_graphic={}, override={}, config={},
        store_root=tmp_path, pages_base_dir=tmp_path, rasterise_root=tmp_path,
        step_dir=step_dir, writer=writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == []


def _companion_doc(slug):
    return {"doc_slug": slug, "companions": [{
        "kind": "annex-of-actions", "title": "Annex", "status": "pending",
        "landing_url": f"https://example.org/{slug}",
    }]}


def test_extract_annex_status_scoped_run_keeps_another_reports_annex_not_fetched(tmp_path):
    step_dir = tmp_path / "step"
    step_dir.mkdir()
    old_b = {**_err("b", "b was not fetched"), "error_type": "AnnexNotFetched"}
    writer = _seeded_writer(step_dir, [], [old_b], step="extract_annex_status")
    meta = {
        "a": {"doc_slug": "a", "published_date": "2024-01-31",
              "status_annex": {"url": "https://example.org/a.xlsx", "format": "xlsx"}},
        "b": {"doc_slug": "b", "published_date": "2024-01-31",
              "status_annex": {"url": "https://example.org/b.xlsx", "format": "xlsx"}},
    }
    records = [{"doc_slug": "a", "annex_path": "missing-a.xlsx"}]
    extract_annex_status_process(records, meta, tmp_path, step_dir, writer,
                                 doc_slug="a")
    writer.finalize()
    errors = read_json(step_dir / "errors.json")
    assert old_b in errors
    assert sum(1 for e in errors
               if e["context"].get("doc_slug") == "b"
               and e["error_type"] == "AnnexNotFetched") == 1


def test_check_companions_drops_error_for_document_with_no_pending_companion(tmp_path):
    docs = [_companion_doc("a"), _companion_doc("b")]

    def unreachable(url):
        raise RuntimeError("HTTP 403")

    check_companions_process(docs, tmp_path, tmp_path / "output.json",
                             fetch_page=unreachable, now="2026-01-01T00:00:00+00:00")
    before = read_json(tmp_path / "errors.json")
    assert [e["context"]["doc_slug"] for e in before] == ["a", "b"]

    b = json.loads(json.dumps(docs[1]))
    b["companions"][0]["status"] = "published"

    def ok(url):
        return '<a href="https://example.org/file.pdf">x</a>'

    check_companions_process([docs[0], b], tmp_path, tmp_path / "output.json",
                             fetch_page=ok, now="2026-01-02T00:00:00+00:00",
                             doc_slug="a")
    assert read_json(tmp_path / "errors.json") == []


def test_check_companions_scoped_run_keeps_skipped_document_errors(tmp_path):
    docs = [_companion_doc("a"), _companion_doc("b")]

    def unreachable(url):
        raise RuntimeError("HTTP 403")

    check_companions_process(docs, tmp_path, tmp_path / "output.json",
                             fetch_page=unreachable, now="2026-01-01T00:00:00+00:00")
    before = read_json(tmp_path / "errors.json")
    assert [e["context"]["doc_slug"] for e in before] == ["a", "b"]

    def ok(url):
        return '<a href="https://example.org/file.pdf">x</a>'

    check_companions_process(docs, tmp_path, tmp_path / "output.json",
                             fetch_page=ok, now="2026-01-02T00:00:00+00:00",
                             doc_slug="a")
    after = read_json(tmp_path / "errors.json")
    assert after == [before[1]]


@pytest.mark.parametrize("force", [False, True])
def test_extract_actions_ineligible_document_loses_old_errors(tmp_path, force):
    step_dir = tmp_path / "step"
    old = _err("keep")
    writer = _seeded_writer(step_dir, [], [old], step="extract_actions", force=force)
    meta = {"keep": {"role": "report"}}
    extract_actions_process([{"doc_slug": "keep"}], meta, step_dir, writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == []


@pytest.mark.parametrize("force", [False, True])
def test_extract_action_status_ineligible_document_loses_old_errors(tmp_path, force):
    step_dir = tmp_path / "step"
    old = _err("keep")
    writer = _seeded_writer(step_dir, [], [old], step="extract_action_status", force=force)
    meta = {"keep": {"role": "plan"}}
    extract_action_status_process([{"doc_slug": "keep"}], meta, step_dir, writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == []


@pytest.mark.parametrize("force", [False, True])
def test_fetch_status_annexes_undeclared_document_loses_old_errors(tmp_path, force):
    step_dir = tmp_path / "step"
    old = _err("keep")
    writer = _seeded_writer(step_dir, [], [old], step="fetch_status_annexes",
                            force=force)
    fetch_status_annexes_process([{"doc_slug": "keep"}], step_dir, writer)
    writer.finalize()
    assert read_json(step_dir / "errors.json") == []


class _Ctx:
    def doc_slugs(self):
        return {"keep"}


@pytest.mark.parametrize("force", [False, True])
def test_build_action_files_ineligible_document_loses_old_errors(tmp_path, force):
    step_dir = tmp_path / "step"
    step_dir.mkdir()
    old = _err("keep")
    write_json(step_dir / "errors.json", [old])
    build_action_files_process([{"doc_slug": "keep"}], {}, set(), None, tmp_path,
                               step_dir, force=force)
    assert read_json(step_dir / "errors.json") == []


def test_build_action_files_scoped_out_of_scope_eligible_keeps_errors(tmp_path):
    step_dir = tmp_path / "step"
    step_dir.mkdir()
    old = _err("keep")
    write_json(step_dir / "errors.json", [old])
    build_action_files_process(
        [{"doc_slug": "keep", "publishable": True}], {}, {"keep"}, _Ctx(),
        tmp_path, step_dir, doc_slug="other")
    assert read_json(step_dir / "errors.json") == [old]


# --- end to end: run, skip-all rerun, one-document reprocess -----------------

def _span(text, y0, line):
    return {"text": text, "font": "Helvetica", "size": 10.0,
            "bbox": [72.0, y0, 72.0 + 6.0 * len(text), y0 + 10.0],
            "block": 0, "line": line, "span": 0}


def _suspect_page(number):
    # Lines out of y-order in one block -> SuspectReadingOrder (recorded and
    # the document still gets a record).
    return {"number": number, "width": 595.0, "height": 842.0, "rotation": 0,
            "spans": [_span("A line further down the page.", 300.0, 0),
                      _span("A line that jumps far back up.", 50.0, 1)],
            "drawings": [], "images": [], "tables": []}


def _write_pages(root, docs):
    upstream = root / "extract_pages"
    records = []
    for slug, pages in docs.items():
        (upstream / "pages" / slug).mkdir(parents=True, exist_ok=True)
        index = []
        for page in pages:
            rel = f"pages/{slug}/{page['number']:03d}.json"
            (upstream / rel).write_text(json.dumps(page))
            index.append({"number": page["number"], "file": rel,
                          "width": page["width"], "height": page["height"],
                          "rotation": page["rotation"],
                          "span_count": len(page["spans"])})
        records.append({"doc_slug": slug, "doc_title": slug, "page_count": len(pages),
                        "outline": [], "pages": index})
    return upstream, records


def test_clean_text_resume_keeps_skipped_errors_and_replaces_only_the_reprocessed_doc(tmp_path):
    upstream, records = _write_pages(tmp_path, {
        "doc-a": [_suspect_page(5)],
        "doc-b": [_suspect_page(7)],
    })
    step_dir = tmp_path / "clean_text"
    step_dir.mkdir()

    writer = IncrementalWriter(step_dir / "output.json", "clean_text",
                               key_field="doc_slug", force=False)
    clean_text_process(records, upstream, step_dir, writer)
    writer.finalize()
    first_results = read_json(step_dir / "output.json")["results"]
    first_errors = read_json(step_dir / "errors.json")
    assert sorted((e["context"]["doc_slug"], e["context"]["page"])
                  for e in first_errors) == [("doc-a", 5), ("doc-b", 7)]

    # Rerun with everything skipped: records and errors are untouched.
    writer2 = IncrementalWriter(step_dir / "output.json", "clean_text",
                                key_field="doc_slug", force=False)
    clean_text_process(records, upstream, step_dir, writer2)
    writer2.finalize()
    assert read_json(step_dir / "output.json")["results"] == first_results
    assert read_json(step_dir / "errors.json") == first_errors

    # Reprocess only doc-b (simulate its page changed): doc-a's error stays
    # byte-for-byte; doc-b's old error is replaced, never duplicated.
    (upstream / "pages" / "doc-b" / "007.json").write_text(
        json.dumps(_suspect_page(9)))
    writer3 = IncrementalWriter(step_dir / "output.json", "clean_text",
                                key_field="doc_slug", force=False, target_key="doc-b")
    clean_text_process(records, upstream, step_dir, writer3)
    writer3.finalize()
    errors = read_json(step_dir / "errors.json")
    assert len(errors) == 2
    a_errors = [e for e in errors if e["context"]["doc_slug"] == "doc-a"]
    b_errors = [e for e in errors if e["context"]["doc_slug"] == "doc-b"]
    assert a_errors == [e for e in first_errors if e["context"]["doc_slug"] == "doc-a"]
    assert [e["context"]["page"] for e in b_errors] == [9]


def test_clean_text_retry_of_failed_document_does_not_duplicate_errors(tmp_path):
    upstream = tmp_path / "extract_pages"
    missing = {"doc_slug": "broken", "doc_title": "Broken", "page_count": 1,
               "outline": [], "pages": [{"number": 1, "file": "pages/broken/001.json",
                                         "width": 595.0, "height": 842.0,
                                         "rotation": 0, "span_count": 1}]}
    step_dir = tmp_path / "clean_text"
    step_dir.mkdir()

    for _ in range(2):
        writer = IncrementalWriter(step_dir / "output.json", "clean_text",
                                   key_field="doc_slug", force=False)
        clean_text_process([missing], upstream, step_dir, writer)
        writer.finalize()

    errors = read_json(step_dir / "errors.json")
    assert len(errors) == 1 and errors[0]["error_type"] == "CleanTextFailed"
    assert read_json(step_dir / "output.json")["results"] == []
