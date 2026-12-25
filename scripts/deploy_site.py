#!/usr/bin/env python3
"""Publish the built public/ tree to storage zones.

Plans uploads and deletes, refuses unsafe runs, then publishes in ordered
batches with CDN purges. `--dry-run` prints the plan without writing.
"""
import argparse
import hashlib
import os
import subprocess
import sys
from pathlib import Path, PurePosixPath

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.lib import site_files  # noqa: E402
from src.lib.bunny_storage import BunnyCdn, BunnyStorage, StorageError  # noqa: E402
from src.lib.site_publish import (  # noqa: E402
    DeploymentPlan,
    LiveSite,
    LocalFile,
    MANIFEST_PATH,
    PartPlan,
    PublishError,
    UploadBatch,
    plural,
    publish,
    read_remote_state,
    site_base_url,
)

ALL_PARTS_ORDER = ("documents", "data")
BUNNY_ENV = {
    "data": ("BUNNY_DATA_STORAGE_ZONE", "BUNNY_DATA_STORAGE_KEY"),
    "documents": ("BUNNY_DOCUMENTS_STORAGE_ZONE", "BUNNY_DOCUMENTS_STORAGE_KEY"),
}


class DeployError(Exception):
    pass


class LocalZone:
    """Zone backed by a directory, for trials without an account."""

    def __init__(self, root):
        self.root = Path(root)

    def _path(self, path):
        p = PurePosixPath(path)
        if p.is_absolute() or ".." in p.parts:
            raise DeployError(f"unsafe path in local zone: {path}")
        return self.root / p

    def get(self, path):
        full = self._path(path)
        if not full.is_file():
            return None
        return full.read_bytes()

    def put(self, path, data, content_type="application/octet-stream"):
        full = self._path(path)
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(data)

    def delete(self, path):
        full = self._path(path)
        try:
            full.unlink()
        except FileNotFoundError:
            return
        return None

    def list_files(self, prefix=""):
        if not self.root.is_dir():
            return {}
        base = PurePosixPath(prefix.lstrip("/")) if prefix else PurePosixPath()
        root = self.root if str(base) == "." else self.root / base
        if not root.is_dir():
            return {}
        out = {}
        for p in sorted(root.rglob("*")):
            if p.is_file():
                out[p.relative_to(self.root).as_posix()] = _hash_file(p)[0]
        return out


def _git(root, *args):
    try:
        return subprocess.run(
            ["git", *args], cwd=root, capture_output=True, check=False)
    except OSError as exc:
        raise DeployError(f"git failed in {root}: {exc}") from None


def _head(root):
    proc = _git(root, "rev-parse", "--verify", "HEAD")
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise DeployError(f"cannot read HEAD in {root}: {detail}")
    return proc.stdout.decode().strip()


def _changed_public_paths(root):
    proc = _git(root, "status", "--porcelain", "-z", "--", "public")
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise DeployError(f"git status failed in {root}: {detail}")
    tokens = proc.stdout.split(b"\0")
    paths = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        i += 1
        if not token:
            continue
        if len(token) < 4 or token[2:3] != b" ":
            raise DeployError(f"unexpected git status entry: {os.fsdecode(token)!r}")
        status = token[:2]
        paths.append(os.fsdecode(token[3:]))
        if b"R" in status or b"C" in status:
            if i < len(tokens) and tokens[i]:
                paths.append(os.fsdecode(tokens[i]))
            i += 1
    return sorted(set(paths))


def _check_commit(root, head_sha, commit, label):
    if not commit or commit.startswith("-"):
        return f"commit {commit} is not in this clone; fetch full history"
    proc = _git(root, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}")
    if proc.returncode != 0:
        return f"commit {commit} is not in this clone; fetch full history"
    resolved = proc.stdout.decode().strip()
    anc = _git(root, "merge-base", "--is-ancestor", resolved, head_sha)
    if anc.returncode == 0:
        return None
    if anc.returncode == 1:
        return f"HEAD {head_sha} does not descend from {label} {commit}"
    detail = anc.stderr.decode("utf-8", "replace").strip()
    raise DeployError(f"git merge-base failed in {root}: {detail}")


def _hash_file(path):
    digest = hashlib.sha256()
    size = 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _load_local_files(root, parts, built_files):
    listing = site_files.list_site_files(root, built_files=built_files)
    local_by_part = {part: [] for part in parts}
    excluded_by_part = {part: [] for part in parts}
    unknown = []
    lfs = []
    for site in listing.files:
        part = site_files.part_of(site)
        if part not in local_by_part:
            continue
        full = root / "public" / site
        try:
            ctype = site_files.content_type(site)
        except site_files.SiteFilesError:
            ctype = None
            unknown.append(site)
        try:
            is_lfs = site_files.is_lfs_pointer(full)
            digest, size = _hash_file(full)
        except OSError as exc:
            raise DeployError(f"cannot read public/{site}: {exc}") from None
        if is_lfs:
            lfs.append(site)
        local_by_part[part].append(LocalFile(site, digest, ctype, size))
    for site in listing.excluded:
        part = site_files.part_of(site)
        if part in excluded_by_part:
            excluded_by_part[part].append(site)
    for part in parts:
        local_by_part[part].sort(key=lambda f: f.path)
        excluded_by_part[part].sort()
    refusals = []
    if unknown:
        refusals.append("unknown content type: " + ", ".join(sorted(unknown)))
    if lfs:
        refusals.append("Git LFS pointer: " + ", ".join(sorted(lfs)))
    return local_by_part, excluded_by_part, listing.missing, refusals


def is_index_file(site_path):
    name = PurePosixPath(site_path).name
    if name in {"llms.txt", "README.md", "meta.json", "toc.json"}:
        return True
    if PurePosixPath(name).stem in {"index", "manifest"}:
        return True
    if site_path.startswith("catalog/"):
        return True
    if "/" not in site_path:
        if name in {"status.json", "get-the-data.html", "quickstart.html"}:
            return True
        if name.endswith(".md"):
            return True
    return False


def _folder_depth(site_path):
    parent = PurePosixPath(site_path).parent
    return 0 if str(parent) == "." else len(parent.parts)


def ordered_batches(files):
    files = sorted(files, key=lambda f: f.path)
    batches = []
    plain = [f for f in files if not is_index_file(f.path)]
    if plain:
        batches.append(UploadBatch(False, None, tuple(plain)))
    by_depth = {}
    for f in files:
        if is_index_file(f.path):
            by_depth.setdefault(_folder_depth(f.path), []).append(f)
    for depth in sorted(by_depth, reverse=True):
        group = sorted(by_depth[depth], key=lambda f: (f.path == "llms.txt", f.path))
        batches.append(UploadBatch(True, depth, tuple(group)))
    return batches


def _mass_delete_refusal(part, delete_count, remote_count):
    if delete_count and delete_count * 10 > remote_count:
        return (f"mass delete in {part}: {delete_count} deletions of "
                f"{remote_count} files in the zone (more than 10%)")
    return None


def _default_foi_builder(root):
    from scripts import build_foi_combined
    return build_foi_combined.build(root)


def _default_motions_builder(root):
    from scripts import build_motions_combined
    return build_motions_combined.build(root)


def _default_documents_builder(root):
    from src.lib import document_bundles
    return document_bundles.build(root)


# One mapping from site part to every builder that must run for it.
DEFAULT_BUILDERS = {
    "documents": (_default_documents_builder,),
    "data": (_default_foi_builder, _default_motions_builder),
}


def _run_builder(part, builder, root):
    try:
        builder(root)
    except (DeployError, site_files.SiteFilesError):
        raise
    except Exception as exc:
        raise DeployError(f"{part} build failed: {exc}") from None


def plan_deployment(
    root,
    parts,
    zones,
    *,
    builders=None,
    built_files=None,
    allow_uncommitted=False,
    allow_older_commit=False,
    allow_mass_delete=False,
):
    """Plan uploads and deletes for the selected parts without writing."""
    root = Path(root)
    parts = list(parts)
    for part in parts:
        if part not in ALL_PARTS_ORDER:
            raise DeployError(f"unknown part {part!r}")
        if part not in zones:
            raise DeployError(f"no zone for part {part}")
    if built_files is None:
        built_files = site_files.built_files_for(root, parts)

    builders = DEFAULT_BUILDERS if builders is None else builders
    for part in ALL_PARTS_ORDER:
        if part not in parts:
            continue
        for builder in builders.get(part, ()):
            _run_builder(part, builder, root)

    refusals = []
    changed = _changed_public_paths(root)
    if changed and not allow_uncommitted:
        refusals.append(
            "uncommitted or untracked changes under public/: " + ", ".join(changed))
    head_sha = _head(root)
    local_by_part, excluded_by_part, missing, local_refusals = _load_local_files(
        root, parts, built_files)
    if missing and not allow_uncommitted:
        refusals.append(
            "tracked files missing from disk under public/: "
            + ", ".join(f"public/{site}" for site in missing))
    refusals.extend(local_refusals)

    part_plans = []
    for part in parts:
        zone = zones[part]
        remote, remote_error = read_remote_state(zone, part)
        local_files = local_by_part[part]
        excluded = excluded_by_part[part]
        if not local_files:
            public_dir = root / "public"
            if not public_dir.is_dir():
                refusals.append(
                    f"no local files for part {part}: {public_dir} does not exist")
            else:
                refusals.append(
                    f"no local files for part {part}: no files found under {public_dir}")
        if remote is None:
            refusals.append(remote_error)
            part_plans.append(PartPlan(
                part=part, local_files=local_files, remote=None,
                uploads=[], deletes=[], batches=[], excluded=excluded,
                upload_bytes=0, remote_count=0, notices=[],
                remote_error=remote_error))
            continue
        for path in sorted(p for p in remote.files if site_files.part_of(p) != part):
            refusals.append(
                f"wrong zone: remote path {path} does not belong to part {part}")
        if remote.commit is not None and not allow_older_commit:
            message = _check_commit(root, head_sha, remote.commit, "recorded commit")
            if message:
                refusals.append(message)
        if (remote.pending_commit is not None
                and remote.pending_commit != remote.commit
                and not allow_older_commit):
            message = _check_commit(
                root, head_sha, remote.pending_commit, "pending commit")
            if message:
                refusals.append(message)
        local_paths = {f.path for f in local_files}
        uploads = []
        for f in local_files:
            r = remote.files.get(f.path)
            if (r is None or r.sha256 is None or r.content_type is None
                    or f.content_type is None
                    or f.sha256 != r.sha256 or f.content_type != r.content_type):
                uploads.append(f)
        batches = ordered_batches(uploads)
        flat_uploads = [f for b in batches for f in b.files]
        deletes = sorted(path for path in remote.files if path not in local_paths)
        remote_count = len(remote.files)
        if not allow_mass_delete:
            message = _mass_delete_refusal(part, len(deletes), remote_count)
            if message:
                refusals.append(message)
        part_plans.append(PartPlan(
            part=part, local_files=local_files, remote=remote,
            uploads=flat_uploads, deletes=deletes, batches=batches,
            excluded=excluded,
            upload_bytes=sum(f.size for f in flat_uploads),
            remote_count=remote_count, notices=list(remote.notices),
            remote_error=None))
    return DeploymentPlan(root=root, parts=part_plans, refusals=refusals,
                          head=head_sha, uncommitted=bool(changed))


def selected_parts(choice):
    if choice == "all":
        return list(ALL_PARTS_ORDER)
    if choice in ALL_PARTS_ORDER:
        return [choice]
    raise DeployError(f"unknown part selection {choice!r}")


def make_zones(target, parts, env, opener=None):
    if target.startswith("local:"):
        spec = target[len("local:"):]
        if not spec:
            raise DeployError("local target needs a directory: local:<dir>")
        base = Path(spec)
        return {part: LocalZone(base / part) for part in parts}
    if target == "bunny":
        missing = [
            name for part in parts for name in BUNNY_ENV[part] if not env.get(name)]
        if missing:
            raise DeployError(
                "missing environment variables for bunny target: " + ", ".join(missing))
        return {
            part: BunnyStorage(
                env[BUNNY_ENV[part][0]], env[BUNNY_ENV[part][1]], opener=opener)
            for part in parts
        }
    raise DeployError(f"unknown target {target!r} (use bunny or local:<dir>)")


def format_plan(plan, details=True):
    lines = []
    for part in plan.parts:
        lines.append(f"{part.part}:")
        for notice in part.notices:
            lines.append(f"  notice: {notice}")
        if part.remote_error is not None:
            lines.append(f"  no plan: {part.remote_error}")
        else:
            lines.append(
                f"  uploads: {plural(len(part.uploads), 'file')}, "
                f"{part.upload_bytes} bytes")
            if details:
                for f in part.uploads:
                    lines.append(f"    + {f.path}")
            lines.append(f"  deletes: {plural(len(part.deletes), 'file')}")
            if details:
                for path in part.deletes:
                    lines.append(f"    - {path}")
        lines.append(f"  excluded: {plural(len(part.excluded), 'file')}")
        if details:
            for path in part.excluded:
                lines.append(f"    - {path}")
    return "\n".join(lines)


def main(argv=None, *, env=None, builders=None,
         opener=None, clock=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("part", choices=["data", "documents", "all"])
    ap.add_argument("--target", required=True, help="bunny | local:<dir>")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--allow-uncommitted", action="store_true")
    ap.add_argument("--allow-older-commit", action="store_true")
    ap.add_argument("--allow-mass-delete", action="store_true")
    ap.add_argument("--workers", type=int, default=8,
                    help="upload threads per batch (default: 8)")
    ap.add_argument("--root", default=str(REPO), help="repo root (default: this checkout)")
    args = ap.parse_args(argv)
    env = os.environ if env is None else env
    purger = None
    live = None
    base_url = None
    try:
        parts = selected_parts(args.part)
        if args.workers < 1:
            raise DeployError("--workers must be at least 1")
        if args.target == "bunny":
            missing = [
                name for part in parts for name in BUNNY_ENV[part] if not env.get(name)]
            if not args.dry_run and not env.get("BUNNY_PURGE_KEY"):
                missing.append("BUNNY_PURGE_KEY")
            if missing:
                raise DeployError(
                    "missing environment variables for bunny target: " + ", ".join(missing))
            if not args.dry_run:
                base_url = site_base_url(env)
                purger = BunnyCdn(env["BUNNY_PURGE_KEY"], opener=opener)
                live = LiveSite(opener=opener)
        zones = make_zones(args.target, parts, env, opener)
        plan = plan_deployment(
            Path(args.root), parts, zones,
            builders=builders,
            allow_uncommitted=args.allow_uncommitted,
            allow_older_commit=args.allow_older_commit,
            allow_mass_delete=args.allow_mass_delete,
        )
    except KeyboardInterrupt:
        print("publish interrupted; run the command again to repair the site",
              file=sys.stderr)
        return 130
    except (DeployError, site_files.SiteFilesError, StorageError, PublishError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if plan.refusals:
        print(format_plan(plan, details=args.dry_run))
        print("error: deployment refused:", file=sys.stderr)
        for message in plan.refusals:
            print(f"  - {message}", file=sys.stderr)
        return 1
    if args.dry_run:
        print(format_plan(plan))
        return 0
    try:
        publish(
            plan, zones, purger=purger, clock=clock, workers=args.workers,
            base_url=base_url, emit=print, live=live)
    except KeyboardInterrupt:
        print("publish interrupted; run the command again to repair the site",
              file=sys.stderr)
        return 130
    except (PublishError, DeployError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
