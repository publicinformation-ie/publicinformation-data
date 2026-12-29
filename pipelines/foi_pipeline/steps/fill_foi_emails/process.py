#!/usr/bin/env python3
"""Fill missing FOI emails from foi.gov.ie's directory and hand-checked overrides.

No network. Addresses are used exactly as published or not at all: anything that
needs repair or judgement is logged to errors.json for a human."""
import argparse
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from lib.cli_utils import (add_common_args, filter_by_public_body,
                           merge_errors_replacing_body, merge_replacing_body)
from lib.file_utils import read_json, write_json, write_status
from lib.http_utils import is_safe_url
from steps.export_status.process import load_withdrawn, published_foi_emails

STEP_NAME = "fill_foi_emails"
OVERRIDE_FIELDS = ("public_body_id", "name", "foi_email", "source_url", "reason")

_LOCAL = r"[A-Za-z0-9_%+'\-]+(?:\.[A-Za-z0-9_%+'\-]+)*"
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?"
FULL_EMAIL = re.compile(rf"{_LOCAL}@(?:{_LABEL}\.)+[A-Za-z]{{2,}}")

# Words in an officer "name" field that name a role or office, not a person.
GENERIC_WORDS = {
    "access", "and", "corporate", "data", "decision", "department", "foi", "for",
    "freedom", "information", "maker", "manager", "miss", "mrs", "office",
    "officer", "protection", "release", "request", "requests", "section",
    "services", "team", "the", "unit",
}
ROLE_LABELS = {"foi", "freedom"}


def _fold(text):
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def _name_tokens(officer_name):
    folded = _fold(officer_name or "")
    words = re.findall(r"[a-z]+", folded)
    # "O'Brien" is also "obrien" in an address.
    words += re.findall(r"[a-z]+", re.sub(r"['’]", "", folded))
    return {w for w in words if len(w) >= 3 and w not in GENERIC_WORDS}


def is_named_person(email, officer_names):
    local = _fold(email.split("@")[0])
    if ROLE_LABELS & set(re.split(r"[^a-z0-9]+", local)):
        return False
    return any(token in local for name in officer_names for token in _name_tokens(name))


def pick_directory_email(entries, withdrawn):
    """(email, its entry, None) or (None, None, error_type) for one body."""
    with_email = [e for e in entries if e.get("foigovie_email")]
    if not with_email:
        return None, None, "NoDirectoryEntry"
    if len({e["foigovie_email"].casefold() for e in with_email}) > 1:
        return None, None, "ConflictingDirectoryEmails"
    email = with_email[0]["foigovie_email"]
    if not FULL_EMAIL.fullmatch(email):
        return None, None, "InvalidDirectoryEmail"
    if email.casefold() in {value.casefold() for value in withdrawn}:
        return None, None, "WithdrawnDirectoryEmail"
    if is_named_person(email, [e.get("foigovie_officer_name") for e in with_email]):
        return None, None, "NamedPersonDirectoryEmail"
    return email, with_email[0], None


def load_overrides(path):
    """public_body_id -> override. Raises ValueError on any unusable entry."""
    overrides = {}
    for record in read_json(path) if path.exists() else []:
        missing = [f for f in OVERRIDE_FIELDS if not record.get(f)]
        if missing:
            raise ValueError(f"{path}: override is missing {missing}: {record}")
        if not FULL_EMAIL.fullmatch(record["foi_email"]):
            raise ValueError(f"{path}: invalid foi_email: {record['foi_email']!r}")
        if not is_safe_url(record["source_url"]):
            raise ValueError(f"{path}: invalid source_url: {record['source_url']!r}")
        if record["public_body_id"] in overrides:
            raise ValueError(f"{path}: two overrides for {record['public_body_id']}")
        overrides[record["public_body_id"]] = record
    return overrides


def _record(body_id, name, email, source, source_url, **extra):
    return {"public_body_id": body_id, "name": name, "foi_email": email,
            "email_status": "found", "source": source, "source_url": source_url, **extra}


def _error(error_type, message, context):
    return {"step": STEP_NAME, "timestamp": datetime.now(timezone.utc).isoformat(),
            "error_type": error_type, "error_message": message, "context": context}


def fill(bodies, directory, published, overrides, withdrawn):
    """(records, errors) for the FOI-subject bodies."""
    by_body = {}
    for entry in directory:
        by_body.setdefault(entry.get("public_body_id"), []).append(entry)

    records, errors = [], []
    for body in bodies:
        body_id, name = body["public_body_id"], body["name"]
        override = overrides.get(body_id)
        if override:
            records.append(_record(body_id, name, override["foi_email"], "override",
                                   override["source_url"], overridden=True))
            continue
        if body_id in published:
            continue
        entries = by_body.get(body_id, [])
        email, entry, error_type = pick_directory_email(entries, withdrawn)
        if error_type is None and not entry.get("foigovie_url"):
            error_type = "NoDirectoryEntry"  # nothing to cite as the source
        if error_type:
            addresses = list(dict.fromkeys(
                e["foigovie_email"] for e in entries if e.get("foigovie_email")))
            errors.append(_error(
                error_type, f"No usable foi.gov.ie address for {name}: {addresses}",
                {"public_body_id": body_id, "name": name, "addresses": addresses,
                 "foigovie_url": next((e.get("foigovie_url") for e in entries), None)}))
            continue
        records.append(_record(body_id, name, email, "foi.gov.ie", entry["foigovie_url"]))
    return records, errors


def _results(path):
    return read_json(path)["results"] if path.exists() else []


def main(argv=None, step_dir=None):
    parser = argparse.ArgumentParser(description="Fill missing FOI emails")
    add_common_args(parser)
    args = parser.parse_args(argv)

    step_dir = Path(step_dir or Path(__file__).parent)
    steps_dir = step_dir.parent
    output_path = Path(args.output)
    directory_path = (steps_dir.parent.parent
                      / "foigovie_pipeline/steps/apply_overrides/output.json")
    try:
        bodies = read_json(
            steps_dir / "find_public_bodies_subject_to_foi" / "output.json")["public_bodies"]
        directory = read_json(directory_path)["results"]
        overrides = load_overrides(step_dir / "override.json")
    except (OSError, ValueError, KeyError) as e:
        sys.exit(f"Fatal: {e}")

    withdrawn = load_withdrawn(steps_dir)
    published = published_foi_emails(
        [b["public_body_id"] for b in bodies],
        _results(steps_dir / "get_foi_emails" / "output.json"),
        _results(steps_dir / "find_foi_email_pages" / "output.json"),
        withdrawn)
    in_scope = filter_by_public_body({"public_bodies": bodies}, args.public_body)["public_bodies"]
    records, errors = fill(in_scope, directory, published, overrides, withdrawn)

    unknown = set(overrides) - {b["public_body_id"] for b in bodies}
    if args.public_body is not None:
        unknown &= {args.public_body}
    errors += [_error("OverrideNotApplied",
                      f"Override for a body that is not subject to FOI: {overrides[i]['name']}",
                      {"public_body_id": i, "name": overrides[i]["name"]})
               for i in sorted(unknown)]

    errors_path = step_dir / "errors.json"
    if args.public_body is not None:
        records = merge_replacing_body(_results(output_path), records, args.public_body)
        previous = read_json(errors_path) if errors_path.exists() else []
        errors = merge_errors_replacing_body(previous, errors, args.public_body)

    write_json(errors_path, errors)
    write_json(output_path, {
        "metadata": {"step": STEP_NAME,
                     "completed_at": datetime.now(timezone.utc).isoformat()},
        "results": records,
    })
    write_status(step_dir, len(records))
    print(f"Wrote {len(records)} records and {len(errors)} errors to {output_path}")


if __name__ == "__main__":
    main()
