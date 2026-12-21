"""Dataset mapping for public/status.json: which files and pipelines make up
each published dataset, plus record stats read from the published files.

Mapping lives in scripts/status_datasets.yml. Globs are relative to public/.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.lib import site_files  # noqa: E402
from src.lib.motions_sources import MotionsSourcesError, body_csv_files  # noqa: E402


@dataclass(frozen=True)
class Measure:
    """How one coverage number is obtained: a named counter, a declared zero, or null with a reason."""
    counter: str | None = None
    unit: str | None = None
    zero_reason: str | None = None
    null_reason: str | None = None


@dataclass(frozen=True)
class CoverageSpec:
    unit: str
    denominator: Measure | None  # None: no defensible denominator, see null_reason
    denominator_source: str | None
    covered: Measure | None
    null_reason: str | None
    held: Measure
    withheld: Measure


@dataclass(frozen=True)
class DatasetSpec:
    id: str
    title: str
    page_url: str | None
    pipelines: list[str]
    files: list[str]
    records: str | None
    date_field: str | None
    body_field: str | None
    as_of_step: str | None = None  # step whose completion is data_as_of; default: last regular step
    coverage: CoverageSpec | None = None
    known_limitations: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class RecordStats:
    record_count: int | None
    newest_record_date: str | None
    body_count: int | None


def _measure(raw: object, where: str, *, allow_zero: bool = True) -> Measure:
    if not isinstance(raw, dict):
        raise ValueError(f"{where} must be a mapping with exactly one of counter, zero_reason, null_reason")
    given = [k for k in ("counter", "zero_reason", "null_reason") if raw.get(k)]
    if len(given) != 1:
        raise ValueError(f"{where} needs exactly one of counter, zero_reason, null_reason (got {given or 'none'})")
    if raw.get("zero_reason") and not allow_zero:
        raise ValueError(f"{where} cannot be a declared zero")
    return Measure(raw.get("counter"), raw.get("unit"), raw.get("zero_reason"), raw.get("null_reason"))


def _coverage(entry: dict, path: Path) -> CoverageSpec:
    where = f"{path.name}: dataset '{entry['id']}' coverage"
    raw = entry.get("coverage")
    if not isinstance(raw, dict) or not raw.get("unit"):
        raise ValueError(f"{where} is required and needs a 'unit'")
    den, null_reason = raw.get("denominator"), raw.get("null_reason")
    if bool(den) == bool(null_reason):
        raise ValueError(f"{where} needs either a denominator or a null_reason, not both and not neither")
    if den and (not isinstance(den, dict) or not den.get("counter") or not den.get("source") or not raw.get("covered")):
        raise ValueError(f"{where}: a denominator needs counter, source and a covered counter")
    if null_reason and raw.get("covered"):
        raise ValueError(f"{where}: covered needs a denominator")
    return CoverageSpec(
        unit=raw["unit"],
        denominator=Measure(counter=den["counter"]) if den else None,
        denominator_source=den["source"] if den else None,
        covered=_measure(raw["covered"], f"{where} covered", allow_zero=False) if den else None,
        null_reason=null_reason,
        held=_measure(raw.get("held"), f"{where} held"),
        withheld=_measure(raw.get("withheld"), f"{where} withheld"),
    )


def _limitations(entry: dict, path: Path) -> tuple[tuple[str, str], ...]:
    raw = entry.get("known_limitations")
    if not isinstance(raw, list):
        raise ValueError(f"{path.name}: dataset '{entry['id']}' needs a known_limitations list (it may be empty)")
    out = []
    for item in raw:
        if not isinstance(item, dict) or not item.get("title") or not item.get("url"):
            raise ValueError(f"{path.name}: dataset '{entry['id']}' known_limitations entries need title and url")
        out.append((item["title"], item["url"]))
    return tuple(out)


def load_specs(path: Path) -> list[DatasetSpec]:
    raw = yaml.safe_load(path.read_text()) or {}
    entries = raw.get("datasets") if isinstance(raw, dict) else raw
    specs: list[DatasetSpec] = []
    seen: set[str] = set()
    for entry in entries or []:
        for key in ("id", "title", "files"):
            if not entry.get(key):
                raise ValueError(f"{path.name}: dataset entry missing '{key}': {entry}")
        if entry["id"] in seen:
            raise ValueError(f"{path.name}: duplicate dataset id '{entry['id']}'")
        seen.add(entry["id"])
        specs.append(
            DatasetSpec(
                id=entry["id"],
                title=entry["title"],
                page_url=entry.get("page_url"),
                pipelines=list(entry.get("pipelines") or []),
                files=list(entry["files"]),
                records=entry.get("records"),
                date_field=entry.get("date_field"),
                body_field=entry.get("body_field"),
                as_of_step=entry.get("as_of_step"),
                coverage=_coverage(entry, path),
                known_limitations=_limitations(entry, path),
            )
        )
    return specs


def _glob(public_dir: Path, pattern: str) -> list[Path]:
    if pattern == "latest/motions/bodies/*.csv":
        try:
            return body_csv_files(public_dir / "latest/motions")
        except MotionsSourcesError as exc:
            raise ValueError(str(exc)) from exc
    return sorted(p for p in public_dir.glob(pattern) if p.is_file() and p.name != ".DS_Store")


def _missing_built_files(public_dir: Path, spec: DatasetSpec) -> list[str]:
    missing = []
    for rel in site_files.BUILT_FILES:
        if not rel.startswith("public/"):
            continue
        site = rel[len("public/"):]
        if (not (public_dir / site).is_file()
                and any(PurePosixPath(site).match(pattern)
                        for pattern in spec.files)):
            missing.append(site_files.missing_built_file_hint(rel))
    return missing


def resolve_files(public_dir: Path, spec: DatasetSpec) -> list[Path]:
    missing = _missing_built_files(public_dir, spec)
    if missing:
        raise ValueError(
            f"dataset '{spec.id}': missing built file(s): " + "; ".join(missing))
    found: set[Path] = set()
    for pattern in spec.files:
        matches = _glob(public_dir, pattern)
        if not matches:
            raise ValueError(f"dataset '{spec.id}': glob '{pattern}' matches no file")
        found.update(matches)
    return sorted(found)


def content_sha256(public_dir: Path, files: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(files, key=lambda p: p.relative_to(public_dir).as_posix()):
        file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        digest.update(f"{path.relative_to(public_dir).as_posix()}\0{file_hash}\n".encode())
    return digest.hexdigest()


def _parse_date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _iter_records(path: Path):
    if path.suffix == ".csv":
        with path.open(newline="", encoding="utf-8") as fh:
            yield from csv.DictReader(fh)
    else:
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    yield json.loads(line)


def record_stats(public_dir: Path, spec: DatasetSpec, today: date | None = None) -> RecordStats:
    """Count records and find the newest record date. Dates after `today` are
    scraped typos (FOI logs contain years like 2034) and are ignored."""
    today = today or date.today()
    if spec.records is None:
        return RecordStats(None, None, None)
    count = 0
    newest: date | None = None
    bodies: set[str] = set()
    for path in _glob(public_dir, spec.records):
        for record in _iter_records(path):
            count += 1
            if spec.date_field:
                parsed = _parse_date(record.get(spec.date_field))
                if parsed and parsed <= today and (newest is None or parsed > newest):
                    newest = parsed
            if spec.body_field and record.get(spec.body_field) not in (None, ""):
                bodies.add(str(record[spec.body_field]))
    return RecordStats(
        record_count=count,
        newest_record_date=newest.isoformat() if newest else None,
        body_count=len(bodies) if spec.body_field else None,
    )
