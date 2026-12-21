"""Tests for building document archives from committed files."""
import ast
import gzip
import hashlib
import io
import json
import socket
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from src.lib import document_bundles as db
from scripts import build_document_bundles as bdb

ROOT = Path(__file__).resolve().parent.parent
LFS_POINTER = (
    b"version https://git-lfs.github.com/spec/v1\n"
    b"oid sha256:0123456789abcdef\n"
    b"size 12\n"
)


def _meta(slug):
    return {
        "doc_slug": slug,
        "title": "Test document",
        "chapters": [{
            "slug": "ch1",
            "sections": [
                {"slug": "s1", "file": "sections/ch1/s1.html",
                 "assets": ["p001-f01.webp"]},
                {"slug": "s2", "file": "sections/ch1/s2.html", "assets": []},
            ],
        }],
    }


def _make_doc(root, slug="doc-a", optional=None):
    doc_dir = root / "public/documents" / slug
    assets_dir = root / "pipelines/document_pipeline/bundle_assets" / slug
    doc_dir.mkdir(parents=True)
    assets_dir.mkdir(parents=True)
    meta = _meta(slug)
    loose = {
        "meta.json": (json.dumps(meta, indent=2) + "\n").encode(),
        "toc.json": b'{"toc":true}\n',
        "llms.txt": b"# Test document\n",
        "full.html": b"<!DOCTYPE html><html><body>full</body></html>\n",
        "full.md": b"# Test document\n\nFull text.\n",
    }
    for name, data in (optional or {}).items():
        loose[name] = data
    for name, data in loose.items():
        (doc_dir / name).write_bytes(data)
    section_md = doc_dir / "sections/ch1/s1.md"
    section_md.parent.mkdir(parents=True)
    section_md.write_bytes(b"# Section one\n\nLoose only.\n")
    archive = {
        "style.css": b"h1 { color: red; }\n",
        "sections/ch1/s1.html": b"<p>one</p>\n",
        "sections/ch1/s2.html": b"<p>two</p>\n",
        "assets/p001-f01.webp": b"RIFFwebp\n",
    }
    for rel, data in archive.items():
        path = assets_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return {"doc_dir": doc_dir, "assets_dir": assets_dir,
            "loose": loose, "archive": archive, "meta": meta}


def _expected_bytes(doc):
    entries = sorted({**doc["loose"], **doc["archive"]}.items())
    return db.build_bundle_bytes(entries)


def _index_entry(slug, data):
    return {
        "doc_slug": slug,
        "bundle": f"{slug}/bundle.tar.gz",
        "bundle_sha256": hashlib.sha256(data).hexdigest(),
        "bundle_bytes": len(data),
    }


def _make_root(tmp_path, slugs=("doc-a",), failed=None, optional=None):
    root = tmp_path
    public_docs = root / "public/documents"
    public_docs.mkdir(parents=True)
    docs = {}
    entries = []
    for slug in slugs:
        doc = _make_doc(root, slug, optional=optional)
        docs[slug] = doc
        entries.append(_index_entry(slug, _expected_bytes(doc)))
    index = {"documents": entries, "failed": failed or []}
    (public_docs / "index.json").write_text(json.dumps(index), encoding="utf-8")
    return root, docs


def _write_index(root, index):
    (root / "public/documents/index.json").write_text(
        json.dumps(index), encoding="utf-8")


def _read_index(root):
    return json.loads((root / "public/documents/index.json").read_text(encoding="utf-8"))


def _bundle_names(path):
    data = path.read_bytes()
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as gz:
        with tarfile.open(fileobj=io.BytesIO(gz.read())) as tar:
            return tar.getnames()


def test_loose_file_constants():
    assert db.REQUIRED_LOOSE_FILES == (
        "meta.json", "toc.json", "llms.txt", "full.html", "full.md")
    assert db.OPTIONAL_LOOSE_FILES == (
        "actions.json", "coverage.json", "targets.json", "glossary.json",
        "term-aliases.json", "crosswalk.json", "changelog.json",
        "action-register.json")


def test_archive_only_paths_follow_meta():
    assert db.archive_only_paths(_meta("x")) == [
        "assets/p001-f01.webp",
        "sections/ch1/s1.html",
        "sections/ch1/s2.html",
        "style.css",
    ]


def test_build_writes_matching_archive_from_loose_and_archive_only_files(tmp_path):
    optional = {"coverage.json": b'{"coverage":true}\n',
                "actions.json": b'{"actions":[]}\n'}
    root, docs = _make_root(tmp_path, optional=optional)
    assert db.build(root) == 1

    target = root / "public/documents/doc-a/bundle.tar.gz"
    index_entry = _read_index(root)["documents"][0]
    data = target.read_bytes()
    assert len(data) == index_entry["bundle_bytes"]
    assert hashlib.sha256(data).hexdigest() == index_entry["bundle_sha256"]

    expected_names = sorted({
        "assets/p001-f01.webp", "sections/ch1/s1.html", "sections/ch1/s2.html",
        "style.css", "coverage.json", "actions.json", "full.html", "full.md",
        "llms.txt", "meta.json", "toc.json",
    })
    names = _bundle_names(target)
    assert names == expected_names
    assert "sections/ch1/s1.md" not in names
    assert not any(n.endswith(".md") for n in names if n.startswith("sections/"))

    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(data))) as tar:
        members = {m.name: tar.extractfile(m).read() for m in tar.getmembers()}
    for name, content in {**docs["doc-a"]["loose"], **docs["doc-a"]["archive"]}.items():
        assert members[name] == content


def test_hidden_files_are_ignored_in_both_folders(tmp_path):
    root, docs = _make_root(tmp_path)
    (docs["doc-a"]["doc_dir"] / ".DS_Store").write_bytes(b"junk")
    (docs["doc-a"]["assets_dir"] / ".DS_Store").write_bytes(b"junk")
    assert db.build(root) == 1


def test_second_run_does_not_rewrite_archive(tmp_path, monkeypatch):
    root, _ = _make_root(tmp_path)
    assert db.build(root) == 1
    target = root / "public/documents/doc-a/bundle.tar.gz"
    before = target.stat()
    calls = []
    real_replace = db.os.replace

    def record_replace(src, dst):
        calls.append((src, dst))
        return real_replace(src, dst)

    monkeypatch.setattr(db.os, "replace", record_replace)
    assert db.build(root) == 1
    after = target.stat()
    assert calls == []
    assert (after.st_ino, after.st_mtime_ns) == (before.st_ino, before.st_mtime_ns)


def test_failure_in_second_document_keeps_first_archive_and_no_temporaries(tmp_path):
    root, docs = _make_root(tmp_path, slugs=("doc-a", "doc-b"))
    first_target = root / "public/documents/doc-a/bundle.tar.gz"
    first_target.write_bytes(b"old archive bytes")
    index = _read_index(root)
    index["documents"][1]["bundle_sha256"] = "0" * 64
    _write_index(root, index)

    with pytest.raises(db.DocumentBundleError, match="doc-b"):
        db.build(root)

    assert first_target.read_bytes() == b"old archive bytes"
    assert not list((root / "public/documents").rglob("tmp*"))
    assert not list(docs["doc-a"]["doc_dir"].glob("tmp*"))


@pytest.mark.parametrize("name", ["meta.json", "toc.json", "llms.txt", "full.html", "full.md"])
def test_missing_required_loose_file_names_document_and_file(tmp_path, name):
    root, docs = _make_root(tmp_path)
    (docs["doc-a"]["doc_dir"] / name).unlink()
    with pytest.raises(db.DocumentBundleError) as exc:
        db.build(root)
    message = str(exc.value)
    assert "doc-a" in message
    assert name in message


@pytest.mark.parametrize("rel", ["style.css", "sections/ch1/s1.html", "assets/p001-f01.webp"])
def test_missing_archive_only_file_names_document_and_file(tmp_path, rel):
    root, docs = _make_root(tmp_path)
    (docs["doc-a"]["assets_dir"] / rel).unlink()
    with pytest.raises(db.DocumentBundleError) as exc:
        db.build(root)
    message = str(exc.value)
    assert "doc-a" in message
    assert rel in message


def test_unexpected_file_in_bundle_assets_names_document_and_file(tmp_path):
    root, docs = _make_root(tmp_path)
    stray = docs["doc-a"]["assets_dir"] / "assets/extra.webp"
    stray.write_bytes(b"extra")
    with pytest.raises(db.DocumentBundleError) as exc:
        db.build(root)
    message = str(exc.value)
    assert "doc-a" in message
    assert "assets/extra.webp" in message


def test_unexpected_top_level_loose_file_names_document_and_file(tmp_path):
    root, docs = _make_root(tmp_path)
    (docs["doc-a"]["doc_dir"] / "notes.txt").write_text("extra")
    with pytest.raises(db.DocumentBundleError) as exc:
        db.build(root)
    message = str(exc.value)
    assert "doc-a" in message
    assert "notes.txt" in message


def test_bundle_assets_folder_not_in_index_fails(tmp_path):
    root, _ = _make_root(tmp_path)
    ghost = root / "pipelines/document_pipeline/bundle_assets/ghost-doc"
    ghost.mkdir(parents=True)
    with pytest.raises(db.DocumentBundleError) as exc:
        db.build(root)
    message = str(exc.value)
    assert "ghost-doc" in message
    assert "bundle_assets" in message


def test_bundle_assets_folder_for_failed_slug_is_allowed(tmp_path):
    failed = [{"doc_slug": "held-doc", "reason": "held", "message": "held"}]
    root, _ = _make_root(tmp_path, failed=failed)
    held = root / "pipelines/document_pipeline/bundle_assets/held-doc"
    held.mkdir(parents=True)
    assert db.build(root) == 1
    assert not (root / "public/documents/held-doc/bundle.tar.gz").exists()


@pytest.mark.parametrize("where, rel", [
    ("loose", "full.md"),
    ("archive", "sections/ch1/s1.html"),
])
def test_lfs_pointer_input_fails_with_pull_hint(tmp_path, where, rel):
    root, docs = _make_root(tmp_path)
    if where == "loose":
        path = docs["doc-a"]["doc_dir"] / rel
    else:
        path = docs["doc-a"]["assets_dir"] / rel
    path.write_bytes(LFS_POINTER)
    with pytest.raises(db.DocumentBundleError) as exc:
        db.build(root)
    message = str(exc.value)
    assert "doc-a" in message
    assert rel in message
    assert "git lfs pull" in message


def test_lfs_pointer_index_fails_with_pull_hint(tmp_path):
    root, _ = _make_root(tmp_path)
    (root / "public/documents/index.json").write_bytes(LFS_POINTER)
    with pytest.raises(db.DocumentBundleError) as exc:
        db.build(root)
    message = str(exc.value)
    assert "index.json" in message
    assert "git lfs pull" in message


@pytest.mark.parametrize("field, value", [
    ("bundle_sha256", "0" * 64),
    ("bundle_bytes", 1),
])
def test_built_archive_mismatch_names_document_and_archive(tmp_path, field, value):
    root, _ = _make_root(tmp_path)
    index = _read_index(root)
    index["documents"][0][field] = value
    _write_index(root, index)
    with pytest.raises(db.DocumentBundleError) as exc:
        db.build(root)
    message = str(exc.value)
    assert "doc-a" in message
    assert "bundle.tar.gz" in message
    assert not (root / "public/documents/doc-a/bundle.tar.gz").exists()


@pytest.mark.parametrize("slug", ["../evil", "a/b", "a\\b", ".", "..", ""])
def test_unsafe_slug_fails(tmp_path, slug):
    root, _ = _make_root(tmp_path)
    index = _read_index(root)
    index["documents"][0]["doc_slug"] = slug
    index["documents"][0]["bundle"] = f"{slug}/bundle.tar.gz"
    _write_index(root, index)
    with pytest.raises(db.DocumentBundleError) as exc:
        db.build(root)
    message = str(exc.value)
    assert slug in message or repr(slug) in message
    assert "index.json" in message


@pytest.mark.parametrize("bundle", [
    "doc-a/other.tar.gz",
    "doc-a/bundle.tar.gz.extra",
    "../doc-a/bundle.tar.gz",
    None,
])
def test_index_bundle_must_be_doc_slug_bundle_tar_gz(tmp_path, bundle):
    root, _ = _make_root(tmp_path)
    index = _read_index(root)
    index["documents"][0]["bundle"] = bundle
    _write_index(root, index)
    with pytest.raises(db.DocumentBundleError) as exc:
        db.build(root)
    message = str(exc.value)
    assert "doc-a" in message
    assert "bundle" in message


@pytest.mark.parametrize("change", [
    lambda meta: meta["chapters"][0]["sections"][0].update({"file": "../escape.html"}),
    lambda meta: meta["chapters"][0]["sections"][0].update({"assets": ["../escape.webp"]}),
])
def test_unsafe_path_in_meta_fails(tmp_path, change):
    root, docs = _make_root(tmp_path)
    meta_path = docs["doc-a"]["doc_dir"] / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    change(meta)
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(db.DocumentBundleError) as exc:
        db.build(root)
    message = str(exc.value)
    assert "doc-a" in message
    assert "meta.json" in message


@pytest.mark.parametrize("index", [
    {"failed": []},
    {"documents": [], "failed": []},
])
def test_missing_or_empty_documents_fails(tmp_path, index):
    root = tmp_path
    (root / "public/documents").mkdir(parents=True)
    _write_index(root, index)
    with pytest.raises(db.DocumentBundleError) as exc:
        db.build(root)
    message = str(exc.value)
    assert "index.json" in message
    assert "documents" in message


def test_no_network(tmp_path, monkeypatch):
    root, _ = _make_root(tmp_path)

    def refuse(*args, **kwargs):
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "socket", refuse)
    assert db.build(root) == 1


def test_modules_import_only_stdlib_and_repo_lib():
    stdlib = set(sys.stdlib_module_names)
    for path in (ROOT / "src/lib/document_bundles.py",
                 ROOT / "scripts/build_document_bundles.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert (alias.name.split(".")[0] in stdlib
                            or alias.name.startswith("src.lib")), (path, alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    assert node.module == "site_files", (path, node.module)
                else:
                    module = node.module or ""
                    assert (module.split(".")[0] in stdlib
                            or module.startswith("src.lib")), (path, module)

    code = (
        f"import sys; sys.path.insert(0, {str(ROOT)!r}); "
        "import src.lib.document_bundles, scripts.build_document_bundles"
    )
    proc = subprocess.run([sys.executable, "-S", "-c", code],
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr


def test_main_reports_error_and_returns_1(tmp_path, capsys):
    (tmp_path / "public/documents").mkdir(parents=True)
    assert bdb.main(["--root", str(tmp_path)]) == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("error: ")
    assert "index.json" in captured.err


def test_main_builds_and_returns_0(tmp_path, capsys):
    root, _ = _make_root(tmp_path)
    assert bdb.main(["--root", str(root)]) == 0
    captured = capsys.readouterr()
    assert "1" in captured.out
    assert (root / "public/documents/doc-a/bundle.tar.gz").is_file()
