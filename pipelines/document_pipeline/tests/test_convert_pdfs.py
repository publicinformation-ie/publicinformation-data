"""convert_pdfs step, driven by a stub worker (no marker, docling or models)."""
import gzip
import json
import sys
import textwrap
from pathlib import Path

import pymupdf
import pytest

from lib.file_utils import IncrementalWriter
from steps.convert_pdfs import process as cp

common = cp.common

STUB = textwrap.dedent('''
    import argparse, json, os, signal, sys, time
    from pathlib import Path
    ap = argparse.ArgumentParser()
    for flag in ("--pdf", "--out", "--config", "--store"):
        ap.add_argument(flag)
    a = ap.parse_args()
    with open(os.environ["STUB_LOG"], "a") as log:
        log.write(a.config + "\\n")
    mode = os.environ.get("STUB_MODE", "ok")
    out = Path(a.out)
    trace = os.environ.get("STUB_TRACE")
    if trace:
        import atexit
        pdf_name = Path(a.pdf).name
        def mark(kind):
            with open(trace, "a") as t:
                t.write(f"{pdf_name} {kind} {time.time()}\\n")
        mark("start")
        atexit.register(mark, "end")
    time.sleep(float(os.environ.get("STUB_SLEEP", "0")))
    if os.environ.get("STUB_FAIL_PDF", "<none>") in a.pdf:
        mode = "fail"
    if mode == "fail":
        print("boom: model exploded", file=sys.stderr); sys.exit(1)
    if mode == "mismatch":
        print("version mismatch: installed 2.2.0", file=sys.stderr); sys.exit(3)
    if mode == "unpositioned":
        print("ConversionUnpositioned: block without bbox", file=sys.stderr); sys.exit(4)
    if mode == "hang":
        time.sleep(60)
    if mode == "partial":
        (out / "images").mkdir()
        (out / "images" / "half.png").write_bytes(b"x")
        os.kill(os.getpid(), signal.SIGKILL)
    if mode == "silent":
        sys.exit(0)
    delta = float(os.environ.get("STUB_DELTA", "0"))
    w, h = 595.28 + delta, 841.89 + delta
    if mode == "page-too-big":
        w += 10
    doc = {"converter": "stub", "converter_version": "0", "config_sha256": "x", "page_count": 2,
           "pages": [{"page": 1, "width": w, "height": h, "ocr": False},
                     {"page": 2, "width": w, "height": h, "ocr": False}],
           "blocks": [{"id": "/page/0/Text/0", "page": 1, "bbox": [10, 20, w / 2, h / 2],
                       "type": "Text", "html": "<p>hi</p>", "images": [], "ocr": False,
                       "furniture": False, "level": None}]}
    (out / "images").mkdir()
    (out / "images" / "a.png").write_bytes(b"png")
    (out / "blocks.json").write_text(json.dumps(doc))
''')


@pytest.fixture
def env(tmp_path, monkeypatch):
    stub = tmp_path / "stub_worker.py"
    stub.write_text(STUB)
    log = tmp_path / "stub.log"
    monkeypatch.setenv("STUB_LOG", str(log))
    monkeypatch.delenv("STUB_MODE", raising=False)
    monkeypatch.delenv("STUB_DELTA", raising=False)
    for var in ("STUB_TRACE", "STUB_SLEEP", "STUB_FAIL_PDF"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(common, "venv_python", lambda name: Path(sys.executable))
    monkeypatch.setattr(common, "check", lambda name: ("ready", 0))
    monkeypatch.setattr(cp, "worker_path", lambda name: stub)
    monkeypatch.setattr(cp, "free_bytes", lambda path: 100 * cp.GIB)
    monkeypatch.setattr(cp, "POLL_SECONDS", 0.02)

    def make_pdf(path, text):
        doc = pymupdf.open()
        for _ in range(2):
            page = doc.new_page(width=595.28, height=841.89)
        page.insert_text((72, 72), text)
        doc.save(str(path))
        doc.close()
        return path

    pdf = make_pdf(tmp_path / "a.pdf", "doc a")
    pdfs = {"doc-a": pdf, "a": pdf, "doc-b": make_pdf(tmp_path / "b.pdf", "doc b"),
            "b": make_pdf(tmp_path / "b2.pdf", "doc b2")}

    class Env:
        store = tmp_path / "store"
        step_dir = tmp_path / "step"
        pdf_path = pdf
        config = {"min_free_gib": 20, "timeout_seconds": 30}

        def invocations(self):
            return log.read_text().splitlines() if log.exists() else []

        def errors(self):
            return json.loads((self.step_dir / "errors.json").read_text())

        def run(self, converters=None, config=None, force=False, slugs=("doc-a",), doc_slug=None,
                workers=None, converter_options=None):
            self.step_dir.mkdir(exist_ok=True)
            writer = IncrementalWriter(self.step_dir / "output.json", "convert_pdfs",
                                       key_field="doc_slug", force=force)
            records = [{"doc_slug": s, "pdf_path": "a.pdf"} for s in slugs]
            cp.process(records, {s: pdfs[s] for s in slugs},
                       converters or {s: "marker" for s in slugs}, self.step_dir, writer,
                       self.store, config or self.config, doc_slug=doc_slug,
                       workers=workers, converter_options=converter_options)
            writer.finalize()
            return writer.results

        def entries(self):
            return sorted(p for p in (self.store / "conversions").glob("*/*") if p.is_dir())

    return Env()


def _blocks(entry: Path) -> dict:
    return json.loads(gzip.decompress((entry / "blocks.json.gz").read_bytes()))


def test_converts_and_writes_provenance_record(env):
    (record,) = env.run()
    assert record["converter"] == "marker"
    assert record["converter_version"] == common.pinned_version("marker")
    assert record["converter_config_sha256"] == common.config_sha256(
        cp.converter_config_path("marker"))
    assert record["cached"] is False and record["page_count"] == 2
    assert record["peak_rss_bytes"] > 0
    (entry,) = env.entries()
    assert record["cache_dir"] == entry.relative_to(env.store).as_posix()
    assert entry.name == (f"marker-{record['converter_version']}-"
                          f"{record['converter_config_sha256'][:8]}")
    assert (entry / "images" / "a.png").read_bytes() == b"png"
    assert not (entry / "blocks.json").exists()
    meta = json.loads((entry / "meta.json").read_text())
    assert meta["source_sha256"] == entry.parent.name
    assert env.errors() == []
    assert not (env.store / "conversions" / ".tmp").exists()


def test_gzip_is_deterministic(env):
    env.run()
    raw = (env.entries()[0] / "blocks.json.gz").read_bytes()
    assert raw[4:8] == b"\0\0\0\0"          # mtime 0
    assert raw[3] == 0                      # no filename flag


def test_cache_hit_does_not_start_worker_even_with_force(env):
    env.run()
    assert len(env.invocations()) == 1
    (record,) = env.run(force=True)
    assert len(env.invocations()) == 1
    assert record["cached"] is True
    (record,) = env.run()           # plain resume: nothing to do, record kept
    assert len(env.invocations()) == 1


def test_resume_reconverts_when_cache_entry_is_gone(env):
    import shutil
    env.run()
    shutil.rmtree(env.entries()[0])
    (record,) = env.run()
    assert len(env.invocations()) == 2 and record["cached"] is False


def test_config_change_reconverts(env, monkeypatch):
    env.run()
    monkeypatch.setattr(common, "config_sha256", lambda path: "f" * 64)
    (record,) = env.run(force=True)
    assert len(env.invocations()) == 2 and record["cached"] is False
    assert len(env.entries()) == 2
    assert record["converter_config_sha256"] == "f" * 64


def test_interrupted_write_leaves_no_entry_and_next_run_converts(env, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "partial")
    assert env.run() == []
    assert env.entries() == []
    assert env.errors()[0]["error_type"] == "ConversionFailed"
    # A temp dir left behind by a killed *step* is ignored, then cleaned.
    leftover = env.store / "conversions" / ".tmp" / "doc-a-dead"
    (leftover / "out").mkdir(parents=True)
    monkeypatch.setenv("STUB_MODE", "ok")
    (record,) = env.run()
    assert record["cached"] is False
    assert not leftover.exists()
    assert len(env.entries()) == 1


def test_exit_zero_without_blocks_is_a_failure(env, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "silent")
    assert env.run() == []
    assert env.entries() == []
    assert env.errors()[0]["error_type"] == "ConversionFailed"


def test_timeout(env, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "hang")
    assert env.run(config={**env.config, "timeout_seconds": 1}) == []
    (err,) = env.errors()
    assert err["error_type"] == "ConversionFailed"
    assert err["context"]["exit"] == "timeout" and "timeout" in err["error_message"]
    assert env.entries() == []


def test_low_disk_converts_nothing(env, monkeypatch):
    monkeypatch.setattr(cp, "free_bytes", lambda path: 5 * cp.GIB)
    assert env.run() == []
    (err,) = env.errors()
    assert err["error_type"] == "InsufficientDiskSpace"
    assert env.invocations() == [] and env.entries() == []


def test_low_disk_before_a_later_document_stops_the_run(env, monkeypatch):
    free = iter([100 * cp.GIB, 100 * cp.GIB, 1 * cp.GIB])   # start, doc 1, doc 2
    monkeypatch.setattr(cp, "free_bytes", lambda path: next(free))
    results = env.run(slugs=("doc-a", "doc-b"))
    assert [r["doc_slug"] for r in results] == ["doc-a"]
    assert [e["error_type"] for e in env.errors()] == ["InsufficientDiskSpace"]


def test_failure_does_not_fail_over(env, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "fail")
    assert env.run() == []
    (err,) = env.errors()
    assert err["error_type"] == "ConversionFailed"
    assert err["context"]["converter"] == "marker" and err["context"]["exit"] == 1
    assert err["context"]["converter_version"] == common.pinned_version("marker")
    assert "model exploded" in err["error_message"]
    assert all("/marker/" in line for line in env.invocations())
    assert len(env.invocations()) == 1      # docling never tried
    assert env.entries() == []


def test_version_mismatch_skips_every_document_of_that_converter(env, monkeypatch):
    monkeypatch.setattr(common, "check",
                        lambda name: ("version-mismatch (2.2.0)", 2) if name == "marker"
                        else ("ready", 0))
    results = env.run(slugs=("a", "b"), converters={"a": "marker", "b": "docling"})
    assert [r["doc_slug"] for r in results] == ["b"]
    (err,) = env.errors()
    assert err["error_type"] == "ConverterVersionMismatch"
    assert len(env.invocations()) == 1 and "/docling/" in env.invocations()[0]


def test_worker_exit_3_is_a_version_mismatch_and_skips_the_rest(env, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "mismatch")
    assert env.run(slugs=("a", "b")) == []
    assert [e["error_type"] for e in env.errors()] == ["ConverterVersionMismatch"]
    assert len(env.invocations()) == 1


def test_missing_environment(env, monkeypatch):
    monkeypatch.setattr(common, "check", lambda name: ("missing", 1))
    assert env.run() == []
    (err,) = env.errors()
    assert err["error_type"] == "ConversionFailed" and "setup_env.py" in err["error_message"]
    assert env.invocations() == []


def test_unpositioned_exit_4(env, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "unpositioned")
    assert env.run() == []
    assert [e["error_type"] for e in env.errors()] == ["ConversionUnpositioned"]
    assert env.entries() == []


def test_page_frame_rescaled_within_two_points(env, monkeypatch):
    monkeypatch.setenv("STUB_DELTA", "0.72")    # whole-point ceiling, like Marker
    (record,) = env.run()
    blocks = _blocks(env.entries()[0])
    assert blocks["pages"][0]["width"] == 595.28 and blocks["pages"][0]["height"] == 841.89
    x0, y0, x1, y1 = blocks["blocks"][0]["bbox"]
    w, h = 595.28 + 0.72, 841.89 + 0.72
    assert x1 == pytest.approx(w / 2 * 595.28 / w, abs=0.01)
    assert y1 == pytest.approx(h / 2 * 841.89 / h, abs=0.01)
    assert x0 == pytest.approx(10 * 595.28 / w, abs=0.01)


def test_page_frame_rejected_beyond_two_points(env, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "page-too-big")
    assert env.run() == []
    (err,) = env.errors()
    assert err["error_type"] == "ConversionUnpositioned"
    assert "page 1" in err["error_message"] and "605.28" in err["error_message"]
    assert env.entries() == []


def test_unknown_document_converter_is_an_error(env):
    assert env.run(converters={"doc-a": "mineru"}) == []
    assert env.errors()[0]["error_type"] == "ConversionFailed"
    assert env.invocations() == []


def test_doc_scoped_run_keeps_other_documents_errors(env, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "fail")
    env.run(slugs=("doc-a", "doc-b"))
    assert sorted(e["context"]["doc_slug"] for e in env.errors()) == ["doc-a", "doc-b"]
    # Re-run only doc-b, now succeeding: doc-a's entry stays, doc-b's is replaced.
    monkeypatch.setenv("STUB_MODE", "ok")
    env.run(slugs=("doc-a", "doc-b"), doc_slug="doc-b")
    assert [e["context"]["doc_slug"] for e in env.errors()] == ["doc-a"]
    # A full run starts clean.
    env.run(slugs=("doc-a", "doc-b"))
    assert env.errors() == []


def test_resumed_skipped_document_keeps_its_error_and_force_starts_clean(env):
    env.run()
    old = {"step": "convert_pdfs", "timestamp": "2026-01-01T00:00:00+00:00",
           "error_type": "OldError", "error_message": "old",
           "context": {"doc_slug": "doc-a"}}
    (env.step_dir / "errors.json").write_text(json.dumps([old]))
    env.run()                       # cache hit / prior record: doc-a skipped
    assert env.errors() == [old]
    env.run(force=True)             # --force starts clean; cache hit leaves no error
    assert env.errors() == []


def test_successful_conversion_clears_old_error_before_record_append(env, monkeypatch):
    env.run()
    (env.step_dir / "output.json").write_text(json.dumps({"results": []}))
    old = {"step": "convert_pdfs", "timestamp": "2026-01-01T00:00:00+00:00",
           "error_type": "OldError", "error_message": "old",
           "context": {"doc_slug": "doc-a"}}
    (env.step_dir / "errors.json").write_text(json.dumps([old]))

    def boom(self, items):
        raise RuntimeError("crashed appending the record")

    monkeypatch.setattr(IncrementalWriter, "append", boom)
    with pytest.raises(RuntimeError, match="crashed appending"):
        env.run()
    assert env.errors() == []


# --- --workers: concurrent workers, deterministic output -----------------------------

THREE = ("a", "b", "doc-b")     # three distinct PDFs; sorted order is a, b, doc-b


def _spans(trace: Path) -> dict:
    """pdf name -> (start, end) from the stub's trace file."""
    times: dict = {}
    for line in trace.read_text().splitlines():
        pdf, kind, stamp = line.split()
        times.setdefault(pdf, {})[kind] = float(stamp)
    return {pdf: (t["start"], t["end"]) for pdf, t in times.items()}


def _overlap(spans: dict) -> bool:
    items = sorted(spans.values())
    return any(nxt[0] < prev[1] for prev, nxt in zip(items, items[1:]))


def _snapshot(env) -> dict:
    """Everything the cache and output hold, minus the run's own timing and memory."""
    files = {p.relative_to(env.store).as_posix(): p.read_bytes()
             for p in sorted((env.store / "conversions").rglob("*"))
             if p.is_file() and p.name != "meta.json"}
    metas = {p.parent.relative_to(env.store).as_posix(): {
                 k: v for k, v in json.loads(p.read_text()).items()
                 if k not in ("seconds", "peak_rss_bytes")}
             for p in sorted((env.store / "conversions").rglob("meta.json"))}
    output = [{k: v for k, v in r.items() if k not in ("seconds", "peak_rss_bytes")}
              for r in json.loads((env.step_dir / "output.json").read_text())["results"]]
    return {"files": files, "metas": metas, "output": output}


def test_workers_run_documents_concurrently_and_match_serial_output(env, monkeypatch, tmp_path):
    monkeypatch.setenv("STUB_SLEEP", "0.4")
    spans = {}
    snapshots = {}
    for n in (1, 2):
        trace = tmp_path / f"trace{n}.txt"
        monkeypatch.setenv("STUB_TRACE", str(trace))
        env.store, env.step_dir = tmp_path / f"store{n}", tmp_path / f"step{n}"
        results = env.run(slugs=THREE, workers=n)
        assert [r["doc_slug"] for r in results] == sorted(THREE)
        assert env.errors() == []
        spans[n] = _spans(trace)
        assert len(spans[n]) == 3
        snapshots[n] = _snapshot(env)
    assert not _overlap(spans[1])
    assert _overlap(spans[2])
    # at most two at once: the third starts only after one of the first two has ended
    starts = sorted(s for s, _ in spans[2].values())
    ends = sorted(e for _, e in spans[2].values())
    assert starts[2] >= ends[0]
    assert snapshots[1] == snapshots[2]
    assert len(snapshots[1]["files"]) >= 3 * 2      # blocks.json.gz + image per document


def test_failure_in_one_document_does_not_stop_the_others(env, monkeypatch):
    monkeypatch.setenv("STUB_SLEEP", "0.2")
    monkeypatch.setenv("STUB_FAIL_PDF", "b2.pdf")       # slug "b"
    results = env.run(slugs=THREE, workers=2)
    assert [r["doc_slug"] for r in results] == ["a", "doc-b"]
    (err,) = env.errors()
    assert err["error_type"] == "ConversionFailed" and err["context"]["doc_slug"] == "b"
    assert len(env.invocations()) == 3
    assert len(env.entries()) == 2


def test_errors_are_written_in_slug_order_whatever_the_completion_order(env, monkeypatch):
    # "a" is slow, "b" and "doc-b" fail fast: completion order is the reverse of slug order.
    slow = {"a.pdf": "0.6"}
    monkeypatch.setenv("STUB_MODE", "fail")
    monkeypatch.setattr(cp, "worker_path", lambda name: _slow_stub(env, slow))
    env.run(slugs=THREE, workers=3)
    assert [e["context"]["doc_slug"] for e in env.errors()] == sorted(THREE)


def _slow_stub(env, delays: dict) -> Path:
    path = env.step_dir.parent / "slow_stub.py"
    path.write_text(
        "import sys, time\nfrom pathlib import Path\n"
        f"delays = {delays!r}\n"
        "pdf = Path(sys.argv[sys.argv.index('--pdf') + 1]).name\n"
        "time.sleep(float(delays.get(pdf, 0)))\n"
        "print('boom', file=sys.stderr); sys.exit(1)\n")
    return path


def test_low_disk_stops_new_starts_but_in_flight_documents_finish(env, monkeypatch):
    monkeypatch.setenv("STUB_SLEEP", "0.3")
    calls = []

    def free(path):
        calls.append(path)
        return (100 if len(calls) <= 3 else 1) * cp.GIB     # run start, then two starts

    monkeypatch.setattr(cp, "free_bytes", free)
    results = env.run(slugs=THREE, workers=2)
    assert [r["doc_slug"] for r in results] == ["a", "b"]    # both in-flight ones finished
    (err,) = env.errors()
    assert err["error_type"] == "InsufficientDiskSpace"
    assert len(env.invocations()) == 2
    assert len(env.entries()) == 2


def test_version_mismatch_from_a_worker_stops_further_starts_with_workers(env, monkeypatch):
    monkeypatch.setenv("STUB_MODE", "mismatch")
    assert env.run(slugs=THREE, workers=2) == []
    assert {e["error_type"] for e in env.errors()} == {"ConverterVersionMismatch"}
    assert len(env.invocations()) == 2      # third never started


def test_identical_pdfs_share_one_cache_entry_without_racing(env, monkeypatch):
    monkeypatch.setenv("STUB_SLEEP", "0.2")
    results = env.run(slugs=("a", "doc-a"), workers=2)      # same bytes, hence same entry
    assert [r["cached"] for r in results] == [False, True]
    assert len(env.invocations()) == 1 and len(env.entries()) == 1


def test_workers_must_be_positive(env):
    with pytest.raises(ValueError):
        env.run(workers=0)


def test_workers_default_comes_from_config(env, monkeypatch, tmp_path):
    monkeypatch.setenv("STUB_SLEEP", "0.3")
    trace = tmp_path / "trace.txt"
    monkeypatch.setenv("STUB_TRACE", str(trace))
    env.run(slugs=THREE, config={**env.config, "workers": 3})
    assert _overlap(_spans(trace))
    assert json.loads((cp.STEP_DIR / "config.json").read_text())["workers"] == 1


# --- per-document converter options (force_ocr) ---------------------------

def test_effective_config_without_options_is_the_committed_file(tmp_path):
    path, digest = cp.effective_config("marker", None, tmp_path)
    assert path == cp.converter_config_path("marker")
    assert digest == common.config_sha256(cp.converter_config_path("marker"))


def test_effective_config_merges_options_deterministically(tmp_path):
    first, digest = cp.effective_config("marker", {"force_ocr": True}, tmp_path)
    second, again = cp.effective_config("marker", {"force_ocr": True}, tmp_path)
    assert first == second and digest == again
    merged = json.loads(first.read_text())
    base = json.loads(cp.converter_config_path("marker").read_text())
    assert merged["force_ocr"] is True
    assert merged["output_format"] == base["output_format"]
    assert digest != common.config_sha256(cp.converter_config_path("marker"))


def test_converter_options_change_only_the_declared_documents_cache(env):
    env.run(slugs=("doc-a", "doc-b"))
    plain = {r["doc_slug"]: r for r in json.loads(
        (env.step_dir / "output.json").read_text())["results"]}
    base_path = str(cp.converter_config_path("marker"))

    env.run(slugs=("doc-a", "doc-b"), force=True,
            converter_options={"doc-a": {"force_ocr": True}})
    with_options = {r["doc_slug"]: r for r in json.loads(
        (env.step_dir / "output.json").read_text())["results"]}

    assert with_options["doc-a"]["cache_dir"] != plain["doc-a"]["cache_dir"]
    assert (with_options["doc-a"]["converter_config_sha256"]
            != plain["doc-a"]["converter_config_sha256"])
    assert with_options["doc-b"]["cache_dir"] == plain["doc-b"]["cache_dir"]
    invocations = env.invocations()
    assert invocations[:2] == [base_path, base_path]      # first run: both documents
    assert len(invocations) == 3                          # doc-b was a cache hit
    assert invocations[2] != base_path                    # doc-a reconverted with options
