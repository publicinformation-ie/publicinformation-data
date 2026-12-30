#!/usr/bin/env python3
import argparse
import copy
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from lib.cli_utils import add_common_args, filter_by_public_body
from lib.dataset_publish import stamp_modified
from lib.foi_dataset import write_parts
from lib.foi_withheld import withheld_errors
from lib.file_utils import read_json, write_json, write_status
from lib.http_utils import is_safe_url
from lib.publish_public_bodies import publish_public_bodies

STEP_NAME = "export_status"


def merge_resolve_website_urls(body_map, step_data):
    for r in step_data["results"]:
        bid = r["public_body_id"]
        if bid in body_map:
            url = r.get("status", {}).get("website_url", {}).get("url")
            if url:
                body_map[bid]["status"]["website_url"]["url"] = url


def merge_validate_websites(body_map, step_data):
    for r in step_data["results"]:
        bid = r["public_body_id"]
        if bid in body_map:
            body_map[bid]["status"]["website_url"]["status"] = (
                "success" if r["is_reachable"] else "failed"
            )
            if r.get("overridden"):
                body_map[bid]["status"]["website_url"]["verified"] = True


def merge_find_foi_pages(body_map, step_data):
    for r in step_data["results"]:
        bid = r["public_body_id"]
        if bid in body_map:
            if not is_safe_url(r["foi_page_url"]):
                body_map[bid]["status"]["foi_page"]["status"] = "failed"
                continue
            body_map[bid]["status"]["foi_page"]["url"] = r["foi_page_url"]
            body_map[bid]["status"]["foi_page"]["status"] = "success"
            if r.get("overridden"):
                body_map[bid]["status"]["foi_page"]["verified"] = True


def merge_check_foi_pages(body_map, step_data):
    for r in step_data["results"]:
        bid = r["public_body_id"]
        if bid in body_map:
            page = body_map[bid]["status"]["foi_page"]
            checked = r.get("foi_page_url")
            if checked and not is_safe_url(checked):
                if page.get("url") is None:
                    page["status"] = "failed"
                continue
            # The crawled URL was rejected: use the page the search step checked
            if page.get("url") is None and page.get("status") == "failed" and checked:
                page["url"] = checked
            page["status"] = "success" if r["is_reachable"] else "failed"


def _set_source_url(status, url):
    """Record the page a FOI email was seen on, or nothing if not known."""
    status.pop("source_url", None)
    if status.get("email") and url and is_safe_url(url):
        status["source_url"] = url


def merge_get_foi_emails(body_map, step_data):
    for r in step_data["results"]:
        bid = r["public_body_id"]
        if bid in body_map:
            body_map[bid]["status"]["foi_email"]["email"] = r.get("foi_email")
            # A hand-made record's FOI page need not show its address.
            _set_source_url(body_map[bid]["status"]["foi_email"], r.get("source_url") or (
                None if r.get("overridden") else r.get("foi_page_url")))
            body_map[bid]["status"]["foi_email"]["status"] = (
                "success" if r.get("email_status") == "found" else "failed"
            )
            if r.get("overridden"):
                body_map[bid]["status"]["foi_email"]["verified"] = True


def merge_find_foi_email_pages(body_map, step_data):
    """Overlay emails found by find_foi_email_pages onto get_foi_emails results.

    find_foi_email_pages is a superset of get_foi_emails. Only `found` rows with
    `confidence == "high"` (or no confidence key: pass-through/overridden rows)
    are applied; `confidence == "none"` finds need hand curation via
    get_foi_emails/override.json and are never auto-accepted. Runs after
    merge_get_foi_emails (pipeline order), so it never downgrades a result.
    """
    for r in step_data["results"]:
        bid = r["public_body_id"]
        if bid not in body_map or r.get("email_status") != "found":
            continue
        if r.get("confidence", "high") != "high" or not r.get("foi_email"):
            continue
        status = body_map[bid]["status"]["foi_email"]
        source = r.get("source_url") or r.get("source_page_url")
        # A record passed through from get_foi_emails names no page of its own.
        if source or status.get("email") != r["foi_email"]:
            status["email"] = r["foi_email"]
            _set_source_url(status, source)
        body_map[bid]["status"]["foi_email"]["status"] = "success"
        if r.get("overridden"):
            body_map[bid]["status"]["foi_email"]["verified"] = True


def merge_fill_foi_emails(body_map, step_data):
    """Overlay fill_foi_emails (foi.gov.ie addresses and overrides).

    Only an override replaces an email already there: the step's output can be
    older than the scrape it was compared with.
    """
    for r in step_data["results"]:
        bid = r["public_body_id"]
        if bid not in body_map:
            continue
        current = body_map[bid]["status"]["foi_email"]
        overridden = bool(r.get("overridden"))
        if not overridden and current.get("status") == "success" and current.get("email"):
            continue
        body_map[bid]["status"]["foi_email"] = {
            "email": r["foi_email"], "status": "success", "source_url": r["source_url"],
            **({"verified": True} if overridden else {}),
        }


def drop_withdrawn_email(body, withdrawn):
    email = body["status"]["foi_email"]["email"]
    if body["status"]["foi_email"].get("source_url") in withdrawn:
        del body["status"]["foi_email"]["source_url"]
    if email and email.casefold() in {value.casefold() for value in withdrawn}:
        body["status"]["foi_email"] = {"email": None, "status": "failed", "verified": False}


def published_foi_emails(body_ids, get_results, page_results, withdrawn):
    """public_body_id -> the scraped FOI email the export would publish."""
    body_map = {
        bid: {"status": {"foi_email": {"email": None, "status": "not_attempted"}}}
        for bid in body_ids
    }
    merge_get_foi_emails(body_map, {"results": get_results})
    merge_find_foi_email_pages(body_map, {"results": page_results})
    published = {}
    for bid, body in body_map.items():
        drop_withdrawn_email(body, withdrawn)
        email = body["status"]["foi_email"]
        if email["status"] == "success" and email["email"]:
            published[bid] = email["email"]
    return published


def merge_find_disclosure_pages(body_map, step_data):
    for r in step_data["results"]:
        bid = r["public_body_id"]
        if bid in body_map:
            if not is_safe_url(r["disclosure_page_url"]):
                body_map[bid]["status"]["disclosures_page"]["status"] = "failed"
                continue
            body_map[bid]["status"]["disclosures_page"]["url"] = r["disclosure_page_url"]
            body_map[bid]["status"]["disclosures_page"]["status"] = "success"
            if r.get("overridden"):
                body_map[bid]["status"]["disclosures_page"]["verified"] = True


def merge_find_disclosure_files(body_map, step_data):
    counts = defaultdict(int)
    for r in step_data["results"]:
        counts[r["public_body_id"]] += 1
    for bid, body in body_map.items():
        if bid in counts:
            total = counts[bid]
            body["status"]["disclosure_files"]["total"] = total
            body["status"]["disclosure_files"]["valid"] = total
            body["status"]["disclosure_files"]["failed"] = 0
            body["status"]["disclosure_files"]["status"] = "success" if total > 0 else "failed"
        else:
            body["status"]["disclosure_files"]["status"] = "failed"


def merge_transform_disclosure_files(body_map, step_data):
    counts = defaultdict(int)
    for r in step_data["results"]:
        if r.get("rows") is not None:
            counts[r["public_body_id"]] += 1
    for bid, body in body_map.items():
        if body["status"]["disclosure_files"]["total"] > 0:
            body["status"]["disclosure_files"]["valid"] = counts.get(bid, 0)


def merge_extract_disclosures_canonicalize(body_map, step_data):
    counts = defaultdict(int)
    for r in step_data["results"]:
        counts[r["public_body_id"]] += 1
    for bid, body in body_map.items():
        if bid in counts:
            total = counts[bid]
            body["status"]["foi_requests"]["valid"] = total
            body["status"]["foi_requests"]["errors"] = 0
            body["status"]["foi_requests"]["status"] = "success" if total > 0 else "failed"
        else:
            body["status"]["foi_requests"]["status"] = "failed"


STEP_MERGERS = {
    "validate_websites": merge_validate_websites,
    "find_foi_pages": merge_find_foi_pages,
    "check_foi_pages": merge_check_foi_pages,
    "get_foi_emails": merge_get_foi_emails,
    "find_foi_email_pages": merge_find_foi_email_pages,
    "fill_foi_emails": merge_fill_foi_emails,
    "find_disclosure_pages": merge_find_disclosure_pages,
    "find_disclosure_files": merge_find_disclosure_files,
    "transform_disclosure_files": merge_transform_disclosure_files,
    "extract_disclosures_canonicalize": merge_extract_disclosures_canonicalize,
    "extract_disclosures_deduplicate": merge_extract_disclosures_canonicalize,
}  # NOTE: disclosure-counting mergers must also be listed in DISCLOSURE_STEPS

# Steps whose output records MUST resolve to a canonical body. The orphan
# guard in merge() raises if any of these reference a public_body_id not in
# body_map. NON-disclosure mergers are deliberately EXEMPT: they may
# legitimately reference bodies outside the subject-to-FOI subset and skip
# them via `if bid in body_map`, so guarding them would false-positive.
# If you add a new merger that COUNTS disclosure records per body, add it here.
#
# The guard has one documented exception: an id that names a real body in
# find_public_bodies but is no longer FOI-subject (foi.gov.ie dropped it from
# its directory) is stale, not corrupt. Raising on those would wedge every
# future run, because nothing evicts their records -- find_public_bodies_
# subject_to_foi does not participate in the dirty_ids cascade. They are
# reported via merge()'s `retired` out-param instead. A hand-curated
# (`overridden`) record naming an out-of-scope body still raises: that is the
# wrong-id mistake this guard exists for.
DISCLOSURE_STEPS = {
    "find_disclosure_files",
    "transform_disclosure_files",
    "extract_disclosures_canonicalize",
    "extract_disclosures_deduplicate",
}

# Per-body steps that resolve exactly one status field per canonical body via a
# `present` set. Coverage is measured for these: a canonical id absent from the
# step's output is a gap (now 'not_attempted', see merge_* funcs). Disclosure-
# counting steps are excluded — they legitimately produce zero records per body.
PER_BODY_STEPS = {
    "validate_websites",
    "find_foi_pages",
    "check_foi_pages",
    "get_foi_emails",
    "find_disclosure_pages",
}


def collect_disclosure_ids(step_data):
    """Return the set of public_body_ids referenced by a disclosure step's
    output. Mirrors how the mergers locate ids: each record under "results"
    carries a "public_body_id". Records missing the key are ignored here (the
    mergers would skip them too)."""
    return {
        r["public_body_id"]
        for r in step_data.get("results", [])
        if "public_body_id" in r
    }


def collect_overridden_ids(step_data):
    """Return the public_body_ids of hand-curated (`overridden`) records in a
    step's output."""
    return {
        r["public_body_id"]
        for r in step_data.get("results", [])
        if r.get("overridden") and "public_body_id" in r
    }


def known_body_ids(steps_dir):
    """Every public_body_id in find_public_bodies -- i.e. the full body universe,
    including bodies that are not currently subject to FOI.

    Used to tell an unexplained orphan (an id matching no body at all: a typo
    or a wrong id in an override) from a body that has legitimately retired
    from foi.gov.ie's FOI directory. Returns an empty set when
    find_public_bodies/output.json is absent, which keeps every orphan
    unexplained -- the stricter, pre-existing behaviour.
    """
    path = Path(steps_dir) / "find_public_bodies" / "output.json"
    if not path.exists():
        return set()
    return {
        b["public_body_id"]
        for b in read_json(path).get("public_bodies", [])
        if "public_body_id" in b
    }


def write_public_output(output, repo_root):
    public_dir = repo_root / "public"
    public_dir.mkdir(parents=True, exist_ok=True)
    public_path = public_dir / "pipeline-data.json"
    write_json(public_path, output)
    return public_path


def load_withdrawn(steps_dir):
    """Page URLs, file URLs and emails that must not be published (value -> reason).

    For a hacked page, or one that belongs to a different body. Applied to the
    merged status and the disclosure file list, so a later crawl that finds the
    value again does not publish it. Extracted records are not touched.
    """
    path = Path(steps_dir) / STEP_NAME / "withdrawn.json"
    return read_json(path) if path.exists() else {}


def write_disclosure_files_output(steps_dir, repo_root):
    input_path = Path(steps_dir) / "find_disclosure_files" / "output.json"
    if not input_path.exists():
        return None
    data = read_json(input_path)
    withdrawn = load_withdrawn(steps_dir)
    records = [
        {
            "public_body_id": r["public_body_id"],
            "document_url": r["file_url"],
            "source_page_url": ("" if r["disclosure_page_url"] in withdrawn
                                else r["disclosure_page_url"]),
            "file_type": r["file_type"],
            "date_added": None,
        }
        for r in data["results"]
        if r["file_url"] not in withdrawn
        and is_safe_url(r["file_url"]) and is_safe_url(r["disclosure_page_url"])
    ]
    public_dir = Path(repo_root) / "public"
    public_dir.mkdir(parents=True, exist_ok=True)
    output_path = public_dir / "disclosure-files.json"
    write_json(output_path, records)
    return output_path


FOI_BODIES_RELPATH = Path("public/latest/foi-disclosures/bodies")
FOI_CATALOG_TTL_RELPATH = Path("public/catalog/dataset-foi-disclosures.ttl")
REPO_ROOT = Path(__file__).resolve().parents[4]


def write_foi_disclosures_output(steps_dir, repo_root):
    """Write the deduplicated disclosures as one canonical NDJSON file per body.

    Stamps `dct:modified` in the catalog only when a per-body file was added,
    changed or removed, so the content date follows the stored data (the
    built forms never touch it). Returns the per-body folder.
    """
    input_path = Path(steps_dir) / "extract_disclosures_deduplicate" / "output.json"
    if not input_path.exists():
        return None
    data = read_json(input_path)
    bodies_dir = Path(repo_root) / FOI_BODIES_RELPATH
    report = write_parts(data["results"], bodies_dir)
    errors_dir = Path(steps_dir) / STEP_NAME
    errors_dir.mkdir(parents=True, exist_ok=True)
    write_json(errors_dir / "errors.json", withheld_errors(data["results"]))
    ttl_path = Path(repo_root) / FOI_CATALOG_TTL_RELPATH
    if any(report.values()) and ttl_path.exists():
        stamp_modified(ttl_path)
    return bodies_dir


def build_foi_forms(repo_root):
    """Rebuild the uncommitted FOI forms (combined JSON, CSV, JSON-LD, XLSX,
    manifest) so local files always match the per-body files just written."""
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from scripts.build_foi_combined import build

    return build(Path(repo_root))


def publish_public_artifacts(repo_root, bodies, scoped=False):
    """Regenerate the public-bodies catalog (public/v2.1.0 + public/latest) from
    the bodies this run just merged, so the published dataset cannot drift out
    of step with pipeline-data.json.

    Skipped for scoped (--public-body) runs: publish_public_bodies builds the
    catalog from the FULL find_public_bodies body list but takes crawl status
    from `bodies`, so publishing a one-body merge would blank every other
    body's website/FOI columns.
    """
    if scoped:
        return None
    return publish_public_bodies(repo_root, bodies)


def merge(steps_dir, pipeline_steps, target_public_body=None, coverage=None,
          retired=None):
    base_data = read_json(steps_dir / "find_public_bodies_subject_to_foi" / "output.json")
    base_data = filter_by_public_body(base_data, target_public_body)
    bodies = copy.deepcopy(base_data["public_bodies"])
    body_map = {b["public_body_id"]: b for b in bodies}
    for body in body_map.values():
        body["public_body_name"] = body.pop("name")
        body["public_body_url"] = body.pop("official_website_url")
        body["public_body_category"] = body.pop("category")
        body.pop("short_name", None)

    withdrawn = load_withdrawn(steps_dir)
    universe = known_body_ids(steps_dir)
    orphans_by_step = {}
    for step_name in pipeline_steps:
        if step_name in ("find_public_bodies", STEP_NAME):
            continue
        merger = STEP_MERGERS.get(step_name)
        if merger is None:
            continue
        output_path = steps_dir / step_name / "output.json"
        if not output_path.exists():
            continue
        step_data = filter_by_public_body(read_json(output_path), target_public_body)
        if step_name == "find_disclosure_files":
            step_data = {**step_data, "results": [
                r for r in step_data["results"] if r["file_url"] not in withdrawn]}
        if step_name == "fill_foi_emails":
            # A withdrawn scraped email must not stop the directory filling in.
            for body in body_map.values():
                drop_withdrawn_email(body, withdrawn)
        merger(body_map, step_data)
        if coverage is not None and step_name in PER_BODY_STEPS:
            covered_ids = {
                r["public_body_id"] for r in step_data["results"]
            } & set(body_map)
            coverage[step_name] = {
                "covered": len(covered_ids),
                "missing": sorted(set(body_map) - covered_ids),
            }
        if step_name in DISCLOSURE_STEPS:
            orphans = collect_disclosure_ids(step_data) - set(body_map)
            if not orphans:
                continue
            # An orphan is unexplained unless the id belongs to a real body that
            # has since retired from foi.gov.ie's FOI directory: those records
            # are stale leftovers from when the body was in scope, the mergers
            # already skip them, and raising would wedge the pipeline for ever.
            # A hand-curated (overridden) record about an out-of-scope body is
            # still the wrong-id mistake this guard exists to catch.
            unexplained = (orphans - universe) | (collect_overridden_ids(step_data) & orphans)
            if unexplained:
                orphans_by_step[step_name] = sorted(unexplained)
            stale = orphans - unexplained
            if stale and retired is not None:
                retired[step_name] = sorted(set(retired.get(step_name, [])) | stale)

    if orphans_by_step:
        all_ids = sorted({oid for ids in orphans_by_step.values() for oid in ids})
        details = "; ".join(
            f"{step}: {ids}" for step, ids in sorted(orphans_by_step.items())
        )
        raise ValueError(
            f"export_status: {len(all_ids)} disclosure public_body_id(s) "
            f"not in the canonical body map: {all_ids} (from steps: {details})"
        )

    for body in body_map.values():
        for field in ("foi_page", "disclosures_page"):
            if body["status"][field]["url"] in withdrawn:
                body["status"][field] = {"url": None, "status": "failed", "verified": False}
        drop_withdrawn_email(body, withdrawn)

    return list(body_map.values())


def format_coverage_summary(coverage, canonical_count):
    lines = [f"Coverage report (canonical bodies: {canonical_count}):"]
    for step_name in sorted(coverage):
        info = coverage[step_name]
        covered = info["covered"]
        missing = info["missing"]
        line = f"  {step_name}: {covered}/{canonical_count} covered"
        if missing:
            line += f" — MISSING {len(missing)}: {missing}"
        lines.append(line)
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Export merged pipeline status for all public bodies")
    add_common_args(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output)

    if not args.force and output_path.exists() and args.public_body is None:
        print(f"Output exists at {output_path}, skipping (use --force to re-run)")
        sys.exit(0)

    steps_dir = step_dir.parent
    pipeline_dir = steps_dir.parent
    pipelines_dir = pipeline_dir.parent
    pipeline_config = read_json(pipeline_dir / "pipeline.json")

    coverage = {}
    retired = {}
    bodies = merge(steps_dir, pipeline_config["steps"], target_public_body=args.public_body,
                   coverage=coverage, retired=retired)
    if retired:
        # Not an error: these bodies exist in find_public_bodies but are no
        # longer FOI-subject, so disclosure records still naming them are stale
        # and are skipped by the mergers. Surfaced for review, and cleared on
        # the next full crawl once the disclosure steps re-run without them.
        print("Retired bodies still referenced by disclosure steps (stale records skipped):")
        for step_name in sorted(retired):
            print(f"  {step_name}: {retired[step_name]}")
    output = {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
        "public_bodies": bodies,
    }
    write_json(output_path, output)
    write_status(step_dir, len(bodies))

    if args.public_body is None:
        coverage_report = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "canonical_body_count": len(bodies),
            "steps": coverage,
        }
        write_json(step_dir / "coverage.json", coverage_report)
        print(format_coverage_summary(coverage, len(bodies)))

    repo_root = pipelines_dir.parent
    public_path = write_public_output(output, repo_root)
    disclosure_path = write_disclosure_files_output(steps_dir, repo_root)
    foi_disclosures_path = write_foi_disclosures_output(steps_dir, repo_root)
    publish_public_artifacts(repo_root, bodies, scoped=args.public_body is not None)
    foi_summary = build_foi_forms(repo_root) if foi_disclosures_path else None

    print(f"Wrote {len(bodies)} public bodies to {output_path}")
    print(f"Wrote public data to {public_path}")
    if disclosure_path:
        print(f"Wrote disclosure files to {disclosure_path}")
    if foi_disclosures_path and foi_summary:
        print(f"Wrote FOI disclosures to {foi_disclosures_path} "
              f"and built combined forms ({foi_summary['total_rows']} rows)")
    if args.public_body is not None:
        print("Note: scoped export is derived/best-effort; run a full pipeline before publishing public/ artifacts.",
              file=sys.stderr)


if __name__ == "__main__":
    main()
