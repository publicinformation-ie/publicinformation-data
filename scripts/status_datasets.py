"""Dataset mapping for public/status.json: which files and pipelines make up
each published dataset, plus record stats read from the published files.

Mapping lives in scripts/status_datasets.yml. Globs are relative to public/.
"""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml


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


@dataclass(frozen=True)
class RecordStats:
    record_count: int | None
    newest_record_date: str | None
    body_count: int | None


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
            )
        )
    return specs


def _glob(public_dir: Path, pattern: str) -> list[Path]:
    return sorted(p for p in public_dir.glob(pattern) if p.is_file() and p.name != ".DS_Store")


def resolve_files(public_dir: Path, spec: DatasetSpec) -> list[Path]:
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
