#!/usr/bin/env python3
import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from lib.cli_utils import add_common_args
from lib.file_utils import read_json, write_json, write_status

from steps.fetch_listings.process import default_fetch

STEP_NAME = "apply_exclusion_rules"
_GOV_IE_HOSTS = {"gov.ie", "www.gov.ie"}
_FILE_RE = re.compile(r"\.(pdf|docx?|xlsx?|pptx?|csv|zip)$", re.I)
_AA_RE = re.compile(r"\bappropriate assessments?\b", re.I)
_AA_RECORD_RE = re.compile(r"\b(determinations?|screenings?)\b", re.I)
_GUIDANCE_RE = re.compile(r"\b(guidance|guidelines?|practice note|circular)\b", re.I)


def _is_appropriate_assessment_record(title: str) -> bool:
    return bool(_AA_RE.search(title) and _AA_RECORD_RE.search(title)
                and not _GUIDANCE_RE.search(title))


def _is_gov_ie_page(url: str) -> bool:
    parts = urlsplit(url)
    return parts.hostname in _GOV_IE_HOSTS and not _FILE_RE.search(parts.path)


def _page_has_pdf(html: bytes, url: str) -> bool:
    main = BeautifulSoup(html, "html.parser").find("main")
    if main is None:
        raise ValueError("page has no main region")
    return any(
        urlsplit(urljoin(url, link["href"].strip())).path.lower().endswith(".pdf")
        for link in main.find_all("a", href=True)
    )


def apply_exclusion_rules(candidates: list, fetch_fn=None) -> tuple:
    """Tag new candidates that a rule excludes; never drop a row.

    A page that cannot be checked is kept and logged, not excluded.
    """
    fetch_fn = fetch_fn or default_fetch
    results, errors = [], []
    for candidate in candidates:
        row = {**candidate, "auto_exclusion": None}
        results.append(row)
        if row.get("match_status") != "new":
            continue
        url = row["url"]
        if _is_appropriate_assessment_record(row.get("title_as_listed") or ""):
            row["auto_exclusion"] = {
                "rule": "appropriate_assessment",
                "reason": "Appropriate Assessment screening or determination, "
                          "not a policy",
            }
        elif _is_gov_ie_page(url):
            try:
                has_pdf = _page_has_pdf(fetch_fn(url), url)
            except Exception as e:
                errors.append({
                    "step": STEP_NAME,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "error_type": "DocumentCheckFailed",
                    "error_message": f"Could not check page for a PDF: "
                                     f"{type(e).__name__}: {e}",
                    "context": {"candidate_id": row.get("candidate_id"), "url": url,
                                "title_as_listed": row.get("title_as_listed")},
                })
                continue
            if not has_pdf:
                row["auto_exclusion"] = {
                    "rule": "gov_ie_no_pdf",
                    "reason": "gov.ie page has no PDF document",
                }
    return results, errors


def main():
    parser = argparse.ArgumentParser(
        description="Tag candidates that a reviewer-agreed rule excludes"
    )
    add_common_args(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"

    try:
        input_data = read_json(args.input)
    except Exception as e:
        print(f"Fatal: could not read input: {e}", file=sys.stderr)
        sys.exit(1)

    results, errors = apply_exclusion_rules(input_data.get("results", []))
    by_rule = {}
    for row in results:
        if row["auto_exclusion"]:
            rule = row["auto_exclusion"]["rule"]
            by_rule[rule] = by_rule.get(rule, 0) + 1
    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
        "summary": {"candidate_count": len(results), "excluded_by_rule": by_rule},
        "results": results,
    })
    write_json(step_dir / "errors.json", errors)
    write_status(step_dir, len(results))
    print(f"Wrote {len(results)} candidates to {output_path} "
          f"(excluded by rule: {by_rule}; {len(errors)} errors)")


if __name__ == "__main__":
    main()
