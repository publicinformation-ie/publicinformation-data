#!/usr/bin/env python3
import argparse
import copy
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from lib.body_matching import load_candidates, normalise
from lib.body_refs import slugify
from lib.cli_utils import add_common_args
from lib.file_utils import read_json, write_json, write_status

from domain_model import candidate_key, normalize_url, resolve_body

STEP_NAME = "normalize_candidates"
CANDIDATES_PATH = "pipelines/cso_pipeline/steps/resolve_website_urls/output.json"
EXISTING_DOCUMENTS_PATH = "pipelines/document_pipeline/documents.yml"
MATCH_STATUSES = ("new", "existing_document", "possible_duplicate",
                  "existing_policy", "conflict")

_NON_CONFLICT_FIELDS = {
    "candidate_id", "candidate_key", "source_kind", "url", "origins",
    "date_evidence", "match_status", "matched_doc_slug", "matched_policy_id",
    "public_body_id", "public_body_match", "match_score", "domain_hint",
}


def _error(error_type, message, context):
    return {
        "step": STEP_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "error_type": error_type,
        "error_message": message,
        "context": context,
    }


def load_existing_documents(path) -> list:
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as e:
        raise ValueError(f"{path} is not readable YAML: {e}") from e
    if not isinstance(raw, dict) or not isinstance(raw.get("documents"), list):
        raise ValueError(f"{path} must be a mapping with a 'documents' list")
    records, seen = [], set()
    for idx, entry in enumerate(raw["documents"]):
        where = f"{path} documents[{idx}]"
        if not isinstance(entry, dict):
            raise ValueError(f"{where} is not a mapping")
        for field in ("doc_slug", "title", "url"):
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                raise ValueError(f"{where} is missing required string field {field!r}")
        if entry["doc_slug"] in seen:
            raise ValueError(f"{where} has duplicate doc_slug {entry['doc_slug']!r}")
        seen.add(entry["doc_slug"])
        records.append(entry)
    return records


def load_existing_policies(path=None) -> list:
    """Load policies via document_pipeline/policies.py.

    path may be None (the repo's merged input_plans_*.md inventory), a
    directory containing input_plans_*.md, or one input_plans_<domain>.md
    file. Malformed or duplicate policy_id inventory is process-fatal.
    """
    pipeline_dir = Path(__file__).parent.parent.parent
    repo_root = pipeline_dir.parent.parent
    document_pipeline_dir = repo_root / "pipelines" / "document_pipeline"
    if str(document_pipeline_dir) not in sys.path:
        sys.path.insert(0, str(document_pipeline_dir))
    import policies  # noqa: E402  (path setup must precede import)

    if path is None:
        return policies.load_policies()
    path = Path(path)
    if path.is_dir():
        return policies.load_policies(directory=path)
    return policies.load_policies(path=path, domain=policies.domain_of(path))


def _distinct(values):
    out = []
    for value in values:
        if value not in out:
            out.append(value)
    return out


def _domain_hints(candidate: dict) -> list:
    hint = candidate.get("domain_hint")
    if hint is None:
        return []
    if isinstance(hint, str):
        return [hint] if hint else []
    if isinstance(hint, list):
        return [h for h in hint if isinstance(h, str) and h]
    return []


def _merge_group(group: list) -> tuple:
    base = copy.deepcopy(group[0])
    key = candidate_key(group[0])

    # Combine origins, keeping every contributing source entry once.
    origins = []
    for candidate in group:
        for origin in candidate.get("origins", []) or []:
            if origin not in origins:
                origins.append(copy.deepcopy(origin))

    fields = []
    for candidate in group:
        for field in candidate:
            if field not in fields:
                fields.append(field)

    conflict_fields = {}
    for field in fields:
        if field in _NON_CONFLICT_FIELDS:
            continue
        stated = _distinct([
            candidate.get(field) for candidate in group
            if candidate.get(field) is not None
        ])
        if not stated:
            base[field] = None
        elif len(stated) == 1:
            base[field] = stated[0]
        else:
            conflict_fields[field] = stated
            base[field] = stated[0]

    base["candidate_id"] = key
    base["candidate_key"] = key
    base["url"] = group[0]["url"]
    base["origins"] = origins
    base["source_kind"] = next(
        (c.get("source_kind") for c in group if c.get("source_kind") is not None), None)
    # Domain hints are additive traversal metadata, not a bibliographic
    # claim: union all stated hints across merged candidates instead of
    # treating different hints as a conflict.
    hints = []
    for candidate in group:
        for hint in _domain_hints(candidate):
            if hint not in hints:
                hints.append(hint)
    base["domain_hint"] = hints or None

    published_date = base.get("published_date")
    if published_date is None:
        base["date_evidence"] = "not_stated"
    else:
        evidences = [
            c.get("date_evidence") for c in group
            if c.get("published_date") == published_date and c.get("date_evidence")
        ]
        if "listing" in evidences:
            base["date_evidence"] = "listing"
        elif "seed" in evidences:
            base["date_evidence"] = "seed"
        else:
            base["date_evidence"] = "not_stated"
    return base, conflict_fields


def _policy_publisher_matches(merged: dict, policy: dict, body_candidates: list) -> bool:
    authority = policy.get("issuing_authority") or ""
    policy_res = resolve_body(authority, body_candidates) if authority else {
        "public_body_id": None, "public_body_match": None, "match_score": 0}
    if merged.get("public_body_id") is not None and policy_res["public_body_id"] is not None:
        return merged["public_body_id"] == policy_res["public_body_id"]
    return normalise(merged.get("publisher_name") or "") == normalise(authority)


def normalize_candidates(candidates: list, existing_documents: list,
                         existing_policies: list, body_candidates: list) -> tuple:
    errors = []

    groups = {}
    for candidate in candidates:
        key = candidate_key(candidate)
        groups.setdefault(key, []).append(candidate)

    url_to_slug = {}
    title_body_to_slug = {}
    for doc in existing_documents:
        url_to_slug.setdefault(normalize_url(doc["url"]), doc["doc_slug"])
        body_id = doc.get("public_body_id")
        if body_id is not None:
            title_body_to_slug.setdefault((slugify(doc["title"]), body_id), doc["doc_slug"])

    results = []
    by_status = {status: 0 for status in MATCH_STATUSES}

    for key, group in groups.items():
        merged, conflict_fields = _merge_group(group)

        resolved = resolve_body(merged.get("publisher_name") or "", body_candidates)
        merged["public_body_id"] = resolved["public_body_id"]
        merged["public_body_match"] = resolved["public_body_match"]
        merged["match_score"] = resolved["match_score"]
        merged["matched_doc_slug"] = None
        merged["matched_policy_id"] = None
        if merged["public_body_id"] is None:
            errors.append(_error(
                "UnresolvedPublisher",
                f"Could not resolve publisher {merged.get('publisher_name')!r} "
                "to a public_body_id",
                {
                    "candidate_key": key,
                    "url": merged.get("url"),
                    "publisher_name": merged.get("publisher_name"),
                    "best_score": resolved["match_score"],
                },
            ))

        if conflict_fields:
            merged["match_status"] = "conflict"
            errors.append(_error(
                "CandidateConflict",
                "Candidate sources disagree on stated field(s): "
                + ", ".join(sorted(conflict_fields)),
                {
                    "candidate_key": key,
                    "url": merged.get("url"),
                    "title_as_listed": merged.get("title_as_listed"),
                    "conflicting_fields": conflict_fields,
                },
            ))
        else:
            matched_slug = url_to_slug.get(normalize_url(merged["url"]))
            if matched_slug is not None:
                merged["match_status"] = "existing_document"
                merged["matched_doc_slug"] = matched_slug
            else:
                title_key = slugify(merged.get("title_as_listed") or "")
                body_id = merged.get("public_body_id")
                duplicate_slug = (
                    title_body_to_slug.get((title_key, body_id))
                    if body_id is not None else None
                )
                if duplicate_slug is not None:
                    merged["match_status"] = "possible_duplicate"
                    merged["matched_doc_slug"] = duplicate_slug
                else:
                    candidate_title_slugs = {
                        slugify(value)
                        for value in (merged.get("policy_title"),
                                      merged.get("title_as_listed"))
                        if value
                    }
                    matched_policy = next(
                        (p for p in existing_policies
                         if slugify(p.get("title") or "") in candidate_title_slugs),
                        None,
                    )
                    if matched_policy is not None:
                        merged["matched_policy_id"] = matched_policy["policy_id"]
                        if _policy_publisher_matches(merged, matched_policy, body_candidates):
                            merged["match_status"] = "existing_policy"
                        else:
                            merged["match_status"] = "conflict"
                            errors.append(_error(
                                "PolicyConflict",
                                "Candidate matches existing policy "
                                f"{matched_policy['policy_id']!r} by title but publisher "
                                "does not match the policy's issuing authority",
                                {
                                    "candidate_key": key,
                                    "url": merged.get("url"),
                                    "matched_policy_id": matched_policy["policy_id"],
                                    "candidate_publisher_name": merged.get("publisher_name"),
                                    "policy_issuing_authority":
                                        matched_policy.get("issuing_authority"),
                                },
                            ))
                    else:
                        merged["match_status"] = "new"

        by_status[merged["match_status"]] += 1
        results.append(merged)

    summary = {
        "input_count": len(candidates),
        "merged_count": len(results),
        "by_match_status": by_status,
    }
    return results, errors, summary


def main():
    parser = argparse.ArgumentParser(
        description="Merge, deduplicate and normalize policy/document candidates"
    )
    add_common_args(parser)
    parser.add_argument("--existing-documents", default=None,
                        help="Existing documents.yml path "
                             f"(defaults to <repo_root>/{EXISTING_DOCUMENTS_PATH})")
    parser.add_argument("--existing-policies", default=None,
                        help="Existing policies inventory directory or input_plans_*.md "
                             "file (defaults to policies.load_policies() over repo inventory)")
    parser.add_argument("--candidates", default=None,
                        help="Public-bodies candidates file "
                             f"(defaults to <repo_root>/{CANDIDATES_PATH})")
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    pipeline_dir = step_dir.parent.parent
    repo_root = pipeline_dir.parent.parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    documents_path = (Path(args.existing_documents) if args.existing_documents
                      else repo_root / EXISTING_DOCUMENTS_PATH)
    candidates_path = Path(args.candidates) if args.candidates else repo_root / CANDIDATES_PATH

    try:
        input_data = read_json(args.input)
    except Exception as e:
        print(f"Fatal: could not read input: {e}", file=sys.stderr)
        sys.exit(1)

    if not candidates_path.exists():
        print(f"Fatal: candidates file not found at {candidates_path}", file=sys.stderr)
        sys.exit(1)

    try:
        existing_documents = load_existing_documents(documents_path)
        existing_policies = load_existing_policies(
            Path(args.existing_policies) if args.existing_policies else None)
    except ValueError as e:
        print(f"Fatal: existing inventory invalid: {e}", file=sys.stderr)
        sys.exit(1)

    body_candidates = load_candidates(candidates_path)
    results, errors, summary = normalize_candidates(
        input_data.get("results", []),
        existing_documents,
        existing_policies,
        body_candidates,
    )

    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
        "summary": summary,
        "results": results,
    })
    write_json(step_dir / "errors.json", errors)
    write_status(step_dir, len(results))
    print(f"Wrote {len(results)} normalized candidates to {output_path} "
          f"({len(errors)} errors; {summary['by_match_status']})")


if __name__ == "__main__":
    main()
