"""End-to-end test: runs all the document_pipeline steps as real
subprocesses against a `tmp_path` copy of the pipeline, using
`--local-pdf` to substitute the committed fixture PDF for a network
fetch, and asserts the published bundle matches
`pipelines/document_pipeline/document-bundle-contract.md`.

Two things this file deliberately does *not* do:

* It does not import step internals to drive the run — every step is
  invoked exactly the way a human or `process.py` would invoke it, as a
  subprocess with `--input`/`--output`. That is the only way to catch a
  wiring bug (a wrong sibling-directory lookup, a CLI flag typo) that an
  in-process call graph would paper over.
* It does not prove "no network access" by inspecting the subprocess run
  itself — a monkeypatch in this process cannot reach into a child
  process's `lib.http_utils`. Instead `test_local_pdf_path_never_touches_the_network`
  proves the same guarantee at the unit level: `--local-pdf` rewrites a
  document's URL to a `file://` URI, and `steps.fetch_pdfs.process.download`
  branches on `file://` *before* it ever calls `lib.http_utils.fetch`. That
  branch is exactly what `fixture_run` below exercises for real, end to end;
  this second test is what lets us claim it never touches the network.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve()
while not (REPO_ROOT / ".git").exists():
    REPO_ROOT = REPO_ROOT.parent

PIPELINE_SRC = REPO_ROOT / "pipelines" / "document_pipeline"
FIXTURE_PDF = PIPELINE_SRC / "tests" / "fixtures" / "fixture.pdf"

STEPS = ("fetch_pdfs", "extract_pages", "ocr_pages", "detect_structure", "extract_figures",
         "clean_text", "extract_actions", "assemble_sections",
         "convert_pdfs", "detect_graphic_pages", "rasterise_graphic_pages", "assemble_html",
         "build_coverage", "publish_bundles")
# convert_pdfs would run a local layout-model converter. This chain never does:
# `_seed_conversion_cache` pre-writes the cache entry convert_pdfs looks up (keyed by
# the fixture PDF's sha256 and the pinned converter version and config hash), so
# convert_pdfs takes its cache-hit path and needs no converter environment.
FIXTURE_BLOCKS = PIPELINE_SRC / "tests" / "fixtures" / "converters" / "marker_fixture_blocks.json"

DOC_SLUG = "fixture-doc"

DOCUMENTS_YML = f"""\
converter_default: marker
documents:
  - doc_slug: {DOC_SLUG}
    title: "Fixture Transport Strategy"
    url: "https://example.org/fixture.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: primary
    doc_type: plan
    publisher: "Test Authority"
    public_body_id: 1570
    published_date: "2023-01-19"
"""

# Anything a prior run (of the real pipeline, against the real documents.yml)
# may have left behind in the copied step directories. Deleted before the
# fixture run so this test never inherits another document's leftovers.
_GENERATED_FILES = ("output.json", "errors.json", "pipeline-status.json", "dirty_ids.json")
_GENERATED_DIRS = ("pdfs", "pages", "sections", "assets", "contact-sheets", "bundles")


def _clean_step_dir(step_dir: Path) -> None:
    for name in _GENERATED_FILES:
        (step_dir / name).unlink(missing_ok=True)
    for name in _GENERATED_DIRS:
        shutil.rmtree(step_dir / name, ignore_errors=True)
    shutil.rmtree(step_dir / "__pycache__", ignore_errors=True)


def _seed_conversion_cache(store: Path) -> None:
    """Write the convert_pdfs cache entry for the fixture PDF, exactly as it would
    write it after a real conversion (same key, same files)."""
    sys.path.insert(0, str(PIPELINE_SRC / "converters"))
    sys.path.insert(0, str(PIPELINE_SRC))
    try:
        import common  # pyright: ignore[reportMissingImports]
        from steps.convert_pdfs import process as cp
    finally:
        del sys.path[:2]
    version = common.pinned_version("marker")
    config_hash = common.config_sha256(cp.converter_config_path("marker"))
    source_sha = cp.file_sha256(FIXTURE_PDF)
    entry = cp.cache_dir_for(store, source_sha, "marker", version, config_hash)
    (entry / "images").mkdir(parents=True)
    doc = json.loads(FIXTURE_BLOCKS.read_text(encoding="utf-8"))
    cp.write_gzip_json(entry / "blocks.json.gz", doc)
    (entry / "meta.json").write_text(json.dumps({
        "converter": "marker", "converter_version": version,
        "converter_config_sha256": config_hash, "source_sha256": source_sha,
        "page_count": doc["page_count"], "seconds": 0.0, "peak_rss_bytes": 0}), encoding="utf-8")


@pytest.fixture(scope="session")
def fixture_run(tmp_path_factory):
    """Copy pipelines/document_pipeline/ into a session-scoped tmp dir, point
    it at a one-document documents.yml keyed to the fixture PDF, and run all
    the steps as subprocesses with --force --local-pdf.

    Returns the *assemble_sections* step directory (a Path), so callers that
    only need the produced Markdown — the golden-file test — can do
    `fixture_run / "sections" / ...` directly. Callers that need the
    published bundle derive `public/documents/` from
    `fixture_run.parents[2] / "public" / "documents"` (see `public_root`
    below); the layout is fixed by how this fixture lays out `tmp_root`.
    """
    tmp_root = tmp_path_factory.mktemp("document_pipeline_e2e")
    pipeline_copy = tmp_root / "document_pipeline"
    # experiments/ is never imported by a step, and the PDF-to-HTML bake-off
    # keeps multi-GB converter venvs under it; copying it made each run ~8 GB.
    shutil.copytree(PIPELINE_SRC, pipeline_copy,
                    ignore=shutil.ignore_patterns("__pycache__", "experiments", "node_modules"))

    (pipeline_copy / "documents.yml").write_text(DOCUMENTS_YML, encoding="utf-8")

    # The fixture PDF carries an image on page 3 that the seeded converter
    # blocks do not reproduce, so the image-coverage guard would (correctly)
    # block publication. Accept it in the copied override only.
    override_path = pipeline_copy / "steps/assemble_html/override.json"
    override = json.loads(override_path.read_text(encoding="utf-8")) if override_path.exists() else {}
    override.setdefault(DOC_SLUG, {}).setdefault("accepted_image_loss", []).append(
        {"page": 3, "reason": "E2E fixture: seeded blocks carry no image for the "
                              "fixture PDF page-3 image (fixture-local acceptance)."})
    override_path.write_text(json.dumps(override, indent=2) + "\n", encoding="utf-8")

    steps_dir = pipeline_copy / "steps"
    for step in STEPS:
        _clean_step_dir(steps_dir / step)

    public_root = tmp_root / "public" / "documents"

    store = tmp_root / "store"
    _seed_conversion_cache(store)

    env = {**os.environ, "DOCUMENT_PIPELINE_STORE": str(store),
           "PYTHONPATH": f"{pipeline_copy}{os.pathsep}{REPO_ROOT / 'src'}"}

    prev_out = None
    input_steps = {"detect_structure": "ocr_pages", "extract_figures": "extract_pages",
                   "clean_text": "ocr_pages",
                   "assemble_sections": "clean_text", "convert_pdfs": "fetch_pdfs",
                   "detect_graphic_pages": "extract_pages",
                   "rasterise_graphic_pages": "detect_graphic_pages",
                   "assemble_html": "convert_pdfs", "build_coverage": "assemble_html",
                   "publish_bundles": "assemble_html"}
    for step in STEPS:
        step_dir = steps_dir / step
        out = step_dir / "output.json"
        input_step = input_steps.get(step)
        input_out = (steps_dir / input_step / "output.json") if input_step else prev_out
        cmd = [sys.executable, str(step_dir / "process.py"),
               "--input", str(input_out) if input_out is not None else str(step_dir),
               "--output", str(out), "--force"]
        if step == "fetch_pdfs":
            cmd += ["--local-pdf", f"{DOC_SLUG}={FIXTURE_PDF}"]
        if step == "publish_bundles":
            cmd += ["--public-root", str(public_root),
                    "--bundle-assets-root",
                    str(tmp_root / "pipelines" / "document_pipeline" / "bundle_assets")]

        result = subprocess.run(cmd, env=env, capture_output=True, text=True)
        assert result.returncode == 0, (
            f"step {step!r} exited {result.returncode}\n"
            f"--- stdout ---\n{result.stdout}\n--- stderr ---\n{result.stderr}")
        prev_out = out

    return steps_dir / "assemble_sections"


def _public_root(fixture_run: Path) -> Path:
    # fixture_run == tmp_root/document_pipeline/steps/assemble_sections
    tmp_root = fixture_run.parents[2]
    return tmp_root / "public" / "documents"


def _read_bundle(public_root: Path, doc_slug: str = DOC_SLUG) -> dict[str, bytes]:
    """Return {arcname: bytes} for every member of doc_slug's bundle.tar.gz."""
    data = (public_root / doc_slug / "bundle.tar.gz").read_bytes()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        members = {}
        for member in tar.getmembers():
            extracted = tar.extractfile(member)
            if extracted is not None:
                members[member.name] = extracted.read()
    return members


# --- the real end-to-end assertions --------------------------------------

def test_all_chain_steps_exit_zero(fixture_run):
    # fixture_run's construction already asserts each step's exit code is 0
    # (see the fixture body); reaching this point is the proof.
    assert fixture_run.exists()


def test_index_json_lists_the_fixture_document_with_its_page_count(fixture_run):
    public_root = _public_root(fixture_run)
    index = json.loads((public_root / "index.json").read_text(encoding="utf-8"))
    assert index["version"] == "3.9.0"
    entry = index["documents"][0]
    assert (entry["policy_area"], entry["doc_type"]) == ("transport-strategy-and-funding", "plan")
    assert [a["notation"] for a in index["policy_areas"]] == ["transport-strategy-and-funding"]
    assert index["failed"] == []
    (entry,) = [d for d in index["documents"] if d["doc_slug"] == DOC_SLUG]
    assert entry["page_count"] == 4
    assert entry["companions"] == []


def test_bundle_unpacks_and_every_meta_json_path_resolves(fixture_run):
    public_root = _public_root(fixture_run)
    members = _read_bundle(public_root)

    assert "meta.json" in members
    assert "coverage.json" in members
    assert "style.css" in members  # contract 3.0.0+ (sections-only since 3.1.0)
    assert members["full.html"].decode().startswith("<!DOCTYPE html>")
    meta = json.loads(members["meta.json"])

    for chapter in meta["chapters"]:
        for section in chapter["sections"]:
            assert section["file"] in members, (
                f"meta.json references {section['file']!r} which is not in the bundle")
            for asset in section["assets"]:
                asset_path = f"assets/{asset}"
                assert asset_path in members, (
                    f"section {section['slug']!r} references asset {asset!r} "
                    f"which is not in the bundle")


def test_coverage_has_no_gaps_or_overlaps(fixture_run):
    public_root = _public_root(fixture_run)
    members = _read_bundle(public_root)
    meta = json.loads(members["meta.json"])

    assert meta["coverage"]["gaps"] == []
    assert meta["coverage"]["overlaps"] == []


def test_local_pdf_path_never_touches_the_network(tmp_path, monkeypatch):
    """Unit-level proof that --local-pdf's file:// substitution never reaches
    lib.http_utils.fetch — see the module docstring for why this is checked
    separately from the subprocess-based fixture_run above."""
    def _boom(*args, **kwargs):
        raise AssertionError("network access attempted via lib.http_utils.fetch")
    monkeypatch.setattr("lib.http_utils.fetch", _boom)

    from steps.fetch_pdfs.process import download

    dest = tmp_path / "fixture.pdf"
    download(FIXTURE_PDF.resolve().as_uri(), dest)
    assert dest.read_bytes() == FIXTURE_PDF.read_bytes()


# --- the golden-file test --------------------------------------------------

# fetch_pdfs's --local-pdf escape hatch rewrites a document's `url` to the
# resolved, absolute file:// URI of the substituted local file (see
# steps/fetch_pdfs/process.py's _parse_local_pdf_args / main()) — that URI
# bakes in this checkout's absolute path, which differs machine to machine
# and run to run, so it cannot appear verbatim in a golden file committed to
# the repo. `_normalize_source_url` collapses it to a fixed placeholder
# before comparison, the same placeholder the golden file stores; every
# other line — the content this test actually exists to pin — is compared
# byte for byte, unmodified.
_SOURCE_URL_RE = re.compile(r'^source_url: "file://.*"$', re.MULTILINE)
_SOURCE_URL_PLACEHOLDER = 'source_url: "file:///FIXTURE_PDF"'


def _normalize_source_url(markdown: str) -> str:
    return _SOURCE_URL_RE.sub(_SOURCE_URL_PLACEHOLDER, markdown)


def test_first_chapter_markdown_matches_the_golden_file(fixture_run):
    produced = (fixture_run / "sections" / DOC_SLUG /
                "1-first-chapter" / "1-1-introduction.md").read_text(encoding="utf-8")
    golden = (Path(__file__).parent / "golden" /
              "1-first-chapter__1-1-introduction.md").read_text(encoding="utf-8")
    assert _normalize_source_url(produced) == golden


def test_same_inputs_give_the_same_bundle_sha256_twice_with_repairs_on(fixture_run):
    """Repairs are deterministic: re-assembling and re-publishing the same cached
    conversion gives the same bundle_sha256 (design D6)."""
    tmp_root = fixture_run.parents[2]
    pipeline_copy = tmp_root / "document_pipeline"
    public_root = tmp_root / "public" / "documents"
    index_path = public_root / "index.json"
    before = {d["doc_slug"]: d["bundle_sha256"]
              for d in json.loads(index_path.read_text(encoding="utf-8"))["documents"]}
    env = {**os.environ, "DOCUMENT_PIPELINE_STORE": str(tmp_root / "store"),
           "PYTHONPATH": f"{pipeline_copy}{os.pathsep}{REPO_ROOT / 'src'}"}
    steps_dir = pipeline_copy / "steps"
    for step, input_step in (("assemble_html", "convert_pdfs"),
                             ("build_coverage", "assemble_html"),
                             ("publish_bundles", "assemble_html")):
        step_dir = steps_dir / step
        cmd = [sys.executable, str(step_dir / "process.py"),
               "--input", str(steps_dir / input_step / "output.json"),
               "--output", str(step_dir / "output.json"), "--force"]
        if step == "publish_bundles":
            cmd += ["--public-root", str(public_root),
                    "--bundle-assets-root",
                    str(tmp_root / "pipelines" / "document_pipeline" / "bundle_assets")]
        result = subprocess.run(cmd, env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
    after = {d["doc_slug"]: d["bundle_sha256"]
             for d in json.loads(index_path.read_text(encoding="utf-8"))["documents"]}
    assert after == before and DOC_SLUG in after
