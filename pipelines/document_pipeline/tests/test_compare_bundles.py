import hashlib
import json
from pathlib import Path

import pytest

import compare_bundles
from documents import load_documents

POLICY = "greater-dublin-area-transport-strategy"


def _w(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj) if not isinstance(obj, str) else obj, encoding="utf-8")


def _meta(slug, sections, assets=(), accepted_image_loss=()):
    return {"doc_slug": slug, "coverage": {"page_count": 4, "gaps": [], "overlaps": [],
            "accepted_image_loss": list(accepted_image_loss)},
            "chapters": [{"slug": "ch", "sections": [
                {"slug": s, "word_count": n, "assets": list(assets) if i == 0 else []}
                for i, (s, n) in enumerate(sections)]}]}


@pytest.fixture
def tree(tmp_path):
    yml = tmp_path / "documents.yml"
    entries = []
    for slug, extra in (("doc-held", '    hold: "waiting on structure"\n'), ("doc-failed", ""), ("doc-ok", "")):
        entries.append(f'  - doc_slug: {slug}\n    title: "{slug}"\n    url: "https://example.org/{slug}.pdf"\n'
                       f'    policy_id: {POLICY}\n    policy_role: primary\n    doc_type: plan\n    publisher: "P"\n{extra}')
    yml.write_text("converter_default: marker\ndocuments:\n" + "".join(entries))
    pub, cand = tmp_path / "pub", tmp_path / "cand"
    _w(pub / "index.json", {"version": "1.2.0", "documents": [{"doc_slug": "doc-failed"}, {"doc_slug": "doc-ok"}],
                            "failed": [{"doc_slug": "doc-held", "reason": "held", "message": "collapsed"}]})
    _w(pub / "doc-failed" / "meta.json", _meta("doc-failed", [("a", 10)]))
    _w(pub / "doc-ok" / "meta.json", _meta("doc-ok", [("a", 10), ("b", 20)], ["p001-f01.webp"]))
    _w(cand / "index.json", {"version": "2.0.0", "documents": [{"doc_slug": "doc-ok"}],
                             "failed": [{"doc_slug": "doc-failed", "reason": "no_text_layer", "message": "scanned"},
                                        {"doc_slug": "doc-held", "reason": "held", "message": "still held"}]})
    _w(cand / "doc-ok" / "meta.json", _meta(
        "doc-ok", [("a", 12), ("c", 30)], ["p001-f01.webp", "p002-g01.webp"],
        accepted_image_loss=[{"page": 2, "reason": "r", "xrefs": [], "vector": False}]))
    asm = tmp_path / "asm"

    def err(t, ctx):
        return {"step": "assemble_html", "timestamp": "t", "error_type": t,
                "error_message": "m", "context": {"doc_slug": "doc-ok", **ctx}}
    _w(asm / "errors.json", [
        err("TextLoss", {"page": 2, "recall": 0.5, "missing_words": ["x"]}),
        err("CoverageGap", {"page": 4}),
        err("ImageLoss", {"page": 3, "xrefs": [{"xref": 5}], "vector": False}),
        err("ImageLoss", {"page": 2, "xrefs": [], "vector": True, "accepted": True, "reason": "r"}),
        err("EmptyArtefactRemoved", {"page": 1, "section": "ch/a", "artefact": "paragraph", "count": 2}),
        err("EmptyArtefactRemoved", {"page": 1, "section": "ch/a", "artefact": "table", "count": 1}),
        err("EscapedMarkupRepaired", {"page": 2, "section": "ch/c", "count": 3}),
        err("CaptionBound", {"page": 2, "section": "ch/c", "count": 1}),
        err("EmptyArtefactRemoved", {"page": 1, "section": "ch/a", "artefact": "table_row",
                                     "count": 4}),
        err("HyphenRestored", {"page": 2, "section": "ch/c", "count": 5}),
        err("ActionIdNormalised", {"page": 2, "section": "ch/c", "count": 2, "where": "prose"}),
        err("RepairLowersRecall", {"page": 3, "recall_before": 0.97, "recall_after": 0.96,
                                   "repairs": ["hyphens"]})])
    _w(asm / "output.json", {"metadata": {"step": "assemble_html"}, "results": [
        {"doc_slug": "doc-ok", "recall": {"1": 1.0, "2": 0.5, "3": 0.96, "4": 0.94},
         "html_cleanup": {"empty_paragraphs": 2, "empty_tables": 1, "empty_list_items": 0,
                          "empty_lists": 0, "empty_figures": 0,
                          "escaped_markup_repairs": 3, "captions_bound": 1,
                          "empty_table_rows": 4, "hyphens_restored": 5, "prose_ids_normalised": 2}}]})
    docs = load_documents(yml, policy_ids={POLICY})
    return tmp_path, yml, pub, cand, asm, docs


EXPECTED_CLEANUP = {k: 0 for k in compare_bundles._CLEANUP_KEYS} | {
    "empty_paragraphs": 2, "empty_tables": 1, "escaped_markup_repairs": 3, "captions_bound": 1,
    "empty_table_rows": 4, "hyphens_restored": 5, "prose_ids_normalised": 2}


def _snap(*roots):
    out = {}
    for r in roots:
        for p in sorted(Path(r).rglob("*")):
            if p.is_file():
                out[str(p)] = (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
    return out


def test_report_lists_everything_and_is_read_only(tree, tmp_path_factory):
    tmp, yml, pub, cand, asm, docs = tree
    outdir = tmp_path_factory.mktemp("out")
    before = _snap(tmp)
    rc = compare_bundles.main(["--candidate", str(cand), "--published", str(pub), "--assemble-html", str(asm),
                               "--documents", str(yml), "--out", str(outdir / "r.md"),
                               "--json", str(outdir / "r.json")], documents=docs)
    assert rc == 0
    assert _snap(tmp) == before
    assert sorted(p.name for p in outdir.iterdir()) == ["r.json", "r.md"]
    md = (outdir / "r.md").read_text()
    for s in ("doc-held", "doc-failed", "doc-ok"):
        assert f"| {s} |" in md
    assert "held" in md and "no_text_layer" in md
    changes = md.split("## Slug-set changes")[1].split("## Per-document detail")[0]
    assert "doc-ok" in changes and "doc-held" not in changes and "doc-failed" not in changes
    assert "ch/c" in changes and "ch/b" in changes
    data = json.loads((outdir / "r.json").read_text())
    ok = next(r for r in data["documents"] if r["doc_slug"] == "doc-ok")
    assert ok["candidate"]["graphic_pages"] == 1 and ok["published"]["figures"] == 1
    # threshold comes from assemble_html/config.json (0.95): pages 2 and 4 are below it
    assert data["recall_threshold"] == 0.95
    assert ok["errors"]["recall_below"] == 2 and ok["errors"]["recall_pages"] == 4
    assert ok["errors"]["recall_min"] == 0.5 and ok["errors"]["gaps"] == [4]
    assert ok["errors"]["by_type"] == {"TextLoss": 1, "CoverageGap": 1, "ImageLoss": 2,
                                       "EmptyArtefactRemoved": 3, "EscapedMarkupRepaired": 1,
                                       "CaptionBound": 1, "HyphenRestored": 1,
                                       "ActionIdNormalised": 1, "RepairLowersRecall": 1}
    assert ok["errors"]["image_loss_pages"] == [3]
    assert ok["errors"]["accepted_image_loss_pages"] == [2]
    assert ok["candidate"]["accepted_image_loss_pages"] == [2]
    assert ok["errors"]["html_cleanup"] == EXPECTED_CLEANUP
    assert "Image coverage: unaccepted ImageLoss pages [3]" in md
    assert "captions bound 1" in md
    for key in compare_bundles._CLEANUP_KEYS[7:]:
        assert key.replace("_", " ") in md
    assert "empty table rows 4" in md and "hyphens restored 5" in md
    assert "p.3 0.97 -> 0.96" in md
    assert ok["errors"]["recall_lowered"] == [
        {"page": 3, "before": 0.97, "after": 0.96, "repairs": ["hyphens"]}]
    assert len(data["documents"]) == 3


@pytest.mark.parametrize("where", ["public", "cand", "pub", "steps"])
def test_refuses_inside_guarded_dirs(tree, where, monkeypatch):
    tmp, yml, pub, cand, asm, docs = tree
    fake_public = tmp / "repo" / "public"
    monkeypatch.setattr(compare_bundles, "REPO_ROOT", tmp / "repo")
    target = {"public": fake_public / "documents", "cand": cand, "pub": pub,
              "steps": tmp / "x" / "steps" / "assemble_html"}[where] / "r.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    before = _snap(tmp)
    rc = compare_bundles.main(["--candidate", str(cand), "--published", str(pub), "--documents", str(yml),
                               "--out", str(target)], documents=docs)
    assert rc == 2
    assert _snap(tmp) == before


def test_recall_from_errors_only_without_output_json(tree):
    tmp, yml, pub, cand, asm, docs = tree
    (asm / "output.json").unlink()
    rep = compare_bundles.build_report(docs, cand, pub, asm)
    ok = next(r for r in rep["documents"] if r["doc_slug"] == "doc-ok")
    assert ok["errors"]["recall_below"] == 1 and ok["errors"]["recall_min"] == 0.5
    # without output.json the cleanup counters fall back to the error entries
    assert ok["errors"]["html_cleanup"] == EXPECTED_CLEANUP
    assert ok["errors"]["image_loss_pages"] == [3]
