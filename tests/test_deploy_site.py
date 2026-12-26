import hashlib
import io
import json
import os
import subprocess
import threading
import urllib.error
from datetime import datetime, timezone
from email.message import Message
from pathlib import Path

import pytest

from scripts import deploy_site
from src.lib import bunny_storage, site_files, site_publish

LFS_POINTER = b"version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 3\n"
BUILT_IGNORE = "\n".join(site_files.BUILT_FILES) + "\n"
DOCUMENTS_INDEX = json.dumps({
    "documents": [{"doc_slug": "doc-a", "bundle": "doc-a/bundle.tar.gz"}],
}) + "\n"


def git(root, *args):
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=True)


def write(root, rel, content):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        p.write_bytes(content)
    else:
        p.write_text(content, encoding="utf-8")
    return p


def make_repo(tmp_path, files=None, ignore=""):
    root = tmp_path / "repo"
    root.mkdir(parents=True)
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    git(root, "config", "commit.gpgsign", "false")
    git(root, "config", "tag.gpgsign", "false")
    write(root, ".gitignore", ".DS_Store\nThumbs.db\n" + ignore)
    for rel, content in (files or {}).items():
        write(root, rel, content)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    return root


def commit_all(root, message="change"):
    git(root, "add", "-A")
    git(root, "commit", "-qm", message)
    return git(root, "rev-parse", "HEAD").stdout.strip()


def head(root):
    return git(root, "rev-parse", "HEAD").stdout.strip()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def entries_for(root, paths):
    out = {}
    for site in paths:
        data = (root / "public" / site).read_bytes()
        out[site] = {"sha256": sha(data), "type": site_files.content_type(site)}
    return out


def manifest_for(part, commit, files=None, pending=None, **overrides):
    obj = {
        "version": 1,
        "part": part,
        "commit": commit,
        "uncommitted": False,
        "published_at": "2026-12-20T00:00:00Z",
        "files": {} if files is None else files,
    }
    obj.update(overrides)
    if pending is not None:
        obj["pending"] = pending
    return json.dumps(obj).encode()


def write_built(root, *, motions=True):
    for rel in site_files.BUILT_FILES:
        if "/motions/" in rel and not motions:
            continue
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{}\n" if rel.endswith(".json") else "x\n", encoding="utf-8")


def documents_fixture(slugs=("doc-a",), *, archive=True):
    entries = []
    files = {}
    for slug in slugs:
        entries.append({"doc_slug": slug, "bundle": f"{slug}/bundle.tar.gz"})
        if archive:
            files[f"public/documents/{slug}/bundle.tar.gz"] = b"archive"
    files["public/documents/index.json"] = json.dumps({"documents": entries}) + "\n"
    return files


class FakeZone:
    def __init__(self, manifest=None, files=None, fail_on_write=False):
        self.manifest = manifest
        self.files = dict(files or {})
        self.fail_on_write = fail_on_write
        self.puts = []
        self.deletes = []
        self.list_calls = 0

    def get(self, path):
        if path == deploy_site.MANIFEST_PATH:
            return self.manifest
        return self.files.get(path)

    def put(self, path, data, content_type="application/octet-stream"):
        if self.fail_on_write:
            raise AssertionError(f"put during refused plan: {path}")
        self.puts.append((path, data, content_type))

    def delete(self, path):
        if self.fail_on_write:
            raise AssertionError(f"delete during refused plan: {path}")
        self.deletes.append(path)

    def list_files(self):
        self.list_calls += 1
        return {p: sha(data) for p, data in self.files.items()}


class Resp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def plan_for(root, part, zone, **kw):
    kw.setdefault("built_files", ())
    kw.setdefault("builders", {})
    return deploy_site.plan_deployment(root, [part], {part: zone}, **kw)


def test_plan_detects_hash_change_type_change_and_missing_file(tmp_path):
    root = make_repo(tmp_path, {
        "public/documents/a.json": "same",
        "public/documents/b.json": "new b",
        "public/documents/c.md": "same c",
        "public/documents/d.json": "new d",
    })
    files = entries_for(root, ["documents/a.json"])
    files["documents/b.json"] = {"sha256": sha(b"old b"), "type": "application/json; charset=utf-8"}
    files["documents/c.md"] = {
        "sha256": sha(b"same c"), "type": "text/plain; charset=utf-8"}
    zone = FakeZone(manifest_for("documents", head(root), files))
    plan = plan_for(root, "documents", zone)

    assert plan.refusals == []
    part = plan.parts[0]
    assert part.part == "documents"
    assert [f.path for f in part.uploads] == [
        "documents/b.json", "documents/c.md", "documents/d.json"]
    assert part.deletes == []
    assert part.upload_bytes == sum(
        len((root / "public" / f.path).read_bytes()) for f in part.uploads)
    assert part.remote_count == 3


def test_manifest_absent_uses_listing_with_unknown_types(tmp_path):
    local = {f"public/documents/f{i}.json": f"v{i}" for i in range(10)}
    root = make_repo(tmp_path, local)
    zone_content = {f"documents/f{i}.json": f"v{i}".encode() for i in range(10)}
    zone_content["documents/old.json"] = b"old"
    zone = FakeZone(manifest=None, files=zone_content)
    plan = plan_for(root, "documents", zone)

    assert plan.refusals == []
    part = plan.parts[0]
    assert zone.list_calls == 1
    assert len(part.uploads) == 10
    assert part.deletes == ["documents/old.json"]
    assert part.remote_count == 11


def test_pending_paths_have_unknown_content_and_notice(tmp_path):
    root = make_repo(tmp_path, {
        "public/documents/a.json": "a",
        "public/documents/b.json": "b",
    })
    files = entries_for(root, ["documents/a.json", "documents/b.json"])
    manifest = manifest_for(
        "documents", head(root), files,
        pending={"commit": head(root), "paths": ["documents/a.json"]})
    zone = FakeZone(manifest=manifest)
    plan = plan_for(root, "documents", zone)

    assert plan.refusals == []
    part = plan.parts[0]
    assert [f.path for f in part.uploads] == ["documents/a.json"]
    notice = "\n".join(part.notices)
    assert head(root) in notice
    assert "1 path" in notice


def test_batch_order_is_files_then_index_deepest_first_root_last(tmp_path):
    root = make_repo(tmp_path, {
        "public/a.ndjson": "a",
        "public/catalog/terms.ttl": "@prefix x: <x:> .",
        "public/latest/foo/index.json": "{}",
        "public/status.json": "{}",
        "public/llms.txt": "llms",
    }, ignore=BUILT_IGNORE)
    zone = FakeZone()
    plan = deploy_site.plan_deployment(
        root, ["data"], {"data": zone}, builders={"data": (write_built,)}, built_files=())

    assert plan.refusals == []
    part = plan.parts[0]
    assert [f.path for f in part.uploads] == [
        "a.ndjson", "latest/foo/index.json", "catalog/terms.ttl",
        "status.json", "llms.txt"]
    assert [b.depth for b in part.batches] == [None, 2, 1, 0]
    assert [b.index for b in part.batches] == [False, True, True, True]
    assert [[f.path for f in b.files] for b in part.batches] == [
        ["a.ndjson"],
        ["latest/foo/index.json"],
        ["catalog/terms.ttl"],
        ["status.json", "llms.txt"],
    ]


@pytest.mark.parametrize("path, expected", [
    ("documents/index.json", True),
    ("documents/slug/manifest.json", True),
    ("llms.txt", True),
    ("README.md", True),
    ("documents/x/meta.json", True),
    ("documents/x/toc.json", True),
    ("catalog/terms.ttl", True),
    ("status.json", True),
    ("get-the-data.html", True),
    ("quickstart.html", True),
    ("guide.md", True),
    ("documents/a.pdf", False),
    ("documents/status.json", False),
    ("documents/get-the-data.html", False),
    ("documents/quickstart.html", False),
    ("documents/guide.md", False),
    ("documents/data.ndjson", False),
])
def test_index_file_classification(path, expected):
    assert deploy_site.is_index_file(path) is expected


def test_uncommitted_changes_refused_and_flag_allows(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    write(root, "public/documents/a.json", "changed")
    write(root, "public/documents/new.json", "new")
    zone = FakeZone(manifest=manifest_for("documents", head(root)),
                    fail_on_write=True)
    plan = plan_for(root, "documents", zone)
    message = "\n".join(plan.refusals)
    assert "public/documents/a.json" in message
    assert "public/documents/new.json" in message
    assert "uncommitted" in message.lower()

    allowed = plan_for(root, "documents", zone, allow_uncommitted=True)
    assert allowed.refusals == []


def test_not_descendant_commit_refused_names_both_and_flag_allows(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    branch = git(root, "branch", "--show-current").stdout.strip()
    base = head(root)
    git(root, "checkout", "-q", "-b", "side")
    write(root, "public/documents/a.json", "side")
    recorded = commit_all(root, "side")
    git(root, "checkout", "-q", branch)
    write(root, "public/documents/b.json", "b")
    now = commit_all(root, "main")
    assert recorded != now and recorded != base

    zone = FakeZone(manifest=manifest_for("documents", recorded),
                    fail_on_write=True)
    plan = plan_for(root, "documents", zone)
    message = "\n".join(plan.refusals)
    assert now in message and recorded in message
    assert "descend" in message

    allowed = plan_for(root, "documents", zone, allow_older_commit=True)
    assert allowed.refusals == []


def test_pending_commit_not_descendant_refused(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    branch = git(root, "branch", "--show-current").stdout.strip()
    git(root, "checkout", "-q", "-b", "side")
    write(root, "public/documents/a.json", "side")
    side = commit_all(root, "side")
    git(root, "checkout", "-q", branch)
    write(root, "public/documents/b.json", "b")
    now = commit_all(root, "main")
    manifest = manifest_for(
        "documents", now, pending={"commit": side, "paths": []})
    zone = FakeZone(manifest=manifest, fail_on_write=True)
    plan = plan_for(root, "documents", zone)
    message = "\n".join(plan.refusals)
    assert side in message and now in message


def test_commit_missing_from_clone_refused_with_fetch_hint(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    missing = "a" * 40
    zone = FakeZone(manifest=manifest_for("documents", missing),
                    fail_on_write=True)
    plan = plan_for(root, "documents", zone)
    message = "\n".join(plan.refusals)
    assert missing in message
    assert "fetch full history" in message

    allowed = plan_for(root, "documents", zone, allow_older_commit=True)
    assert allowed.refusals == []


def test_mass_delete_threshold_counts_and_flag(tmp_path):
    root = make_repo(tmp_path, {"public/documents/keep.json": "keep"})
    files = entries_for(root, ["documents/keep.json"])
    for i in range(9):
        files[f"documents/old{i}.json"] = {
            "sha256": sha(b"old"), "type": "application/json; charset=utf-8"}
    zone = FakeZone(manifest=manifest_for("documents", head(root), files),
                    fail_on_write=True)
    plan = plan_for(root, "documents", zone)
    message = "\n".join(plan.refusals)
    assert "9" in message and "10" in message and "mass delete" in message.lower()
    assert len(plan.parts[0].deletes) == 9

    allowed = plan_for(root, "documents", zone, allow_mass_delete=True)
    assert allowed.refusals == []


def test_exactly_ten_percent_deletions_allowed(tmp_path):
    local = {f"public/documents/keep{i}.json": "k" for i in range(9)}
    root = make_repo(tmp_path, local)
    files = entries_for(root, [f"documents/keep{i}.json" for i in range(9)])
    files["documents/old.json"] = {
        "sha256": sha(b"old"), "type": "application/json; charset=utf-8"}
    zone = FakeZone(manifest=manifest_for("documents", head(root), files),
                    fail_on_write=True)
    plan = plan_for(root, "documents", zone)
    assert plan.refusals == []
    assert plan.parts[0].deletes == ["documents/old.json"]


def test_lfs_pointer_and_unknown_type_refused_unconditionally(tmp_path):
    root = make_repo(tmp_path, {
        "public/documents/data.csv": LFS_POINTER,
        "public/documents/weird.bin": b"\x00\x01",
    })
    zone = FakeZone(manifest=manifest_for("documents", head(root)),
                    fail_on_write=True)
    flags = dict(allow_uncommitted=True, allow_older_commit=True,
                 allow_mass_delete=True)
    plan = plan_for(root, "documents", zone, **flags)
    message = "\n".join(plan.refusals)
    assert "documents/weird.bin" in message and "content type" in message
    assert "documents/data.csv" in message and "LFS pointer" in message
    assert zone.puts == [] and zone.deletes == []


@pytest.mark.parametrize("with_manifest", [True, False])
def test_remote_path_from_other_part_refused(tmp_path, with_manifest):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    wrong = {"data/other.json": {"sha256": sha(b"x"),
             "type": "application/json; charset=utf-8"}}
    if with_manifest:
        zone = FakeZone(manifest=manifest_for("documents", head(root), wrong),
                        fail_on_write=True)
    else:
        zone = FakeZone(files={"data/other.json": b"x"}, fail_on_write=True)
    plan = plan_for(root, "documents", zone, allow_mass_delete=True)
    message = "\n".join(plan.refusals)
    assert "data/other.json" in message
    assert "wrong zone" in message.lower() or "does not belong" in message
    assert zone.puts == [] and zone.deletes == []


def malformed_manifests(commit):
    good_sha = sha(b"x")
    good_type = "application/json; charset=utf-8"
    return [
        b"not json",
        manifest_for("documents", commit, version=2),
        manifest_for("documents", commit, version=1.0),
        manifest_for("data", commit),
        manifest_for("documents", commit, files=[]),
        manifest_for("documents", commit, files={"documents/a.json": {"sha256": good_sha}}),
        manifest_for("documents", commit, files={"documents/a.json": {"type": good_type}}),
        manifest_for("documents", commit, files={
            "documents/a.json": {"sha256": "x", "type": good_type}}),
        manifest_for("documents", commit, files={
            "documents/a.json": {"sha256": "A" * 64, "type": good_type}}),
        manifest_for("documents", commit, files={
            "documents/a.json": {"sha256": "a" * 63, "type": good_type}}),
        manifest_for("documents", commit, files={
            "documents/a.json": {"sha256": good_sha, "type": 3}}),
        manifest_for("documents", commit, files={
            "documents/a.json": {"sha256": good_sha, "type": ""}}),
        manifest_for("documents", commit, pending={"commit": commit}),
        manifest_for("documents", commit, pending={"commit": commit, "paths": [1]}),
        manifest_for("documents", commit, uncommitted="no"),
        manifest_for("documents", commit, published_at="not-a-date"),
        manifest_for("documents", commit, published_at="2026-12-20T00:00:00"),
        manifest_for("documents", commit, published_at=None),
        manifest_for("documents", None),
        json.dumps({"version": 1}).encode(),
    ]


def test_malformed_manifest_refused_never_treated_as_empty(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    flags = dict(allow_uncommitted=True, allow_older_commit=True,
                 allow_mass_delete=True)
    for bad in malformed_manifests(head(root)):
        zone = FakeZone(manifest=bad, files={"documents/a.json": b"a"},
                        fail_on_write=True)
        plan = plan_for(root, "documents", zone, **flags)
        message = "\n".join(plan.refusals)
        assert ".deploy-manifest.json" in message, bad
        assert zone.list_calls == 0
        assert zone.puts == [] and zone.deletes == []


@pytest.mark.parametrize("bad", [
    "HEAD", "@", "main", "HEAD~0", "abc1234", "a" * 39, "a" * 41,
    "A" * 40, "a" * 63, "a" * 64 + "0",
])
def test_manifest_commit_and_pending_commit_must_be_full_lowercase_hex(tmp_path, bad):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    manifests = [
        manifest_for("documents", bad),
        manifest_for("documents", head(root), pending={"commit": bad, "paths": []}),
    ]
    for manifest in manifests:
        zone = FakeZone(manifest=manifest, fail_on_write=True)
        plan = plan_for(root, "documents", zone, allow_older_commit=True)
        message = "\n".join(plan.refusals)
        assert ".deploy-manifest.json" in message
        assert "commit" in message
        assert zone.list_calls == 0
        assert zone.puts == [] and zone.deletes == []


def test_accepts_64_char_lowercase_hex_commit_when_ancestry_not_checked(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    manifest = manifest_for("documents", "a" * 64)
    plan = plan_for(root, "documents", FakeZone(manifest=manifest),
                    allow_older_commit=True)
    assert plan.refusals == []


BAD_SITE_PATHS = [
    "",
    ".",
    "../evil.json",
    "documents/../evil.json",
    "/abs.json",
    "documents/./x.json",
    "documents//x.json",
    "documents/",
    "documents\\evil.json",
    ".deploy-manifest.json",
    "documents/.deploy-manifest.json",
    "documents/a/.deploy-manifest.json",
]


def test_manifest_file_and_pending_paths_must_be_canonical_site_paths(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    entry = {"sha256": sha(b"x"), "type": "application/json; charset=utf-8"}
    flags = dict(allow_uncommitted=True, allow_older_commit=True,
                 allow_mass_delete=True)
    for bad in BAD_SITE_PATHS:
        manifests = [
            manifest_for("documents", head(root), files={bad: entry}),
            manifest_for("documents", head(root),
                         pending={"commit": head(root), "paths": [bad]}),
        ]
        for manifest in manifests:
            zone = FakeZone(manifest=manifest, fail_on_write=True)
            plan = plan_for(root, "documents", zone, **flags)
            message = "\n".join(plan.refusals)
            assert ".deploy-manifest.json" in message, bad
            assert repr(bad) in message, bad
            assert plan.parts[0].deletes == []
            assert zone.puts == [] and zone.deletes == []


def test_zone_listing_bad_path_refused_as_malformed(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    flags = dict(allow_uncommitted=True, allow_older_commit=True,
                 allow_mass_delete=True)
    for bad in BAD_SITE_PATHS:
        zone = FakeZone(manifest=None, files={bad: b"x"}, fail_on_write=True)
        plan = plan_for(root, "documents", zone, **flags)
        message = "\n".join(plan.refusals)
        assert "malformed" in message, bad
        assert repr(bad) in message, bad
        assert plan.parts[0].deletes == []
        assert zone.puts == [] and zone.deletes == []


def test_empty_local_part_refused_without_flag(tmp_path):
    repo = make_repo(tmp_path, {})
    manifest = manifest_for("documents", head(repo))
    flags = dict(allow_uncommitted=True, allow_older_commit=True,
                 allow_mass_delete=True)
    plan = plan_for(repo, "documents", FakeZone(manifest=manifest), **flags)
    message = "\n".join(plan.refusals)
    assert "no local files for part documents" in message
    assert "does not exist" in message
    assert str(repo / "public") in message

    root = make_repo(tmp_path / "empty-part", {"public/index.html": "home"})
    plan = plan_for(root, "documents", FakeZone(
        manifest=manifest_for("documents", head(root))), **flags)
    message = "\n".join(plan.refusals)
    assert "no local files for part documents" in message
    assert "no files found" in message
    assert str(root / "public") in message


def test_missing_documents_index_cli_exits_one(tmp_path, capsys):
    root = make_repo(tmp_path, {"public/index.html": "home"})
    target = tmp_path / "target"
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--dry-run",
                 "--allow-uncommitted", "--allow-older-commit",
                 "--allow-mass-delete", "--root", str(root)])
    assert code == 1
    assert "public/documents/index.json" in err
    assert not target.exists()


def test_missing_tracked_file_refused_unless_allow_uncommitted(tmp_path):
    root = make_repo(tmp_path, {
        "public/documents/a.json": "a",
        "public/documents/b.json": "b",
    })
    git(root, "update-index", "--skip-worktree", "public/documents/b.json")
    (root / "public/documents/b.json").unlink()
    assert git(root, "status", "--porcelain", "--", "public").stdout == ""
    files = entries_for(root, ["documents/a.json"])
    files["documents/b.json"] = {
        "sha256": sha(b"b"), "type": "application/json; charset=utf-8"}
    zone = FakeZone(manifest=manifest_for("documents", head(root), files),
                    fail_on_write=True)
    plan = plan_for(root, "documents", zone, allow_mass_delete=True)
    message = "\n".join(plan.refusals)
    assert "missing" in message.lower()
    assert "public/documents/b.json" in message
    assert plan.parts[0].deletes == ["documents/b.json"]

    allowed = plan_for(root, "documents", zone, allow_mass_delete=True,
                       allow_uncommitted=True)
    assert allowed.refusals == []


def test_manifest_null_sha_and_type_mean_unknown_and_rereupload(tmp_path):
    root = make_repo(tmp_path, {
        "public/documents/a.json": "a",
        "public/documents/b.json": "b",
        "public/documents/c.md": "c",
        "public/documents/d.json": "d",
    })
    files = entries_for(root, [
        "documents/a.json", "documents/b.json", "documents/c.md", "documents/d.json"])
    files["documents/a.json"]["sha256"] = None
    files["documents/b.json"]["type"] = None
    files["documents/c.md"] = {"sha256": None, "type": None}
    plan = plan_for(root, "documents", FakeZone(
        manifest=manifest_for("documents", head(root), files)))
    assert plan.refusals == []
    assert [f.path for f in plan.parts[0].uploads] == [
        "documents/a.json", "documents/b.json", "documents/c.md"]


def test_manifest_null_commit_and_published_at_allowed_only_with_pending(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    files = entries_for(root, ["documents/a.json"])
    good = manifest_for("documents", None, files, published_at=None,
                        pending={"commit": head(root), "paths": []})
    plan = plan_for(root, "documents", FakeZone(manifest=good))
    assert plan.refusals == []
    assert plan.parts[0].uploads == []
    assert plan.parts[0].remote.commit is None

    for bad in [
        manifest_for("documents", None, files),
        manifest_for("documents", head(root), files, published_at=None),
        manifest_for("documents", head(root), files,
                     pending={"commit": None, "paths": []}),
    ]:
        plan = plan_for(root, "documents", FakeZone(manifest=bad, fail_on_write=True))
        assert any(".deploy-manifest.json" in r for r in plan.refusals), bad


def test_duplicate_pending_paths_counted_once_in_notice(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    files = entries_for(root, ["documents/a.json"])
    manifest = manifest_for(
        "documents", head(root), files,
        pending={"commit": head(root),
                 "paths": ["documents/a.json", "documents/a.json"]})
    plan = plan_for(root, "documents", FakeZone(manifest=manifest))
    notice = "\n".join(plan.parts[0].notices)
    assert "1 path" in notice
    assert "2 paths" not in notice


def test_shallow_clone_missing_parent_commit_refused_with_fetch_hint(tmp_path):
    origin = make_repo(tmp_path / "origin", {"public/documents/a.json": "a"})
    older = head(origin)
    write(origin, "public/documents/a.json", "b")
    newest = commit_all(origin, "second")
    clone = tmp_path / "clone"
    subprocess.run(
        ["git", "clone", "-q", "--depth", "1", origin.as_uri(), str(clone)],
        check=True, capture_output=True, text=True)
    assert head(clone) == newest
    zone = FakeZone(manifest=manifest_for("documents", older), fail_on_write=True)
    plan = plan_for(clone, "documents", zone)
    message = "\n".join(plan.refusals)
    assert older in message and "fetch full history" in message
    allowed = plan_for(clone, "documents", zone, allow_older_commit=True)
    assert allowed.refusals == []


def test_several_refusals_reported_together(tmp_path):
    root = make_repo(tmp_path, {
        "public/documents/a.json": "a",
        "public/documents/data.csv": LFS_POINTER,
        "public/documents/weird.bin": b"\x00",
    })
    write(root, "public/documents/a.json", "changed")
    files = {"data/wrong.json": {"sha256": sha(b"x"),
             "type": "application/json; charset=utf-8"}}
    zone = FakeZone(manifest=manifest_for("documents", "b" * 40, files),
                    fail_on_write=True)
    plan = plan_for(root, "documents", zone)
    message = "\n".join(plan.refusals)
    assert "public/documents/a.json" in message
    assert "b" * 40 in message and "fetch full history" in message
    assert "data/wrong.json" in message
    assert "documents/data.csv" in message
    assert "documents/weird.bin" in message
    assert len(plan.refusals) >= 4


def test_local_zone_roundtrip(tmp_path):
    zone = deploy_site.LocalZone(tmp_path / "zone")
    assert zone.get("a/b.txt") is None
    assert zone.list_files() == {}
    zone.put("a/b.txt", b"hello", "text/plain; charset=utf-8")
    assert zone.get("a/b.txt") == b"hello"
    assert zone.list_files() == {"a/b.txt": sha(b"hello")}
    zone.delete("a/b.txt")
    assert zone.get("a/b.txt") is None
    zone.delete("missing.txt")
    assert zone.list_files() == {}


def run_main(capsys, argv, **kw):
    code = deploy_site.main(argv, **kw)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_dry_run_local_prints_plan_and_writes_nothing(tmp_path, capsys):
    files = documents_fixture()
    files["public/documents/a.json"] = "hello"
    root = make_repo(tmp_path, files)
    write(root, "public/documents/.DS_Store", "junk")
    target = tmp_path / "target"
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--dry-run", "--root", str(root)],
        builders={"documents": (lambda r: None,)})
    assert code == 0, err
    assert not target.exists()
    assert "documents:" in out
    assert "+ documents/a.json" in out
    total = len(b"hello") + len(DOCUMENTS_INDEX.encode()) + len(b"archive")
    assert f"uploads: 3 files, {total} bytes" in out
    assert "deletes: 0 files" in out
    assert "documents/.DS_Store" in out


def test_dry_run_local_target_reads_documents_subzone_and_prints_pending_notice(tmp_path, capsys):
    files = documents_fixture()
    files.update({
        "public/documents/a.json": "a",
        "public/documents/b.json": "b",
    })
    root = make_repo(tmp_path, files)
    files = entries_for(root, ["documents/a.json", "documents/b.json"])
    manifest = manifest_for(
        "documents", head(root), files,
        pending={"commit": head(root), "paths": ["documents/a.json"]})
    target = tmp_path / "target"
    write(target, "documents/.deploy-manifest.json", manifest)
    write(target, "data/.deploy-manifest.json", b"not json")
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--dry-run", "--root", str(root)],
        builders={"documents": (lambda r: None,)})
    assert code == 0, err
    assert head(root) in out and "1 path" in out
    assert "+ documents/a.json" in out
    assert "+ documents/b.json" not in out


def test_dry_run_refused_prints_plan_and_refusals(tmp_path, capsys):
    files = documents_fixture()
    files.update({
        "public/documents/a.json": "a",
        "public/documents/weird.bin": b"\x00",
    })
    root = make_repo(tmp_path, files)
    write(root, "public/documents/a.json", "changed")
    target = tmp_path / "target"
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--dry-run", "--root", str(root)],
        builders={"documents": (lambda r: None,)})
    assert code == 1
    assert not target.exists()
    assert "+ documents/a.json" in out
    assert "public/documents/a.json" in err
    assert "documents/weird.bin" in err
    assert "content type" in err


def test_without_dry_run_refusal_prints_counts_and_no_file_lines(tmp_path, capsys):
    files = documents_fixture()
    files.update({
        "public/documents/a.json": "a",
        "public/documents/b.json": "b",
    })
    root = make_repo(tmp_path, files)
    target = tmp_path / "target"
    missing = "a" * 40
    write(target, "documents/.deploy-manifest.json",
          manifest_for("documents", missing))
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--root", str(root)],
        builders={"documents": (lambda r: None,)})
    assert code == 1
    assert "uploads: 4 files" in out
    assert "deletes: 0 files" in out
    assert "documents/a.json" not in out
    assert "+ " not in out
    assert missing in err and "fetch full history" in err


def test_malformed_manifest_still_prints_excluded_files(tmp_path, capsys):
    files = documents_fixture()
    files["public/documents/a.json"] = "a"
    root = make_repo(tmp_path, files)
    write(root, "public/documents/.DS_Store", "junk")
    target = tmp_path / "target"
    write(target, "documents/.deploy-manifest.json", b"not json")
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--dry-run",
                 "--root", str(root)],
        builders={"documents": (lambda r: None,)})
    assert code == 1
    assert "no plan:" in out
    assert "excluded: 1 file" in out
    assert "documents/.DS_Store" in out


def opener_manifest_absent(calls):
    def opener(req, timeout=None):
        calls.append((req.get_method(), req.full_url))
        if req.get_method() == "GET" and req.full_url.endswith(".deploy-manifest.json"):
            raise urllib.error.HTTPError(req.full_url, 404, "nf", Message(), None)
        if req.get_method() == "GET":
            return Resp(b"[]")
        raise AssertionError(f"unexpected request {req.get_method()} {req.full_url}")
    return opener


def test_documents_only_needs_no_built_files_and_no_data_credentials(tmp_path, capsys):
    files = documents_fixture()
    files["public/documents/a.json"] = "a"
    root = make_repo(tmp_path, files)
    assert not (root / site_files.BUILT_FILES[0]).exists()
    target = tmp_path / "target"
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--dry-run", "--root", str(root)],
        env={}, builders={"documents": (lambda r: None,)})
    assert code == 0, err
    assert "+ documents/a.json" in out

    calls = []
    opener = opener_manifest_absent(calls)
    env = {
        "BUNNY_DOCUMENTS_STORAGE_ZONE": "docs-zone",
        "BUNNY_DOCUMENTS_STORAGE_KEY": "docs-key",
    }
    code, out, err = run_main(
        capsys, ["documents", "--target", "bunny", "--dry-run", "--root", str(root)],
        env=env, opener=opener, builders={"documents": (lambda r: None,)})
    assert code == 0, err
    assert calls and all("/docs-zone/" in url for _, url in calls)


def test_missing_credentials_name_variables_and_make_no_request(tmp_path, capsys):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})

    def opener(req, timeout=None):
        raise AssertionError("request made without credentials")

    def builder(r):
        raise AssertionError("builder called despite missing credentials")

    code, out, err = run_main(
        capsys, ["all", "--target", "bunny", "--dry-run", "--root", str(root)],
        env={}, opener=opener, builders={"data": (builder,), "documents": (builder,)})
    assert code == 1
    for name in ["BUNNY_DATA_STORAGE_ZONE", "BUNNY_DATA_STORAGE_KEY",
                 "BUNNY_DOCUMENTS_STORAGE_ZONE", "BUNNY_DOCUMENTS_STORAGE_KEY"]:
        assert name in err

    calls = []
    env = {"BUNNY_DATA_STORAGE_ZONE": "d", "BUNNY_DATA_STORAGE_KEY": "secret-value"}
    code, out, err = run_main(
        capsys, ["documents", "--target", "bunny", "--dry-run", "--root", str(root)],
        env=env, opener=opener_manifest_absent(calls))
    assert code == 1
    assert "BUNNY_DOCUMENTS_STORAGE_ZONE" in err
    assert "BUNNY_DOCUMENTS_STORAGE_KEY" in err
    assert "BUNNY_DATA_STORAGE_KEY" not in err
    assert "secret-value" not in out + err
    assert calls == []


def test_data_build_runs_before_status_check_and_is_injectable(tmp_path, capsys):
    files = documents_fixture()
    files.update({
        "public/index.html": "home",
        "public/documents/doc.json": "doc",
    })
    root = make_repo(tmp_path, files, ignore=BUILT_IGNORE)
    target = tmp_path / "target"
    calls = []

    def dirty_builder(r):
        calls.append(r)
        write_built(r)
        write(r, "public/extra.txt", "from build")

    code, out, err = run_main(
        capsys, ["data", "--target", f"local:{target}", "--dry-run", "--root", str(root)],
        builders={"data": (dirty_builder,)})
    assert code == 1
    assert calls == [root]
    assert "public/extra.txt" in err
    assert not target.exists()
    (root / "public/extra.txt").unlink()

    calls.clear()

    def clean_builder(r):
        calls.append(r)
        write_built(r)

    code, out, err = run_main(
        capsys, ["data", "--target", f"local:{target}", "--dry-run", "--root", str(root)],
        builders={"data": (clean_builder,)})
    assert code == 0, err
    assert calls == [root]
    assert "+ foi-disclosures.json" in out
    assert "+ index.html" in out

    def no_build(r):
        raise AssertionError("builder called for documents-only")

    doc_target = tmp_path / "doc-target"
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{doc_target}", "--dry-run", "--root", str(root)],
        builders={"data": (no_build,), "documents": (lambda r: None,)})
    assert code == 0, err


def test_missing_built_file_after_build_is_reported(tmp_path, capsys):
    root = make_repo(tmp_path, {"public/index.html": "home"}, ignore=BUILT_IGNORE)
    target = tmp_path / "target"
    code, out, err = run_main(
        capsys, ["data", "--target", f"local:{target}", "--dry-run", "--root", str(root)],
        builders={"data": (lambda r: None,)})
    assert code == 1
    assert "build_foi_combined.py" in err
    assert "public/foi-disclosures.json" in err


def test_gitignored_archive_is_listed_and_not_deleted_when_zone_has_it(tmp_path):
    root = make_repo(
        tmp_path,
        {"public/documents/index.json": DOCUMENTS_INDEX},
        ignore="public/documents/doc-a/bundle.tar.gz\n",
    )
    write(root, "public/documents/doc-a/bundle.tar.gz", b"archive")
    index_bytes = (root / "public/documents/index.json").read_bytes()
    files = {
        "documents/index.json": {
            "sha256": sha(index_bytes),
            "type": site_files.content_type("documents/index.json"),
        },
        "documents/doc-a/bundle.tar.gz": {
            "sha256": sha(b"archive"),
            "type": site_files.content_type("documents/doc-a/bundle.tar.gz"),
        },
    }
    zone = MemoryZone(
        "documents", manifest=manifest_for("documents", head(root), files))
    plan = deploy_site.plan_deployment(
        root, ["documents"], {"documents": zone},
        builders={"documents": (lambda r: None,)})

    assert plan.refusals == []
    part = plan.parts[0]
    assert [f.path for f in part.local_files] == [
        "documents/doc-a/bundle.tar.gz", "documents/index.json"]
    assert part.deletes == []
    assert part.uploads == []


@pytest.mark.parametrize("part", ["documents", "all"])
def test_missing_archive_stops_before_any_write(tmp_path, part):
    root = make_repo(tmp_path, {
        "public/documents/index.json": DOCUMENTS_INDEX,
        "public/index.html": "home",
    }, ignore=BUILT_IGNORE)
    docs_zone = MemoryZone("documents")
    zones = {"documents": docs_zone}
    parts = ["documents"]
    if part == "all":
        data_zone = MemoryZone("data")
        zones["data"] = data_zone
        parts = ["documents", "data"]

    with pytest.raises(site_files.SiteFilesError) as exc:
        deploy_site.plan_deployment(
            root, parts, zones,
            builders={"data": (write_built,),
                      "documents": (lambda r: None,)})

    message = str(exc.value)
    assert "public/documents/doc-a/bundle.tar.gz" in message
    assert "scripts/build_document_bundles.py" in message
    for zone in zones.values():
        assert not [event for event in zone.events
                    if event[0] in {"put", "delete"}]
        assert zone.files == {}


@pytest.mark.parametrize("part", ["data", "all"])
def test_missing_motions_built_file_stops_before_any_write(tmp_path, part):
    files = documents_fixture()
    files.update({"public/index.html": "home"})
    root = make_repo(tmp_path, files, ignore=BUILT_IGNORE)
    docs_zone = MemoryZone("documents")
    data_zone = MemoryZone("data")
    zones = {"documents": docs_zone, "data": data_zone}
    parts = ["data"] if part == "data" else ["documents", "data"]

    def data_builder(r):
        write_built(r, motions=False)

    with pytest.raises(site_files.SiteFilesError) as exc:
        deploy_site.plan_deployment(
            root, parts, zones,
            builders={"data": (data_builder,),
                      "documents": (lambda r: None,)})

    message = str(exc.value)
    for rel in [rel for rel in site_files.BUILT_FILES if "/motions/" in rel]:
        assert rel in message
    assert "scripts/build_motions_combined.py" in message
    for zone in zones.values():
        assert not [event for event in zone.events
                    if event[0] in {"put", "delete"}]
        assert zone.files == {}


def test_ignored_motions_files_are_listed_and_not_planned_for_deletion(tmp_path):
    root = make_repo(tmp_path, {"public/index.html": "home"},
                     ignore=BUILT_IGNORE)
    write_built(root)
    motions = [rel[len("public/"):] for rel in site_files.BUILT_FILES
               if "/motions/" in rel]
    local_paths = ["index.html", *[
        rel[len("public/"):] for rel in site_files.BUILT_FILES]]
    files = entries_for(root, local_paths)
    zone = MemoryZone(
        "data", manifest=manifest_for("data", head(root), files))
    plan = deploy_site.plan_deployment(
        root, ["data"], {"data": zone}, builders={"data": ()})

    assert plan.refusals == []
    part = plan.parts[0]
    assert [f.path for f in part.local_files] == sorted(local_paths)
    for site in motions:
        assert site in [f.path for f in part.local_files]
    assert part.deletes == []
    assert part.uploads == []


def test_documents_plan_does_not_require_data_built_files(tmp_path):
    root = make_repo(tmp_path, documents_fixture())
    assert not (root / site_files.BUILT_FILES[0]).exists()
    zone = MemoryZone("documents")
    plan = deploy_site.plan_deployment(
        root, ["documents"], {"documents": zone},
        builders={"documents": (lambda r: None,)})

    assert plan.refusals == []
    part = plan.parts[0]
    assert [f.path for f in part.local_files] == [
        "documents/doc-a/bundle.tar.gz", "documents/index.json"]
    assert all(f.path.startswith("documents/") for f in part.local_files)
    assert all("data/" not in f.path for f in part.local_files)


def test_data_plan_does_not_require_document_archives(tmp_path):
    root = make_repo(tmp_path, {
        "public/index.html": "home",
        "public/documents/index.json": DOCUMENTS_INDEX,
    }, ignore=BUILT_IGNORE)
    assert not (root / "public/documents/doc-a/bundle.tar.gz").exists()
    zone = MemoryZone("data")
    plan = deploy_site.plan_deployment(
        root, ["data"], {"data": zone}, builders={"data": (write_built,)})

    assert plan.refusals == []
    part = plan.parts[0]
    assert all(not f.path.startswith("documents/") for f in part.local_files)
    assert all(f.path not in {
        "documents/doc-a/bundle.tar.gz", "documents/index.json"}
        for f in part.local_files)


def test_all_orders_documents_before_data(tmp_path, capsys):
    files = documents_fixture()
    files.update({
        "public/documents/a.json": "a",
        "public/index.html": "home",
    })
    root = make_repo(tmp_path, files, ignore=BUILT_IGNORE)
    target = tmp_path / "target"
    code, out, err = run_main(
        capsys, ["all", "--target", f"local:{target}", "--dry-run", "--root", str(root)],
        builders={"data": (write_built,), "documents": (lambda r: None,)})
    assert code == 0, err
    assert out.index("documents:") < out.index("data:")


def test_bunny_key_absent_from_output(tmp_path, capsys):
    files = documents_fixture()
    files["public/documents/a.json"] = "a"
    root = make_repo(tmp_path, files)
    key = "super-secret-key-value"
    calls = []
    env = {
        "BUNNY_DOCUMENTS_STORAGE_ZONE": "docs-zone",
        "BUNNY_DOCUMENTS_STORAGE_KEY": key,
    }
    code, out, err = run_main(
        capsys, ["documents", "--target", "bunny", "--dry-run", "--root", str(root)],
        env=env, opener=opener_manifest_absent(calls),
        builders={"documents": (lambda r: None,)})
    assert code == 0, err
    assert key not in out + err

    write(root, "public/documents/a.json", "changed")
    calls = []
    code, out, err = run_main(
        capsys, ["documents", "--target", "bunny", "--dry-run", "--root", str(root)],
        env=env, opener=opener_manifest_absent(calls),
        builders={"documents": (lambda r: None,)})
    assert code == 1
    assert key not in out + err


class MemoryZone:
    """In-memory zone that records calls in order and validates manifests."""

    def __init__(self, part, manifest=None, files=None, events=None):
        self.part = part
        self.manifest = manifest
        self.files = dict(files or {})
        self.types = {}
        self.events = [] if events is None else events
        self.manifest_writes = []
        self.fail_puts = {}
        self.put_errors = {}
        self.fail_deletes = {}
        self.fail_manifest_puts = set()
        self.manifest_put_attempts = 0

    def fail_put(self, path, times=1):
        self.fail_puts[path] = self.fail_puts.get(path, 0) + times

    def fail_put_with(self, path, exc):
        self.put_errors[path] = exc

    def fail_manifest_put_at(self, attempt):
        self.fail_manifest_puts.add(attempt)

    def fail_delete(self, path, times=1):
        self.fail_deletes[path] = self.fail_deletes.get(path, 0) + times

    @staticmethod
    def _take(mapping, path):
        remaining = mapping.get(path, 0)
        if remaining <= 0:
            return False
        mapping[path] = remaining - 1
        return True

    def get(self, path):
        self.events.append(("get", path))
        if path == deploy_site.MANIFEST_PATH:
            return self.manifest
        return self.files.get(path)

    def put(self, path, data, content_type="application/octet-stream"):
        self.events.append(("put", path))
        if path in self.put_errors:
            raise self.put_errors.pop(path)
        if self._take(self.fail_puts, path):
            raise bunny_storage.StorageError(f"put {path} failed: HTTP 500")
        if path == deploy_site.MANIFEST_PATH:
            self.manifest_put_attempts += 1
            if self.manifest_put_attempts in self.fail_manifest_puts:
                self.fail_manifest_puts.discard(self.manifest_put_attempts)
                raise bunny_storage.StorageError(f"put {path} failed: HTTP 500")
            site_publish.parse_manifest(data, self.part)
            self.manifest = data
            self.manifest_writes.append(data)
        else:
            self.files[path] = bytes(data)
            self.types[path] = content_type

    def delete(self, path):
        self.events.append(("delete", path))
        if self._take(self.fail_deletes, path):
            raise bunny_storage.StorageError(f"delete {path} failed: HTTP 500")
        self.files.pop(path, None)
        self.types.pop(path, None)

    def list_files(self):
        self.events.append(("list",))
        return {p: sha(data) for p, data in self.files.items()}


class FakePurger:
    def __init__(self, events=None):
        self.events = [] if events is None else events
        self.urls = []
        self.fail_next = 0

    def purge(self, url):
        self.events.append(("purge", url))
        self.urls.append(url)
        if self.fail_next > 0:
            self.fail_next -= 1
            raise bunny_storage.StorageError(f"purge {url} failed: HTTP 500")


FIXED_NOW = datetime(2026, 12, 20, 12, 0, 0, tzinfo=timezone.utc)
BASE = "https://example.test"


def fixed_clock():
    return FIXED_NOW


def publish_plan(root, parts, zones, *, purger=None, clock=fixed_clock,
                 workers=1, lines=None, warnings=None, **plan_kw):
    plan_kw.setdefault("built_files", ())
    plan_kw.setdefault("builders", {})
    plan = deploy_site.plan_deployment(root, parts, zones, **plan_kw)
    assert plan.refusals == []
    out = [] if lines is None else lines
    warn = [] if warnings is None else warnings
    summary = site_publish.publish(
        plan, zones, purger=purger, clock=clock, workers=workers,
        base_url=BASE, emit=out.append, warn=warn.append)
    return plan, summary, out, warn


def manifest_obj(zone):
    return json.loads(zone.manifest.decode())


def test_publish_first_then_second_run_writes_nothing(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    zone = MemoryZone("documents")
    purger = FakePurger()
    publish_plan(root, ["documents"], {"documents": zone}, purger=purger)
    assert zone.files["documents/a.json"] == b"a"
    assert manifest_obj(zone)["commit"] == head(root)
    assert purger.urls

    plan = plan_for(root, "documents", zone)
    assert plan.refusals == []
    zone.events.clear()
    purger.urls.clear()
    before = zone.manifest
    lines = []
    summary = site_publish.publish(
        plan, {"documents": zone}, purger=purger, clock=fixed_clock,
        workers=1, base_url=BASE, emit=lines.append, warn=lambda m: None)
    assert zone.events == []
    assert purger.urls == []
    assert zone.manifest == before
    assert summary.uploaded == 0
    assert summary.deleted == 0
    assert summary.failed_deletions == 0
    assert summary.unchanged == 1
    assert "nothing to do" in "\n".join(lines)


def test_publish_new_commit_with_same_files_only_writes_manifest(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    zone = MemoryZone("documents")
    purger = FakePurger()
    publish_plan(root, ["documents"], {"documents": zone}, purger=purger)
    git(root, "commit", "--allow-empty", "-qm", "empty")
    new_head = head(root)

    later = datetime(2026, 12, 21, 0, 0, 0, tzinfo=timezone.utc)
    plan = plan_for(root, "documents", zone)
    assert plan.refusals == []
    zone.events.clear()
    purger.urls.clear()
    summary = site_publish.publish(
        plan, {"documents": zone}, purger=purger, clock=lambda: later,
        workers=1, base_url=BASE, emit=lambda m: None, warn=lambda m: None)
    assert zone.events == [("put", deploy_site.MANIFEST_PATH)]
    assert purger.urls == []
    assert summary.uploaded == 0
    assert summary.deleted == 0
    obj = manifest_obj(zone)
    assert obj["commit"] == new_head
    assert obj["published_at"] == "2026-12-21T00:00:00Z"
    assert "pending" not in obj


def test_publish_order_pending_data_index_purge_delete_purge_final(tmp_path):
    root = make_repo(tmp_path, {
        "public/data.ndjson": "data",
        "public/latest/foo/index.json": "{}",
        "public/latest/bar/meta.json": "{}",
        "public/catalog/terms.ttl": "@prefix x: <x:> .",
        "public/index.html": "home",
        "public/llms.txt": "llms",
    })
    old_files = {
        "old.json": {
            "sha256": sha(b"old"),
            "type": "application/json; charset=utf-8",
        }
    }
    events = []
    zone = MemoryZone(
        "data", manifest=manifest_for("data", head(root), old_files),
        files={"old.json": b"old"}, events=events)
    purger = FakePurger(events=events)
    plan = plan_for(
        root, "data", zone, builders={"data": (lambda r: None,)}, built_files=(),
        allow_mass_delete=True)
    assert plan.refusals == []
    expected_uploads = [
        "data.ndjson",
        "latest/bar/meta.json",
        "latest/foo/index.json",
        "catalog/terms.ttl",
        "index.html",
        "llms.txt",
    ]
    assert [f.path for f in plan.parts[0].uploads] == expected_uploads
    events.clear()
    summary = site_publish.publish(
        plan, {"data": zone}, purger=purger, clock=fixed_clock,
        workers=1, base_url=BASE, emit=lambda m: None, warn=lambda m: None)

    assert events[0] == ("put", deploy_site.MANIFEST_PATH)
    assert len(zone.manifest_writes) == 2
    pending_obj = json.loads(zone.manifest_writes[0].decode())
    assert pending_obj["pending"]["paths"] == sorted(
        expected_uploads + ["old.json"])
    uploads = [e for e in events if e[0] == "put"
               and e[1] != deploy_site.MANIFEST_PATH]
    assert [path for _, path in uploads] == expected_uploads
    manifest_positions = [
        i for i, e in enumerate(events)
        if e == ("put", deploy_site.MANIFEST_PATH)]
    assert len(manifest_positions) == 2
    assert manifest_positions[0] == 0
    assert manifest_positions[-1] == len(events) - 1

    last_upload = max(
        i for i, e in enumerate(events)
        if e[0] == "put" and e[1] != deploy_site.MANIFEST_PATH)
    delete_pos = events.index(("delete", "old.json"))
    purges_before_delete = [
        e[1] for e in events[last_upload + 1:delete_pos] if e[0] == "purge"]
    purges_after_delete = [
        e[1] for e in events[delete_pos + 1:manifest_positions[-1]]
        if e[0] == "purge"]
    assert purges_before_delete == [
        f"{BASE}/{path}" for path in expected_uploads[:4]
    ] + [f"{BASE}/index.html", f"{BASE}/", f"{BASE}/llms.txt"]
    assert purges_after_delete == [f"{BASE}/old.json"]
    assert summary.uploaded == len(expected_uploads)
    assert summary.deleted == 1
    assert summary.failed_deletions == 0
    final = manifest_obj(zone)
    assert "pending" not in final
    assert set(final["files"]) == set(expected_uploads)
    assert final["commit"] == head(root)
    assert final["published_at"] == "2026-12-20T12:00:00Z"


def test_failed_data_upload_keeps_old_index_and_next_run_repairs(tmp_path):
    root = make_repo(tmp_path, {
        "public/a.ndjson": "old data",
        "public/index.html": "old index",
        "public/obsolete.json": "{}",
    })
    zone = MemoryZone("data")
    purger = FakePurger()
    publish_plan(
        root, ["data"], {"data": zone}, purger=purger,
        builders={"data": (lambda r: None,)}, built_files=())

    write(root, "public/a.ndjson", "new data")
    write(root, "public/index.html", "new index")
    (root / "public/obsolete.json").unlink()
    second = commit_all(root, "second")

    plan = plan_for(
        root, "data", zone, allow_mass_delete=True,
        builders={"data": (lambda r: None,)}, built_files=())
    assert plan.refusals == []
    assert [f.path for f in plan.parts[0].uploads] == [
        "a.ndjson", "index.html"]
    zone.fail_put("a.ndjson", 1)
    zone.events.clear()
    purger.urls.clear()
    with pytest.raises(site_publish.PublishError) as exc:
        site_publish.publish(
            plan, {"data": zone}, purger=purger, clock=fixed_clock,
            workers=1, base_url=BASE, emit=lambda m: None, warn=lambda m: None)
    assert "a.ndjson" in str(exc.value)
    assert zone.files["index.html"] == b"old index"
    put_paths = [p for k, p in zone.events if k == "put" and p !=".deploy-manifest.json"]
    assert put_paths == ["a.ndjson"]
    assert purger.urls == []
    assert not any(k == "delete" for k, _ in zone.events)
    assert "obsolete.json" in zone.files
    pending = manifest_obj(zone)["pending"]
    assert pending["commit"] == second
    assert set(pending["paths"]) == {
        "a.ndjson", "index.html", "obsolete.json"}

    plan2 = plan_for(
        root, "data", zone, allow_mass_delete=True,
        builders={"data": (lambda r: None,)}, built_files=())
    assert plan2.refusals == []
    zone.events.clear()
    purger.urls.clear()
    summary = site_publish.publish(
        plan2, {"data": zone}, purger=purger, clock=fixed_clock,
        workers=1, base_url=BASE, emit=lambda m: None, warn=lambda m: None)
    assert zone.files["a.ndjson"] == b"new data"
    assert zone.files["index.html"] == b"new index"
    assert "obsolete.json" not in zone.files
    final = manifest_obj(zone)
    assert "pending" not in final
    assert final["commit"] == second
    assert set(final["files"]) == {"a.ndjson", "index.html"}
    assert summary.uploaded == 2
    assert summary.deleted == 1


def test_revert_reuploads_old_bytes_after_failed_run(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "A"})
    zone = MemoryZone("documents")
    purger = FakePurger()
    publish_plan(root, ["documents"], {"documents": zone}, purger=purger)

    write(root, "public/documents/a.json", "B")
    commit_all(root, "change to B")
    plan = plan_for(root, "documents", zone)
    assert [f.path for f in plan.parts[0].uploads] == ["documents/a.json"]
    purger.fail_next = 1
    with pytest.raises(site_publish.PublishError):
        site_publish.publish(
            plan, {"documents": zone}, purger=purger, clock=fixed_clock,
            workers=1, base_url=BASE, emit=lambda m: None, warn=lambda m: None)
    assert zone.files["documents/a.json"] == b"B"
    failed_manifest = manifest_obj(zone)
    assert failed_manifest["files"]["documents/a.json"]["sha256"] == sha(b"A")
    assert failed_manifest["pending"]["paths"] == ["documents/a.json"]

    write(root, "public/documents/a.json", "A")
    third = commit_all(root, "restore A")
    plan2 = plan_for(root, "documents", zone)
    assert plan2.refusals == []
    assert [f.path for f in plan2.parts[0].uploads] == ["documents/a.json"]
    zone.events.clear()
    purger.urls.clear()
    site_publish.publish(
        plan2, {"documents": zone}, purger=purger, clock=fixed_clock,
        workers=1, base_url=BASE, emit=lambda m: None, warn=lambda m: None)
    assert zone.files["documents/a.json"] == b"A"
    assert ("put", "documents/a.json") in zone.events
    final = manifest_obj(zone)
    assert final["commit"] == third
    assert "pending" not in final
    assert final["files"]["documents/a.json"]["sha256"] == sha(b"A")


def test_failed_first_publish_resumes_and_keeps_listing_files_in_pending(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    zone = MemoryZone("documents", manifest=None, files={"documents/old.json": b"old"})
    purger = FakePurger()
    plan = plan_for(root, "documents", zone, allow_mass_delete=True)
    assert plan.refusals == []
    zone.fail_put("documents/a.json", 1)
    with pytest.raises(site_publish.PublishError) as exc:
        site_publish.publish(
            plan, {"documents": zone}, purger=purger, clock=fixed_clock,
            workers=1, base_url=BASE, emit=lambda m: None, warn=lambda m: None)
    assert "documents/a.json" in str(exc.value)
    parsed = site_publish.parse_manifest(zone.manifest, "documents")
    assert parsed.commit is None
    assert parsed.published_at is None
    assert parsed.pending_commit == head(root)
    assert set(parsed.pending_paths) == {"documents/a.json", "documents/old.json"}
    raw = manifest_obj(zone)
    assert raw["files"]["documents/old.json"]["sha256"] == sha(b"old")
    assert raw["files"]["documents/old.json"]["type"] is None
    assert b"old" in zone.files.values()

    zone.events.clear()
    purger.urls.clear()
    plan2 = plan_for(root, "documents", zone, allow_mass_delete=True)
    assert plan2.refusals == []
    summary = site_publish.publish(
        plan2, {"documents": zone}, purger=purger, clock=fixed_clock,
        workers=1, base_url=BASE, emit=lambda m: None, warn=lambda m: None)
    assert zone.files == {"documents/a.json": b"a"}
    final = manifest_obj(zone)
    assert final["commit"] == head(root)
    assert "pending" not in final
    assert set(final["files"]) == {"documents/a.json"}
    assert summary.uploaded == 1
    assert summary.deleted == 1


def test_failed_deletion_warns_keeps_file_and_retries_next_run(tmp_path):
    files = {f"public/documents/keep{i}.json": f"k{i}" for i in range(10)}
    files["public/documents/old.json"] = "old"
    root = make_repo(tmp_path, files)
    zone = MemoryZone("documents")
    purger = FakePurger()
    publish_plan(root, ["documents"], {"documents": zone}, purger=purger)

    (root / "public/documents/old.json").unlink()
    commit_all(root, "remove old")
    plan = plan_for(root, "documents", zone)
    assert plan.refusals == []
    assert plan.parts[0].deletes == ["documents/old.json"]
    zone.fail_delete("documents/old.json", 1)
    zone.events.clear()
    purger.urls.clear()
    warnings = []
    summary = site_publish.publish(
        plan, {"documents": zone}, purger=purger, clock=fixed_clock,
        workers=1, base_url=BASE, emit=lambda m: None, warn=warnings.append)
    assert summary.deleted == 0
    assert summary.failed_deletions == 1
    assert any("warning" in w and "documents/old.json" in w for w in warnings)
    assert zone.files["documents/old.json"] == b"old"
    final = manifest_obj(zone)
    assert "pending" not in final
    assert "documents/old.json" in final["files"]
    assert "documents/old.json" not in purger.urls
    assert ("delete", "documents/old.json") in zone.events

    plan2 = plan_for(root, "documents", zone)
    assert plan2.refusals == []
    zone.events.clear()
    purger.urls.clear()
    warnings2 = []
    summary2 = site_publish.publish(
        plan2, {"documents": zone}, purger=purger, clock=fixed_clock,
        workers=1, base_url=BASE, emit=lambda m: None, warn=warnings2.append)
    assert warnings2 == []
    assert summary2.deleted == 1
    assert summary2.failed_deletions == 0
    assert "documents/old.json" not in zone.files
    assert "documents/old.json" not in manifest_obj(zone)["files"]
    assert f"{BASE}/documents/old.json" in purger.urls


def test_failed_purge_stops_before_delete_and_repairs_next_run(tmp_path):
    files = {f"public/documents/keep{i}.json": f"k{i}" for i in range(10)}
    files["public/documents/old.json"] = "old"
    root = make_repo(tmp_path, files)
    zone = MemoryZone("documents")
    purger = FakePurger()
    publish_plan(root, ["documents"], {"documents": zone}, purger=purger)

    write(root, "public/documents/keep0.json", "changed")
    (root / "public/documents/old.json").unlink()
    second = commit_all(root, "change and remove")
    plan = plan_for(root, "documents", zone)
    assert plan.refusals == []
    zone.events.clear()
    purger.urls.clear()
    purger.fail_next = 1
    with pytest.raises(site_publish.PublishError) as exc:
        site_publish.publish(
            plan, {"documents": zone}, purger=purger, clock=fixed_clock,
            workers=1, base_url=BASE, emit=lambda m: None, warn=lambda m: None)
    assert "documents/keep0.json" in str(exc.value)
    assert not any(k == "delete" for k, _ in zone.events)
    assert zone.files["documents/old.json"] == b"old"
    assert "pending" in manifest_obj(zone)
    assert manifest_obj(zone)["pending"]["commit"] == second
    assert zone.files["documents/keep0.json"] == b"changed"

    plan2 = plan_for(root, "documents", zone)
    assert plan2.refusals == []
    zone.events.clear()
    purger.urls.clear()
    summary = site_publish.publish(
        plan2, {"documents": zone}, purger=purger, clock=fixed_clock,
        workers=1, base_url=BASE, emit=lambda m: None, warn=lambda m: None)
    assert zone.files["documents/keep0.json"] == b"changed"
    assert "documents/old.json" not in zone.files
    final = manifest_obj(zone)
    assert "pending" not in final
    assert final["commit"] == second
    assert summary.uploaded == 1
    assert summary.deleted == 1


def test_allow_older_commit_publishes_the_older_commit_files(tmp_path, capsys):
    files = documents_fixture()
    files["public/documents/a.json"] = "A"
    root = make_repo(tmp_path, files)
    commit_a = head(root)
    write(root, "public/documents/a.json", "B")
    commit_b = commit_all(root, "B")
    git(root, "checkout", "-q", commit_a)
    assert head(root) == commit_a

    target = tmp_path / "target"
    files_b = {"documents/a.json": {
        "sha256": sha(b"B"), "type": "application/json; charset=utf-8"}}
    write(target, "documents/.deploy-manifest.json",
          manifest_for("documents", commit_b, files_b))
    write(target, "documents/documents/a.json", b"B")

    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--root", str(root)],
        env={}, builders={"documents": (lambda r: None,)})
    assert code == 1
    assert (target / "documents/documents/a.json").read_bytes() == b"B"

    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}",
                 "--allow-older-commit", "--root", str(root)],
        env={}, builders={"documents": (lambda r: None,)})
    assert code == 0, err
    assert (target / "documents/documents/a.json").read_bytes() == b"A"
    manifest = json.loads(
        (target / "documents/.deploy-manifest.json").read_text())
    assert manifest["commit"] == commit_a
    assert manifest["files"]["documents/a.json"]["sha256"] == sha(b"A")


def test_documents_publish_never_touches_data_zone(tmp_path):
    root = make_repo(tmp_path, {
        "public/documents/a.json": "a",
        "public/index.html": "home",
    })
    docs = MemoryZone("documents")
    data = MemoryZone("data", files={"index.html": b"home"})
    purger = FakePurger()
    plan = deploy_site.plan_deployment(
        root, ["documents"], {"documents": docs, "data": data},
        built_files=(), builders={"documents": (lambda r: None,)})
    assert plan.refusals == []
    data_before = data.manifest
    data_files_before = dict(data.files)
    site_publish.publish(
        plan, {"documents": docs, "data": data}, purger=purger,
        clock=fixed_clock, workers=1, base_url=BASE,
        emit=lambda m: None, warn=lambda m: None)
    assert data.events == []
    assert data.manifest == data_before
    assert data.files == data_files_before
    assert all("/documents/" in url for url in purger.urls)


@pytest.mark.parametrize("bad_part", ["documents", "data"])
def test_all_refusal_in_either_part_writes_to_neither(tmp_path, capsys, bad_part):
    files = documents_fixture()
    files.update({
        "public/documents/a.json": "a",
        "public/index.html": "home",
        f"public/{'documents/' if bad_part == 'documents' else ''}weird.bin": b"\x00",
    })
    root = make_repo(tmp_path, files, ignore=BUILT_IGNORE)
    target = tmp_path / "target"
    code, out, err = run_main(
        capsys, ["all", "--target", f"local:{target}", "--root", str(root)],
        env={}, builders={"data": (write_built,), "documents": (lambda r: None,)})
    assert code == 1
    assert "content type" in err
    assert not target.exists()


def test_purge_urls_directory_and_wildcard():
    base = "https://data.publicinformation.ie"
    assert site_publish.purge_urls(
        base, "data", ["index.html"]) == [
            f"{base}/index.html", f"{base}/"]
    assert site_publish.purge_urls(
        base, "documents", ["documents/slug/index.html"]) == [
            f"{base}/documents/slug/index.html", f"{base}/documents/slug/"]
    assert site_publish.purge_urls(
        base, "documents", ["documents/my file.json"]) == [
            f"{base}/documents/my%20file.json"]


def test_large_publish_purges_each_changed_file():
    base = "https://data.publicinformation.ie"
    paths = [f"f{i}.json" for i in range(site_publish.MAX_EXACT_PURGES)]
    assert site_publish.purge_urls(base, "data", paths) == [
        f"{base}/{p}" for p in paths]


def test_purge_above_the_limit_uses_an_explicit_wildcard():
    base = "https://data.publicinformation.ie"
    names = [f"f{i}.json" for i in range(site_publish.MAX_EXACT_PURGES + 1)]
    assert site_publish.purge_urls(base, "data", names) == [f"{base}/*"]
    assert site_publish.purge_urls(
        base, "documents", [f"documents/{n}" for n in names]) == [
            f"{base}/documents/*"]


class FakeLive:
    """Serves a zone's files as the CDN would; `stale` holds old cached copies."""
    def __init__(self, zone, stale=None):
        self.zone = zone
        self.stale = stale or {}
        self.sleeps = []

    def fetch(self, url):
        path = url.removeprefix(BASE + "/")
        return self.stale.get(path, self.zone.files.get(path))


def republish_with_live(tmp_path, stale, recover_after=None):
    root = make_repo(tmp_path, {
        "public/documents/kept.json": "kept", "public/documents/gone.json": "gone"})
    zone = MemoryZone("documents")
    publish_plan(root, ["documents"], {"documents": zone})
    (root / "public/documents/gone.json").unlink()
    write(root, "public/documents/doc-a/new.json", "new\n")
    commit_all(root)
    live = FakeLive(zone, stale)
    plan = deploy_site.plan_deployment(
        root, ["documents"], {"documents": zone}, built_files=(), builders={},
        allow_mass_delete=True)
    assert plan.refusals == []
    out = []

    def sleep(seconds):
        live.sleeps.append(seconds)
        if recover_after is not None and sum(live.sleeps) >= recover_after:
            live.stale = {}

    site_publish.publish(
        plan, {"documents": zone}, purger=FakePurger(), clock=fixed_clock,
        workers=1, base_url=BASE, emit=out.append, live=live, sleep=sleep)
    return live, out


def test_live_check_passes_when_the_site_serves_the_new_files(tmp_path):
    live, out = republish_with_live(tmp_path, {})
    assert any("live check: 2 changed files are current" in line for line in out)
    assert live.sleeps == []


def test_live_check_retries_before_giving_up(tmp_path):
    live, out = republish_with_live(
        tmp_path, {"documents/doc-a/new.json": b"old"}, recover_after=1)
    assert len(live.sleeps) == 1
    assert any("are current" in line for line in out)


def test_live_check_waits_minutes_for_a_slow_edge(tmp_path):
    # An edge served an old copy for longer than 50 seconds after its purge.
    live, out = republish_with_live(
        tmp_path, {"documents/doc-a/new.json": b"old"}, recover_after=240)
    assert 240 <= sum(live.sleeps) <= 300
    assert any("are current" in line for line in out)


@pytest.mark.parametrize("path", ["documents/doc-a/new.json", "documents/gone.json"])
def test_live_check_fails_when_an_old_copy_is_still_served(tmp_path, path):
    with pytest.raises(site_publish.PublishError, match="old copy.*" + path):
        republish_with_live(tmp_path, {path: b"old"})


def test_live_site_fetch_returns_bytes_and_none_for_missing():
    def opener(req, timeout=None):
        if req.full_url.endswith("/gone"):
            raise urllib.error.HTTPError(req.full_url, 404, "x", Message(), io.BytesIO())
        return io.BytesIO(b"body")
    live = site_publish.LiveSite(opener=opener)
    assert live.fetch(BASE + "/here") == b"body"
    assert live.fetch(BASE + "/gone") is None


def test_site_base_url_default_strip_and_https_check():
    assert site_publish.site_base_url({}) == "https://data.publicinformation.ie"
    assert site_publish.site_base_url(
        {"SITE_BASE_URL": "https://example.test/"}) == "https://example.test"
    for bad in ["http://example.test", "example.test", "https://"]:
        with pytest.raises(site_publish.PublishError) as exc:
            site_publish.site_base_url({"SITE_BASE_URL": bad})
        assert "SITE_BASE_URL" in str(exc.value)
        assert "https" in str(exc.value)


def test_file_changed_after_planning_fails_the_run(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    zone = MemoryZone("documents")
    purger = FakePurger()
    plan = plan_for(root, "documents", zone)
    assert plan.refusals == []
    write(root, "public/documents/a.json", "changed")
    zone.events.clear()
    with pytest.raises(site_publish.PublishError) as exc:
        site_publish.publish(
            plan, {"documents": zone}, purger=purger, clock=fixed_clock,
            workers=1, base_url=BASE, emit=lambda m: None, warn=lambda m: None)
    assert "a.json" in str(exc.value)
    assert "changed" in str(exc.value).lower()
    assert ("put", "documents/a.json") not in zone.events
    assert purger.urls == []
    assert "pending" in manifest_obj(zone)


def test_bunny_publish_requires_purge_key_and_valid_base_before_any_request(
        tmp_path, capsys):
    files = documents_fixture()
    files["public/documents/a.json"] = "a"
    root = make_repo(tmp_path, files)
    storage_env = {
        "BUNNY_DOCUMENTS_STORAGE_ZONE": "docs-zone",
        "BUNNY_DOCUMENTS_STORAGE_KEY": "docs-key",
    }
    calls = []

    def opener(req, timeout=None):
        calls.append(req.full_url)
        raise AssertionError("request made")

    code, out, err = run_main(
        capsys, ["documents", "--target", "bunny", "--root", str(root)],
        env=storage_env, opener=opener)
    assert code == 1
    assert "BUNNY_PURGE_KEY" in err
    assert "docs-key" not in out + err
    assert calls == []

    code, out, err = run_main(
        capsys, ["documents", "--target", "bunny", "--root", str(root)],
        env={}, opener=opener)
    assert code == 1
    for name in ["BUNNY_DOCUMENTS_STORAGE_ZONE",
                 "BUNNY_DOCUMENTS_STORAGE_KEY", "BUNNY_PURGE_KEY"]:
        assert name in err
    assert calls == []

    bad_env = {**storage_env, "BUNNY_PURGE_KEY": "purge-secret",
               "SITE_BASE_URL": "http://example.test"}
    code, out, err = run_main(
        capsys, ["documents", "--target", "bunny", "--root", str(root)],
        env=bad_env, opener=opener)
    assert code == 1
    assert "SITE_BASE_URL" in err and "https" in err
    assert "purge-secret" not in out + err
    assert calls == []

    plan_calls = []
    code, out, err = run_main(
        capsys, ["documents", "--target", "bunny", "--dry-run",
                 "--root", str(root)],
        env=storage_env, opener=opener_manifest_absent(plan_calls),
        builders={"documents": (lambda r: None,)})
    assert code == 0, err


def test_full_local_publish_through_main_without_github_env(
        tmp_path, capsys, monkeypatch):
    for name in list(os.environ):
        if name.startswith("GITHUB_"):
            monkeypatch.delenv(name, raising=False)
    files = documents_fixture()
    files.update({
        "public/documents/a.json": "a",
        "public/index.html": "home",
    })
    root = make_repo(tmp_path, files, ignore=BUILT_IGNORE)
    target = tmp_path / "target"
    env = {k: v for k, v in os.environ.items() if not k.startswith("GITHUB_")}
    code, out, err = run_main(
        capsys, ["all", "--target", f"local:{target}", "--root", str(root),
                 "--workers", "2"],
        env=env, builders={"data": (write_built,), "documents": (lambda r: None,)})
    assert code == 0, err
    assert (target / "documents/documents/a.json").read_bytes() == b"a"
    assert (target / "data/index.html").read_bytes() == b"home"
    assert "skipped (local target has no CDN)" in out
    assert "uploaded" in out and "deleted" in out and "failed deletions" in out
    assert "unchanged" in out
    docs_manifest = target / "documents/.deploy-manifest.json"
    data_manifest = target / "data/.deploy-manifest.json"
    docs_manifest_bytes = docs_manifest.read_bytes()
    data_manifest_bytes = data_manifest.read_bytes()
    assert json.loads(docs_manifest_bytes)["commit"] == head(root)
    assert json.loads(data_manifest_bytes)["commit"] == head(root)

    code, out, err = run_main(
        capsys, ["all", "--target", f"local:{target}", "--root", str(root)],
        env=env, builders={"data": (write_built,), "documents": (lambda r: None,)})
    assert code == 0, err
    assert "nothing to do" in out
    assert "uploaded 0" in out
    assert docs_manifest.read_bytes() == docs_manifest_bytes
    assert data_manifest.read_bytes() == data_manifest_bytes


def test_publish_failure_cli_exits_one_and_keeps_pending(tmp_path, capsys):
    files = documents_fixture()
    files["public/documents/a.json"] = "a"
    root = make_repo(tmp_path, files)
    target = tmp_path / "target"
    (target / "documents/documents/a.json").mkdir(parents=True)
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--root", str(root)],
        env={}, builders={"documents": (lambda r: None,)})
    assert code == 1
    assert "documents/a.json" in err
    manifest = json.loads(
        (target / "documents/.deploy-manifest.json").read_text())
    assert manifest["pending"]["commit"] == head(root)
    assert manifest["pending"]["paths"] == [
        "documents/a.json", "documents/doc-a/bundle.tar.gz",
        "documents/index.json"]


@pytest.mark.parametrize("workers", [1, 4])
def test_worker_keyboard_interrupt_stops_queued_uploads_and_next_run_repairs(
        tmp_path, workers, monkeypatch):
    count = 30
    root = make_repo(tmp_path, {
        f"public/documents/f{i:02d}.json": f"v{i}" for i in range(count)})
    zone = MemoryZone("documents")
    purger = FakePurger()
    plan = plan_for(root, "documents", zone)
    assert plan.refusals == []
    zone.events.clear()
    zone.fail_put_with("documents/f00.json", KeyboardInterrupt())
    # Real uploads are slow network calls. Hold the other uploads until the
    # publisher has seen the interrupt and begun shutting its pool down, or
    # they can all finish before the interrupted thread sets the stop flag.
    shutting_down = threading.Event()

    class SignallingPool(site_publish.ThreadPoolExecutor):
        def shutdown(self, *args, **kwargs):
            shutting_down.set()
            super().shutdown(*args, **kwargs)

    put = zone.put

    def held_put(path, *args):
        if path not in ("documents/f00.json", deploy_site.MANIFEST_PATH):
            assert shutting_down.wait(timeout=10)
        put(path, *args)

    monkeypatch.setattr(site_publish, "ThreadPoolExecutor", SignallingPool)
    monkeypatch.setattr(zone, "put", held_put)
    with pytest.raises(KeyboardInterrupt):
        site_publish.publish(
            plan, {"documents": zone}, purger=purger, clock=fixed_clock,
            workers=workers, base_url=BASE, emit=lambda m: None,
            warn=lambda m: None)
    attempted = [
        p for k, p in zone.events
        if k == "put" and p != deploy_site.MANIFEST_PATH]
    # With 4 workers other uploads may already be in flight, so only require
    # that f00 was tried and at most `workers` uploads were attempted. No delete runs before uploads complete.
    assert "documents/f00.json" in attempted
    if workers == 1:
        assert attempted == ["documents/f00.json"]
    assert len(attempted) <= workers
    assert [kind for kind, _ in zone.events if kind == "delete"] == []
    assert len(zone.files) < count
    pending = manifest_obj(zone)["pending"]
    assert pending["commit"] == head(root)
    assert len(pending["paths"]) == count
    assert purger.urls == []

    plan2 = plan_for(root, "documents", zone)
    assert plan2.refusals == []
    zone.events.clear()
    purger.urls.clear()
    summary = site_publish.publish(
        plan2, {"documents": zone}, purger=purger, clock=fixed_clock,
        workers=workers, base_url=BASE, emit=lambda m: None,
        warn=lambda m: None)
    assert len([p for p in zone.files if p.startswith("documents/")]) == count
    assert "pending" not in manifest_obj(zone)
    assert summary.uploaded == count


class FakeFuture:
    def __init__(self, path):
        self.path = path
        self.cancelled = False

    def cancel(self):
        self.cancelled = True
        return True

    def result(self):
        raise AssertionError("result must not be called")


class FakePool:
    def __init__(self, max_workers):
        self.max_workers = max_workers
        self.futures = []
        self.shutdown_wait = None

    def submit(self, fn, f):
        future = FakeFuture(f.path)
        self.futures.append(future)
        return future

    def shutdown(self, wait=True):
        self.shutdown_wait = wait


def test_waiting_thread_keyboard_interrupt_cancels_queued_futures(
        tmp_path, monkeypatch):
    root = make_repo(tmp_path, {
        f"public/documents/f{i}.json": "x" for i in range(5)})
    zone = MemoryZone("documents")
    purger = FakePurger()
    plan = plan_for(root, "documents", zone)
    assert plan.refusals == []
    zone.events.clear()
    pool = FakePool(2)
    monkeypatch.setattr(
        site_publish, "ThreadPoolExecutor", lambda max_workers: pool)

    def raising_as_completed(futures):
        raise KeyboardInterrupt

    monkeypatch.setattr(site_publish, "as_completed", raising_as_completed)
    with pytest.raises(KeyboardInterrupt):
        site_publish.publish(
            plan, {"documents": zone}, purger=purger, clock=fixed_clock,
            workers=2, base_url=BASE, emit=lambda m: None, warn=lambda m: None)
    assert len(pool.futures) == 5
    assert all(future.cancelled for future in pool.futures)
    assert pool.shutdown_wait is True
    pending = manifest_obj(zone)["pending"]
    assert pending["commit"] == head(root)
    assert len(pending["paths"]) == 5
    assert zone.files == {}
    assert purger.urls == []


def test_publish_interrupt_cli_exits_130_keeps_pending_and_repairs(
        tmp_path, capsys, monkeypatch):
    files = documents_fixture()
    files["public/documents/a.json"] = "a"
    root = make_repo(tmp_path, files)
    target = tmp_path / "target"
    original = deploy_site.LocalZone.put
    state = {"interrupted": False}

    def interrupting_put(self, path, data, content_type="application/octet-stream"):
        if path == "documents/a.json" and not state["interrupted"]:
            state["interrupted"] = True
            raise KeyboardInterrupt
        return original(self, path, data, content_type)

    monkeypatch.setattr(deploy_site.LocalZone, "put", interrupting_put)
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--root", str(root)],
        env={}, builders={"documents": (lambda r: None,)})
    assert code == 130
    message = out + err
    assert "interrupted" in message.lower()
    assert "again" in message.lower()
    assert "repair" in message.lower()
    assert len(err.strip().splitlines()) == 1
    manifest = json.loads(
        (target / "documents/.deploy-manifest.json").read_text())
    assert manifest["pending"]["commit"] == head(root)
    assert not (target / "documents/documents/a.json").exists()

    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--root", str(root)],
        env={}, builders={"documents": (lambda r: None,)})
    assert code == 0, err
    assert (target / "documents/documents/a.json").read_bytes() == b"a"
    final = json.loads(
        (target / "documents/.deploy-manifest.json").read_text())
    assert "pending" not in final
    assert final["commit"] == head(root)


def test_failed_pending_manifest_write_stops_before_uploads_and_retries(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    zone = MemoryZone("documents")
    purger = FakePurger()
    plan = plan_for(root, "documents", zone)
    assert plan.refusals == []
    zone.events.clear()
    zone.fail_manifest_put_at(1)
    with pytest.raises(site_publish.PublishError) as exc:
        site_publish.publish(
            plan, {"documents": zone}, purger=purger, clock=fixed_clock,
            workers=1, base_url=BASE, emit=lambda m: None, warn=lambda m: None)
    assert deploy_site.MANIFEST_PATH in str(exc.value)
    assert zone.manifest is None
    assert zone.files == {}
    assert [e for e in zone.events if e[0] == "put"] == [
        ("put", deploy_site.MANIFEST_PATH)]
    assert purger.urls == []

    plan2 = plan_for(root, "documents", zone)
    assert plan2.refusals == []
    zone.events.clear()
    summary = site_publish.publish(
        plan2, {"documents": zone}, purger=purger, clock=fixed_clock,
        workers=1, base_url=BASE, emit=lambda m: None, warn=lambda m: None)
    assert zone.files["documents/a.json"] == b"a"
    assert "pending" not in manifest_obj(zone)
    assert manifest_obj(zone)["commit"] == head(root)
    assert summary.uploaded == 1


def test_failed_final_manifest_write_keeps_pending_and_retries(tmp_path):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    zone = MemoryZone("documents")
    purger = FakePurger()
    plan = plan_for(root, "documents", zone)
    assert plan.refusals == []
    zone.events.clear()
    zone.fail_manifest_put_at(2)
    with pytest.raises(site_publish.PublishError) as exc:
        site_publish.publish(
            plan, {"documents": zone}, purger=purger, clock=fixed_clock,
            workers=1, base_url=BASE, emit=lambda m: None, warn=lambda m: None)
    assert deploy_site.MANIFEST_PATH in str(exc.value)
    assert zone.files["documents/a.json"] == b"a"
    pending = manifest_obj(zone)["pending"]
    assert pending["commit"] == head(root)
    assert pending["paths"] == ["documents/a.json"]
    assert purger.urls == [f"{BASE}/documents/a.json"]

    plan2 = plan_for(root, "documents", zone)
    assert plan2.refusals == []
    zone.events.clear()
    purger.urls.clear()
    summary = site_publish.publish(
        plan2, {"documents": zone}, purger=purger, clock=fixed_clock,
        workers=1, base_url=BASE, emit=lambda m: None, warn=lambda m: None)
    final = manifest_obj(zone)
    assert "pending" not in final
    assert final["commit"] == head(root)
    assert summary.uploaded == 1


def test_sources_do_not_mention_github_ci_variables():
    root = Path(__file__).resolve().parent.parent
    for rel in [
        "scripts/deploy_site.py",
        "src/lib/site_publish.py",
        "src/lib/site_files.py",
        "src/lib/bunny_storage.py",
    ]:
        assert "GITHUB_" not in (root / rel).read_text(encoding="utf-8"), rel


@pytest.mark.parametrize("part, expected", [
    ("data", ["data"]),
    ("documents", ["documents"]),
    ("all", ["documents", "data"]),
])
def test_each_selected_part_runs_its_own_builder(tmp_path, part, expected):
    root = make_repo(tmp_path, {
        "public/index.html": "home",
        "public/documents/a.json": "a",
    })
    parts = deploy_site.selected_parts(part)
    calls = []

    def data_builder(r):
        calls.append(("data", r))

    def documents_builder(r):
        calls.append(("documents", r))

    zones = {p: FakeZone(fail_on_write=True) for p in parts}
    plan = deploy_site.plan_deployment(
        root, parts, zones,
        builders={"data": (data_builder,), "documents": (documents_builder,)},
        built_files=(),
    )
    assert [name for name, _ in calls] == expected
    assert all(r == root for _, r in calls)
    assert plan.refusals == []


@pytest.mark.parametrize("failing", ["foi", "motions", "documents"])
def test_either_builder_failure_exits_one_without_writing_any_zone(
        tmp_path, capsys, failing):
    from src.lib.document_bundles import DocumentBundleError

    files = documents_fixture()
    files.update({
        "public/documents/a.json": "a",
        "public/index.html": "home",
    })
    root = make_repo(tmp_path, files, ignore=BUILT_IGNORE)
    target = tmp_path / "target"
    calls = []

    def foi_builder(r):
        calls.append("foi")
        if failing == "foi":
            raise ValueError("FOI rows disagree")

    def motions_builder(r):
        calls.append("motions")
        if failing == "motions":
            raise ValueError("motions rows disagree")

    def documents_builder(r):
        calls.append("documents")
        if failing == "documents":
            raise DocumentBundleError("doc-a: built archive does not match index")

    code, out, err = run_main(
        capsys, ["all", "--target", f"local:{target}", "--root", str(root)],
        env={}, builders={"data": (foi_builder, motions_builder),
                          "documents": (documents_builder,)})
    assert code == 1
    assert calls
    assert err.startswith("error: ")
    assert "Traceback" not in err
    assert not target.exists()
    if failing == "foi":
        assert "FOI rows disagree" in err
    elif failing == "motions":
        assert "motions rows disagree" in err
    else:
        assert "doc-a: built archive does not match index" in err


def test_data_builders_run_in_order_and_default_mapping_has_foi_and_motions(
        tmp_path):
    root = make_repo(tmp_path, {"public/index.html": "home"})
    calls = []

    def foi_builder(r):
        calls.append(("foi", r))

    def motions_builder(r):
        calls.append(("motions", r))

    deploy_site.plan_deployment(
        root, ["data"], {"data": FakeZone(fail_on_write=True)},
        builders={"data": (foi_builder, motions_builder)}, built_files=())
    assert calls == [("foi", root), ("motions", root)]
    assert len(deploy_site.DEFAULT_BUILDERS["data"]) == 2
    assert len(deploy_site.DEFAULT_BUILDERS["documents"]) == 1


def test_broken_documents_index_reported_before_documents_builder_runs(
        tmp_path, capsys):
    root = make_repo(tmp_path, {"public/documents/index.json": "{not json"})
    target = tmp_path / "target"
    calls = []

    def documents_builder(r):
        calls.append(r)
        raise AssertionError("builder must not run for a broken index")

    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--root", str(root)],
        env={}, builders={"documents": (documents_builder,)})
    assert code == 1
    assert calls == []
    assert "public/documents/index.json" in err
    assert "Traceback" not in err
    assert not target.exists()


def test_real_document_builder_publishes_archive_and_second_dry_run_is_clean(
        tmp_path, capsys):
    from src.lib import document_bundles as db

    slug = "doc-a"
    meta = {
        "doc_slug": slug,
        "title": "Fixture document",
        "chapters": [{
            "slug": "ch1",
            "sections": [{
                "slug": "s1",
                "file": "sections/ch1/s1.html",
                "assets": ["p001-f01.webp"],
            }],
        }],
    }
    loose = {
        "meta.json": (json.dumps(meta, indent=2) + "\n").encode(),
        "toc.json": b'{"toc":true}\n',
        "llms.txt": b"# Fixture document\n",
        "full.html": b"<!DOCTYPE html><html><body>full</body></html>\n",
        "full.md": b"# Fixture document\n\nFull text.\n",
    }
    archive_only = {
        "style.css": b"h1 { color: red; }\n",
        "sections/ch1/s1.html": b"<p>one</p>\n",
        "assets/p001-f01.webp": b"RIFFwebp\n",
    }
    bundle = db.build_bundle_bytes(sorted({**loose, **archive_only}.items()))
    index = {
        "documents": [{
            "doc_slug": slug,
            "bundle": f"{slug}/bundle.tar.gz",
            "bundle_sha256": sha(bundle),
            "bundle_bytes": len(bundle),
        }],
        "failed": [],
    }
    files = {"public/documents/index.json": json.dumps(index) + "\n"}
    for rel, data in loose.items():
        files[f"public/documents/{slug}/{rel}"] = data
    for rel, data in archive_only.items():
        files[f"pipelines/document_pipeline/bundle_assets/{slug}/{rel}"] = data
    root = make_repo(
        tmp_path, files, ignore=f"public/documents/{slug}/bundle.tar.gz\n")
    archive_in_repo = root / "public/documents" / slug / "bundle.tar.gz"
    assert not archive_in_repo.exists()
    target = tmp_path / "target"

    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--root", str(root)],
        env={})
    assert code == 0, err
    assert archive_in_repo.read_bytes() == bundle
    published = target / "documents" / "documents" / slug / "bundle.tar.gz"
    assert published.read_bytes() == bundle

    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--dry-run",
                 "--root", str(root)], env={})
    assert code == 0, err
    assert "uploads: 0 files" in out
    assert "deletes: 0 files" in out
