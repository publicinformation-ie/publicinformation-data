import hashlib
import io
import json
import subprocess
import urllib.error
from email.message import Message
from pathlib import Path

import pytest

from scripts import deploy_site
from src.lib import site_files

LFS_POINTER = b"version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 3\n"
BUILT_IGNORE = "\n".join(site_files.BUILT_FILES) + "\n"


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


def write_built(root):
    for rel in site_files.BUILT_FILES:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{}\n" if rel.endswith(".json") else "x\n", encoding="utf-8")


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
        root, ["data"], {"data": zone}, builder=write_built, built_files=())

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


def test_empty_local_part_cli_exits_one(tmp_path, capsys):
    root = make_repo(tmp_path, {"public/index.html": "home"})
    target = tmp_path / "target"
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--dry-run",
                 "--allow-uncommitted", "--allow-older-commit",
                 "--allow-mass-delete", "--root", str(root)])
    assert code == 1
    assert "no local files for part documents" in err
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
    root = make_repo(tmp_path, {"public/documents/a.json": "hello"})
    write(root, "public/documents/.DS_Store", "junk")
    target = tmp_path / "target"
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--dry-run", "--root", str(root)])
    assert code == 0, err
    assert not target.exists()
    assert "documents:" in out
    assert "+ documents/a.json" in out
    assert "uploads: 1 file, 5 bytes" in out
    assert "deletes: 0 files" in out
    assert "documents/.DS_Store" in out


def test_dry_run_local_target_reads_documents_subzone_and_prints_pending_notice(tmp_path, capsys):
    root = make_repo(tmp_path, {
        "public/documents/a.json": "a",
        "public/documents/b.json": "b",
    })
    files = entries_for(root, ["documents/a.json", "documents/b.json"])
    manifest = manifest_for(
        "documents", head(root), files,
        pending={"commit": head(root), "paths": ["documents/a.json"]})
    target = tmp_path / "target"
    write(target, "documents/.deploy-manifest.json", manifest)
    write(target, "data/.deploy-manifest.json", b"not json")
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--dry-run", "--root", str(root)])
    assert code == 0, err
    assert head(root) in out and "1 path" in out
    assert "+ documents/a.json" in out
    assert "+ documents/b.json" not in out


def test_dry_run_refused_prints_plan_and_refusals(tmp_path, capsys):
    root = make_repo(tmp_path, {
        "public/documents/a.json": "a",
        "public/documents/weird.bin": b"\x00",
    })
    write(root, "public/documents/a.json", "changed")
    target = tmp_path / "target"
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--dry-run", "--root", str(root)])
    assert code == 1
    assert not target.exists()
    assert "+ documents/a.json" in out
    assert "public/documents/a.json" in err
    assert "documents/weird.bin" in err
    assert "content type" in err


def test_without_dry_run_refusal_prints_counts_and_no_file_lines(tmp_path, capsys):
    root = make_repo(tmp_path, {
        "public/documents/a.json": "a",
        "public/documents/b.json": "b",
    })
    target = tmp_path / "target"
    missing = "a" * 40
    write(target, "documents/.deploy-manifest.json",
          manifest_for("documents", missing))
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--root", str(root)])
    assert code == 1
    assert "uploads: 2 files" in out
    assert "deletes: 0 files" in out
    assert "documents/a.json" not in out
    assert "+ " not in out
    assert missing in err and "fetch full history" in err


def test_malformed_manifest_still_prints_excluded_files(tmp_path, capsys):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    write(root, "public/documents/.DS_Store", "junk")
    target = tmp_path / "target"
    write(target, "documents/.deploy-manifest.json", b"not json")
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--dry-run",
                 "--root", str(root)])
    assert code == 1
    assert "no plan:" in out
    assert "excluded: 1 file" in out
    assert "documents/.DS_Store" in out


def test_without_dry_run_exits_not_implemented_and_writes_nothing(tmp_path, capsys):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    target = tmp_path / "target"
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--root", str(root)])
    assert code == 1
    assert "publishing is not implemented yet" in out + err
    assert not target.exists()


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
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    assert not (root / site_files.BUILT_FILES[0]).exists()
    target = tmp_path / "target"
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{target}", "--dry-run", "--root", str(root)],
        env={})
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
        env=env, opener=opener)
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
        env={}, opener=opener, builder=builder)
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
    root = make_repo(tmp_path, {
        "public/index.html": "home",
        "public/documents/doc.json": "doc",
    }, ignore=BUILT_IGNORE)
    target = tmp_path / "target"
    calls = []

    def dirty_builder(r):
        calls.append(r)
        write_built(r)
        write(r, "public/extra.txt", "from build")

    code, out, err = run_main(
        capsys, ["data", "--target", f"local:{target}", "--dry-run", "--root", str(root)],
        builder=dirty_builder)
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
        builder=clean_builder)
    assert code == 0, err
    assert calls == [root]
    assert "+ foi-disclosures.json" in out
    assert "+ index.html" in out

    def no_build(r):
        raise AssertionError("builder called for documents-only")

    doc_target = tmp_path / "doc-target"
    code, out, err = run_main(
        capsys, ["documents", "--target", f"local:{doc_target}", "--dry-run", "--root", str(root)],
        builder=no_build)
    assert code == 0, err


def test_missing_built_file_after_build_is_reported(tmp_path, capsys):
    root = make_repo(tmp_path, {"public/index.html": "home"}, ignore=BUILT_IGNORE)
    target = tmp_path / "target"
    code, out, err = run_main(
        capsys, ["data", "--target", f"local:{target}", "--dry-run", "--root", str(root)],
        builder=lambda r: None)
    assert code == 1
    assert "build_foi_combined.py" in err
    assert "public/foi-disclosures.json" in err


def test_all_orders_documents_before_data(tmp_path, capsys):
    root = make_repo(tmp_path, {
        "public/documents/a.json": "a",
        "public/index.html": "home",
    }, ignore=BUILT_IGNORE)
    target = tmp_path / "target"
    code, out, err = run_main(
        capsys, ["all", "--target", f"local:{target}", "--dry-run", "--root", str(root)],
        builder=write_built)
    assert code == 0, err
    assert out.index("documents:") < out.index("data:")


def test_bunny_key_absent_from_output(tmp_path, capsys):
    root = make_repo(tmp_path, {"public/documents/a.json": "a"})
    key = "super-secret-key-value"
    calls = []
    env = {
        "BUNNY_DOCUMENTS_STORAGE_ZONE": "docs-zone",
        "BUNNY_DOCUMENTS_STORAGE_KEY": key,
    }
    code, out, err = run_main(
        capsys, ["documents", "--target", "bunny", "--dry-run", "--root", str(root)],
        env=env, opener=opener_manifest_absent(calls))
    assert code == 0, err
    assert key not in out + err

    write(root, "public/documents/a.json", "changed")
    calls = []
    code, out, err = run_main(
        capsys, ["documents", "--target", "bunny", "--dry-run", "--root", str(root)],
        env=env, opener=opener_manifest_absent(calls))
    assert code == 1
    assert key not in out + err
