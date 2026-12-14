#!/usr/bin/env python3
import argparse
import copy
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from lib.body_matching import load_candidates
from lib.body_refs import slugify
from lib.cli_utils import add_common_args
from lib.file_utils import read_json, write_json, write_status

from domain_model import resolve_body

STEP_NAME = "map_domains"
CANDIDATES_PATH = "pipelines/cso_pipeline/steps/resolve_website_urls/output.json"
_DOMAIN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_REQUIRED_KEYS = (
    "domain_id", "title", "cofog_codes", "owner_public_body_names",
    "motion_keywords",
)


def _error(error_type, message, context):
    return {
        "step": STEP_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "error_type": error_type,
        "error_message": message,
        "context": context,
    }


def validate_domains(data) -> list:
    """Validate domains.json strictly. Raises ValueError on any violation."""
    if not isinstance(data, list):
        raise ValueError("domains.json must be a list of domain objects")
    rows = []
    seen = set()
    for idx, entry in enumerate(data):
        where = f"domains[{idx}]"
        if not isinstance(entry, dict):
            raise ValueError(f"{where}: expected an object")
        missing = [key for key in _REQUIRED_KEYS if key not in entry]
        if missing:
            raise ValueError(f"{where}: missing required key(s) {', '.join(missing)}")
        extra = sorted(set(entry) - set(_REQUIRED_KEYS))
        if extra:
            raise ValueError(f"{where}: unexpected key(s) {', '.join(extra)}")
        domain_id = entry["domain_id"]
        if not isinstance(domain_id, str) or not _DOMAIN_ID_RE.match(domain_id):
            raise ValueError(f"{where}: domain_id must be a lowercase slug")
        if domain_id in seen:
            raise ValueError(f"{where}: duplicate domain_id {domain_id!r}")
        seen.add(domain_id)
        title = entry["title"]
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"{where}: title must be a non-empty string")
        for field in ("cofog_codes", "owner_public_body_names", "motion_keywords"):
            value = entry[field]
            if not isinstance(value, list) or not all(
                    isinstance(item, str) and item.strip() for item in value):
                raise ValueError(f"{where}: {field} must be a list of non-empty strings")
        rows.append({
            "domain_id": domain_id,
            "title": title.strip(),
            "cofog_codes": list(entry["cofog_codes"]),
            "owner_public_body_names": list(entry["owner_public_body_names"]),
            "motion_keywords": list(entry["motion_keywords"]),
        })
    return rows


def _candidate_hints(candidate: dict):
    hint = candidate.get("domain_hint")
    if hint is None:
        return [], None
    if isinstance(hint, str):
        return ([hint.strip()] if hint.strip() else []), None
    if isinstance(hint, list) and all(isinstance(h, str) and h.strip() for h in hint):
        return [h.strip() for h in hint], None
    return [], "domain_hint must be a non-empty string, a list of strings, or null"


def _hint_matches_domain(hint: str, domain: dict) -> bool:
    return (
        hint == domain["domain_id"]
        or slugify(hint) == slugify(domain["title"])
    )


def map_domains(candidates: list, domains: list, body_candidates: list) -> tuple:
    errors = []
    results = []

    for candidate in candidates:
        result = copy.deepcopy(candidate)
        hints, hint_error = _candidate_hints(result)
        if hint_error:
            errors.append(_error(
                "InvalidDomainHint",
                f"Candidate {result.get('candidate_id')!r} has invalid domain_hint: {hint_error}",
                {"candidate_id": result.get("candidate_id"), "url": result.get("url")},
            ))
        refs = []
        for hint in hints:
            matches = [d["domain_id"] for d in domains if _hint_matches_domain(hint, d)]
            if not matches:
                errors.append(_error(
                    "UnknownDomainHint",
                    f"domain_hint {hint!r} does not match any domain_id or title",
                    {"candidate_id": result.get("candidate_id"), "url": result.get("url"),
                     "domain_hint": hint},
                ))
                continue
            for domain_id in matches:
                if domain_id not in refs:
                    refs.append(domain_id)
        result["domain_refs"] = refs
        results.append(result)

    domain_register = []
    for domain in domains:
        owner_ids = []
        for owner_name in domain["owner_public_body_names"]:
            resolved = resolve_body(owner_name, body_candidates)
            if resolved["public_body_id"] is None:
                errors.append(_error(
                    "UnresolvedDomainOwner",
                    f"Could not resolve domain owner {owner_name!r} "
                    f"for domain {domain['domain_id']!r}",
                    {
                        "domain_id": domain["domain_id"],
                        "owner_public_body_name": owner_name,
                        "best_score": resolved["match_score"],
                    },
                ))
                continue
            if resolved["public_body_id"] not in owner_ids:
                owner_ids.append(resolved["public_body_id"])
        domain_register.append({
            "domain_id": domain["domain_id"],
            "title": domain["title"],
            "cofog_codes": list(domain["cofog_codes"]),
            "owner_public_body_ids": owner_ids,
            "motion_keywords": list(domain["motion_keywords"]),
            "motion_cluster_ids": [],
        })
    return results, domain_register, errors


def main():
    parser = argparse.ArgumentParser(
        description="Assign candidates to issue domains and build the domain register"
    )
    add_common_args(parser)
    parser.add_argument("--domains", default=None,
                        help="Path to domains.json (defaults to <pipeline_dir>/domains.json)")
    parser.add_argument("--candidates", default=None,
                        help="Public-bodies candidates file "
                             f"(defaults to <repo_root>/{CANDIDATES_PATH})")
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    pipeline_dir = step_dir.parent.parent
    repo_root = pipeline_dir.parent.parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    domains_path = Path(args.domains) if args.domains else pipeline_dir / "domains.json"
    candidates_path = Path(args.candidates) if args.candidates else repo_root / CANDIDATES_PATH

    try:
        input_data = read_json(args.input)
    except Exception as e:
        print(f"Fatal: could not read input: {e}", file=sys.stderr)
        sys.exit(1)
    try:
        domains = validate_domains(read_json(domains_path))
    except (OSError, ValueError) as e:
        print(f"Fatal: invalid domains file {domains_path}: {e}", file=sys.stderr)
        sys.exit(1)
    if not candidates_path.exists():
        print(f"Fatal: candidates file not found at {candidates_path}", file=sys.stderr)
        sys.exit(1)
    body_candidates = load_candidates(candidates_path)

    results, register, errors = map_domains(
        input_data.get("results", []), domains, body_candidates)
    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
        "summary": {
            "candidate_count": len(results),
            "domain_count": len(register),
            "unassigned_candidate_count": sum(
                1 for r in results if not r.get("domain_refs")),
        },
        "results": results,
        "domain_register": register,
    })
    write_json(step_dir / "errors.json", errors)
    write_status(step_dir, len(results))
    print(f"Wrote {len(results)} mapped candidates and {len(register)} domains "
          f"to {output_path} ({len(errors)} errors)")


if __name__ == "__main__":
    main()
