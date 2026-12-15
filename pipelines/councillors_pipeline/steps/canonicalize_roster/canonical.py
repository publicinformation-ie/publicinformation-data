"""Canonicalise raw roster records into councillor records.

Pure functions: no file I/O except `load_existing`, which reads the two
committed reference files. Names are never rewritten by nickname tables or
typo fixes — disagreements with existing IDs are reported as errors for a
human to settle with an override pin.
"""
import csv
import json
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

STEP_NAME = "canonicalize_roster"
CAVEAT = ("Councillor names come from contactyourtd.ie, an independent, "
          "manually maintained aggregator that is not an official source. "
          "Its list may lag resignations and co-options. Treat each "
          "suggestion as a lead to confirm, not as proof.")

_JOIN_TOKENS = {"o", "mc", "mac"}


def _error(error_type: str, message: str, **context) -> dict:
    return {
        "step": STEP_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "error_type": error_type,
        "error_message": message,
        "context": context,
    }


def name_key(printed: str) -> str:
    """Join non-first o/mc/mac tokens onto the following token."""
    s = unicodedata.normalize("NFKD", printed.strip())
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[’‘`']\s*", "", s)
    s = re.sub(r"[-.\u2010-\u2015]", " ", s)
    toks = s.split()
    out: list[str] = []
    for i, tok in enumerate(toks):
        if tok in _JOIN_TOKENS and i > 0 and i + 1 < len(toks):
            toks[i + 1] = tok + toks[i + 1]
            continue
        out.append(tok)
    return " ".join(out)


def councillor_id(authority_slug: str, printed: str) -> str:
    return f"{authority_slug}/" + re.sub(
        r"[^a-z0-9]+", "-", name_key(printed)).strip("-")


def load_existing(csv_path: Path, json_path: Path) -> dict[str, str]:
    """councillor_id -> name from the committed reference files.

    Meath rows (`site_status == "current"`) from
    `minutes_pipeline/reference/councillors.csv`, plus every entry of
    `spc_pipeline/reference/councillors.json`. The JSON entries win on
    overlap.
    """
    existing: dict[str, str] = {}
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("site_status") == "current" and row.get("councillor_id"):
                existing[row["councillor_id"]] = row.get("canonical_name", "")
    data = json.loads(Path(json_path).read_text(encoding="utf-8"))
    for entry in data:
        if entry.get("councillor_id"):
            existing[entry["councillor_id"]] = entry.get("name", "")
    return existing


def _printed(rec: dict) -> str:
    return f"{rec['first_name']} {rec['last_name']}".strip()


def _override_matches(rec: dict, entry: dict) -> bool:
    """Authority + printed name, optionally narrowed by `lea_name`.

    The optional `lea_name` lets a maintainer settle two identically
    printed names in different LEAs of the same council.
    """
    if rec["authority_slug"] != entry["authority_slug"]:
        return False
    if _printed(rec) != entry["printed_name"]:
        return False
    lea = entry.get("lea_name")
    return lea is None or rec.get("lea_name") == lea


def canonicalize(raw: list[dict], overrides: dict,
                 existing: dict[str, str],
                 only_authority: str | None = None) -> tuple[list[dict], list[dict]]:
    """Return (records, errors). Overrides apply first (remove, pin, add),
    then the duplicate check, then the existing-ID comparison.

    With `only_authority` (a scoped run), overrides for other authorities
    are ignored entirely — they neither apply nor report missing targets.
    """
    overrides = overrides or {}
    errors: list[dict] = []

    working = [dict(r) for r in raw]

    def _scoped(entry: dict) -> bool:
        return only_authority is None or \
            entry.get("authority_slug") == only_authority

    # remove
    for entry in overrides.get("remove", []):
        if not _scoped(entry):
            continue
        target = [r for r in working if _override_matches(r, entry)]
        if not target:
            errors.append(_error(
                "OverrideTargetMissing",
                f"remove override for {entry['printed_name']!r} in "
                f"{entry['authority_slug']} matches no roster record",
                kind="remove", authority_slug=entry["authority_slug"],
                printed_name=entry["printed_name"],
                lea_name=entry.get("lea_name")))
            continue
        drop = {id(r) for r in target}
        working = [r for r in working if id(r) not in drop]

    # pin
    pins: list[dict] = []
    for entry in overrides.get("pin", []):
        if not _scoped(entry):
            continue
        target = [r for r in working if _override_matches(r, entry)]
        if not target:
            errors.append(_error(
                "OverrideTargetMissing",
                f"pin override for {entry['printed_name']!r} in "
                f"{entry['authority_slug']} matches no roster record",
                kind="pin", authority_slug=entry["authority_slug"],
                printed_name=entry["printed_name"],
                lea_name=entry.get("lea_name")))
            continue
        pins.append(entry)

    # add
    added: list[dict] = []
    for entry in overrides.get("add", []):
        if not _scoped(entry):
            continue
        added.append({
            "authority_slug": entry["authority_slug"],
            "public_body_id": entry["public_body_id"],
            "first_name": entry["first_name"],
            "last_name": entry["last_name"],
            "lea_name": entry["lea_name"],
            "party_code": entry.get("party_code"),
            "source_url": entry["source_url"],
            "council_last_update": entry.get("council_last_update"),
            "fetched_at": entry.get("fetched_at"),
            "_added": True,
        })

    records: list[dict] = []
    for rec in working + added:
        printed = _printed(rec)
        pin = next((p for p in pins if _override_matches(rec, p)), None)
        is_added = bool(rec.pop("_added", False)) if "_added" in rec else False
        cid = pin["councillor_id"] if pin else councillor_id(
            rec["authority_slug"], printed)
        name = pin["name"] if pin else printed
        record = {
            "councillor_id": cid,
            "name": name,
            "first_name": rec["first_name"],
            "last_name": rec["last_name"],
            "authority_slug": rec["authority_slug"],
            "public_body_id": rec["public_body_id"],
            "lea_name": rec["lea_name"],
            "party_code": rec.get("party_code"),
            "provenance": {
                "source": "contactyourtd.ie",
                "official": False,
                "source_url": rec.get("source_url"),
                "council_last_update": rec.get("council_last_update"),
                "fetched_at": rec.get("fetched_at"),
                "caveat": CAVEAT,
            },
        }
        if pin or is_added:
            record["overridden"] = True
            record["source_method"] = "manual"
        records.append(record)

    # duplicate IDs: drop every record sharing the ID until an override settles it
    by_id: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_id[r["councillor_id"]].append(r)
    survivors: list[dict] = []
    for r in records:
        if len(by_id[r["councillor_id"]]) > 1:
            continue
        survivors.append(r)
    for cid in sorted(by_id):
        if len(by_id[cid]) > 1:
            errors.append(_error(
                "DuplicateCouncillorId",
                f"councillor_id {cid!r} is produced by "
                f"{len(by_id[cid])} roster records",
                councillor_id=cid,
                names=[r["name"] for r in by_id[cid]],
                records=[{"name": r["name"], "lea_name": r["lea_name"],
                          "authority_slug": r["authority_slug"],
                          "source_url": (r["provenance"] or {}).get("source_url")}
                         for r in by_id[cid]]))

    # existing-ID consistency, restricted to authorities present in the roster
    roster_authorities = {r["authority_slug"] for r in survivors}
    roster_by_id = {r["councillor_id"]: r for r in survivors}
    for cid in sorted(existing):
        authority = cid.split("/", 1)[0]
        if authority not in roster_authorities:
            continue
        if cid not in roster_by_id:
            errors.append(_error(
                "ExistingIdMissing",
                f"existing councillor_id {cid!r} ({existing[cid]!r}) has no "
                f"matching roster record",
                councillor_id=cid, name=existing[cid],
                authority_slug=authority))
        elif roster_by_id[cid]["name"] != existing[cid]:
            errors.append(_error(
                "ExistingNameDiffers",
                f"councillor_id {cid!r}: roster name "
                f"{roster_by_id[cid]['name']!r} != existing "
                f"{existing[cid]!r}",
                councillor_id=cid, roster_name=roster_by_id[cid]["name"],
                existing_name=existing[cid], authority_slug=authority))

    return survivors, errors
