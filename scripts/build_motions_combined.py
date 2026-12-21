#!/usr/bin/env python3
"""Build the combined motions CSV and JSON-LD from the committed per-council CSVs.

Writes the same bytes to the current version folder and to public/latest/motions/:
  <OUTPUT_DIR>/motions.csv
  <OUTPUT_DIR>/motions.jsonld
  public/latest/motions/motions.csv
  public/latest/motions/motions.jsonld

Needs no network. Run it after changing per-council files by hand:
  uv run python scripts/build_motions_combined.py
Never touches any catalog .ttl (dct:modified is stamped by transform_motions).
"""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import stat
import sys
import tempfile
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts import transform_motions as tm  # noqa: E402
from src.lib.body_refs import BASE_URI  # noqa: E402
from src.lib.dataset_publish import render_csv, render_jsonld  # noqa: E402
from src.lib.site_files import is_lfs_pointer  # noqa: E402

CSV_NAME = "motions.csv"
JSONLD_NAME = "motions.jsonld"
MANIFEST_NAME = tm.MANIFEST_NAME
OPTIONAL_FIELDS = frozenset({
    "municipal_district", "committee", "proposer",
    "proposer_councillor_id", "seconder", "seconder_councillor_id",
})
REQUIRED_FIELDS = tuple(
    field for field in tm.CSV_FIELDNAMES if field not in OPTIONAL_FIELDS)
_INTEGER_RE = re.compile(r"(0|[1-9][0-9]*)")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_TEMP_PREFIX = "tmp-motions-"
_TEMP_SUFFIX = ".tmp"


class MotionsBuildError(ValueError):
    """The combined motions files cannot be built safely from the current tree."""


def _read_manifest(manifest_path):
    if not manifest_path.is_file():
        raise MotionsBuildError(f"missing manifest: {manifest_path}")
    try:
        if is_lfs_pointer(manifest_path):
            raise MotionsBuildError(
                f"Git LFS pointer file: {manifest_path}; run `git lfs pull`")
        raw = manifest_path.read_bytes()
    except OSError as exc:
        raise MotionsBuildError(f"cannot read {manifest_path}: {exc}") from exc
    try:
        manifest = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MotionsBuildError(f"invalid JSON in {manifest_path}: {exc}") from exc
    if not isinstance(manifest, dict):
        raise MotionsBuildError(f"{manifest_path}: expected a JSON object")
    files = manifest.get("files")
    if not isinstance(files, list):
        raise MotionsBuildError(f"{manifest_path}: files is missing or not a list")
    total = manifest.get("total_motions")
    if not isinstance(total, int) or isinstance(total, bool) or total < 0:
        raise MotionsBuildError(
            f"{manifest_path}: total_motions is not a non-negative integer")
    bodies = {}
    for entry in files:
        if not isinstance(entry, dict):
            raise MotionsBuildError(
                f"{manifest_path}: files entry is not an object")
        if entry.get("kind") != "body":
            continue
        rel = entry.get("path")
        if (not isinstance(rel, str) or not rel.startswith("bodies/")
                or not rel.endswith(".csv")
                or "/" in rel[len("bodies/"):]):
            raise MotionsBuildError(
                f"{manifest_path}: invalid body path {rel!r}")
        if rel in bodies:
            raise MotionsBuildError(
                f"{manifest_path}: duplicate body entry {rel!r}")
        sha = entry.get("sha256")
        if not isinstance(sha, str) or not sha:
            raise MotionsBuildError(f"{manifest_path}: {rel} has no sha256")
        row_count = entry.get("row_count")
        if (not isinstance(row_count, int) or isinstance(row_count, bool)
                or row_count < 0):
            raise MotionsBuildError(
                f"{manifest_path}: {rel} has invalid row_count")
        bodies[rel] = entry
    return bodies, total


def _parse_csv(path, data):
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MotionsBuildError(f"{path}: not valid UTF-8: {exc}") from exc
    old_limit = csv.field_size_limit()
    try:
        csv.field_size_limit(max(old_limit, len(text) + 1))
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise MotionsBuildError(f"{path}: empty CSV file") from exc
        except csv.Error as exc:
            raise MotionsBuildError(
                f"{path}:1: CSV error: {exc}") from exc
        if header != tm.CSV_FIELDNAMES:
            raise MotionsBuildError(
                f"{path}: CSV header {header!r} does not match CSV_FIELDNAMES")
        rows = []
        line_no = 1
        while True:
            line_no += 1
            try:
                fields = next(reader)
            except StopIteration:
                break
            except csv.Error as exc:
                raise MotionsBuildError(
                    f"{path}:{line_no}: CSV error: {exc}") from exc
            if len(fields) != len(header):
                raise MotionsBuildError(
                    f"{path}:{line_no}: expected {len(header)} fields, "
                    f"found {len(fields)}")
            rows.append((line_no, dict(zip(header, fields))))
        return rows
    finally:
        csv.field_size_limit(old_limit)


def _validate_row(path, line_no, row, slug, seen_ids):
    label = row.get("motion_id") or row.get("id") or f"line {line_no}"
    for field in REQUIRED_FIELDS:
        if row[field] == "":
            raise MotionsBuildError(
                f"{path}:{line_no}: motion {label}: required field "
                f"{field!r} is empty")
    body_slug = row["public_body"].rsplit("/", 1)[-1]
    if body_slug != slug:
        raise MotionsBuildError(
            f"{path}:{line_no}: motion {label}: public_body slug "
            f"{body_slug!r} does not match file name {slug!r}")
    if not _INTEGER_RE.fullmatch(row["public_body_id"]):
        raise MotionsBuildError(
            f"{path}:{line_no}: motion {label}: public_body_id "
            f"{row['public_body_id']!r} is not a plain integer")
    meeting_date = row["meeting_date"]
    if not _DATE_RE.fullmatch(meeting_date):
        raise MotionsBuildError(
            f"{path}:{line_no}: motion {label}: meeting_date "
            f"{meeting_date!r} is not YYYY-MM-DD")
    try:
        date.fromisoformat(meeting_date)
    except ValueError as exc:
        raise MotionsBuildError(
            f"{path}:{line_no}: motion {label}: invalid meeting_date "
            f"{meeting_date!r}: {exc}") from exc
    expected_id = f"{BASE_URI}/motion/{row['motion_id']}"
    if row["id"] != expected_id:
        raise MotionsBuildError(
            f"{path}:{line_no}: motion {label}: id {row['id']!r} is not "
            f"{expected_id!r}")
    if row["id"] in seen_ids:
        first_path, first_line = seen_ids[row["id"]]
        raise MotionsBuildError(
            f"{path}:{line_no}: duplicate id {row['id']!r} "
            f"(first seen at {first_path}:{first_line})")
    seen_ids[row["id"]] = (path, line_no)


def _load_rows(latest):
    manifest_path = latest / MANIFEST_NAME
    body_entries, total_motions = _read_manifest(manifest_path)
    bodies_dir = latest / "bodies"
    if not bodies_dir.is_dir():
        raise MotionsBuildError(f"missing bodies directory: {bodies_dir}")
    try:
        actual = set()
        for path in bodies_dir.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(bodies_dir)
            if any(part.startswith(".") for part in rel.parts):
                continue
            actual.add(f"bodies/{rel.as_posix()}")
    except OSError as exc:
        raise MotionsBuildError(f"cannot list {bodies_dir}: {exc}") from exc
    expected = set(body_entries)
    missing = sorted(expected - actual)
    if missing:
        raise MotionsBuildError(
            f"missing per-council file: {latest / missing[0]}")
    extra = sorted(actual - expected)
    if extra:
        raise MotionsBuildError(
            f"unexpected file in bodies/: {latest / extra[0]}")

    rows = []
    seen_ids = {}
    for rel in sorted(expected):
        path = latest / rel
        entry = body_entries[rel]
        try:
            if is_lfs_pointer(path):
                raise MotionsBuildError(
                    f"Git LFS pointer file: {path}; run `git lfs pull`")
            data = path.read_bytes()
        except OSError as exc:
            raise MotionsBuildError(f"cannot read {path}: {exc}") from exc
        digest = hashlib.sha256(data).hexdigest()
        if digest != entry["sha256"]:
            raise MotionsBuildError(
                f"{path}: sha256 {digest} does not match manifest "
                f"{entry['sha256']}")
        parsed = _parse_csv(path, data)
        if len(parsed) != entry["row_count"]:
            raise MotionsBuildError(
                f"{path}: row count {len(parsed)} does not match manifest "
                f"{entry['row_count']}")
        slug = Path(rel).stem
        for line_no, row in parsed:
            _validate_row(path, line_no, row, slug, seen_ids)
            rows.append(row)
    if len(rows) != total_motions:
        raise MotionsBuildError(
            f"{manifest_path}: total_motions {total_motions} does not match "
            f"{len(rows)} rows in bodies/")
    rows.sort(key=lambda r: (r["public_body"], r["meeting_date"], r["motion_id"]))
    return rows, len(body_entries)


def _stage_file(target, data, pending):
    try:
        existing = target.lstat()
    except FileNotFoundError:
        existing = None
    except OSError as exc:
        raise MotionsBuildError(f"cannot stat {target}: {exc}") from exc
    if existing is not None:
        if not stat.S_ISREG(existing.st_mode):
            raise MotionsBuildError(
                f"{target}: exists and is not a regular file")
        if existing.st_size == len(data):
            try:
                same = target.read_bytes() == data
            except OSError as exc:
                raise MotionsBuildError(f"cannot read {target}: {exc}") from exc
            if same:
                if stat.S_IMODE(existing.st_mode) != 0o644:
                    try:
                        os.chmod(target, 0o644)
                    except OSError as exc:
                        raise MotionsBuildError(
                            f"cannot chmod {target}: {exc}") from exc
                return False
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=_TEMP_PREFIX, suffix=_TEMP_SUFFIX, dir=target.parent)
    except OSError as exc:
        raise MotionsBuildError(
            f"cannot create temporary file for {target}: {exc}") from exc
    tmp_path = Path(tmp_name)
    pending.append((tmp_path, target))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.chmod(tmp_path, 0o644)
    except OSError as exc:
        raise MotionsBuildError(
            f"cannot write temporary file for {target}: {exc}") from exc
    return True


def build(root, output_dir=None, latest_dir=None):
    """Build the combined CSVs and JSON-LD under `root`.

    Returns {"total_motions", "total_bodies", "written"}. All source files are
    checked and all output bytes are built before any file is replaced. Files
    that already match are left untouched.
    """
    root = Path(root)
    out_dir = root / (tm.OUTPUT_DIR if output_dir is None else output_dir)
    latest_dir = root / (tm.LATEST_DIR if latest_dir is None else latest_dir)
    rows, total_bodies = _load_rows(latest_dir)
    records = [tm.record_from_csv_row(row) for row in rows]
    jsonld_data = tm.transform_to_jsonld(records)
    csv_bytes = render_csv(tm.CSV_FIELDNAMES, rows)
    jsonld_bytes = render_jsonld(jsonld_data)
    if len(jsonld_data["@graph"]) != len(rows):
        raise MotionsBuildError("JSON-LD and CSV row counts disagree")

    targets = [
        (out_dir / CSV_NAME, csv_bytes),
        (out_dir / JSONLD_NAME, jsonld_bytes),
        (latest_dir / CSV_NAME, csv_bytes),
        (latest_dir / JSONLD_NAME, jsonld_bytes),
    ]
    pending = []
    written = 0
    try:
        for target, data in targets:
            if _stage_file(target, data, pending):
                written += 1
        for tmp_path, target in pending:
            try:
                os.replace(tmp_path, target)
            except OSError as exc:
                raise MotionsBuildError(
                    f"cannot replace {target} with {tmp_path}: {exc}") from exc
    except BaseException:
        for tmp_path, _target in pending:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise
    return {
        "total_motions": len(rows),
        "total_bodies": total_bodies,
        "written": written,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--root", default=str(REPO), help="repo root (default: this checkout)")
    args = ap.parse_args(argv)
    try:
        summary = build(Path(args.root))
    except MotionsBuildError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(
        f"Built {summary['total_motions']} motions from "
        f"{summary['total_bodies']} bodies")
    return 0


if __name__ == "__main__":
    sys.exit(main())
