#!/usr/bin/env python3
"""Turn saved gov.ie pages into the committed, name-free captures.

Pages go in pipelines/departmentunits_pipeline/data/html/ (gitignored):
    departments/<department-slug>/*.html   each department's "Who Does What" page
    roles/<department-slug>/*.html         role pages linked from it
No network access.

Usage: uv run python scripts/capture_department_units.py departments|roles --retrieved YYYY-MM-DD
"""
import argparse
import csv
import json
import sys
from pathlib import Path

from bs4 import BeautifulSoup

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from lib.govie_capture import CaptureError, capture_department_page, capture_role_page  # noqa: E402

PIPELINE = REPO_ROOT / "pipelines/departmentunits_pipeline"
DATA = PIPELINE / "data"
SHORT_NAMES = PIPELINE / "steps/propose_body_links/short_names.json"
BODIES_CSV = REPO_ROOT / "public/latest/public-bodies/public-bodies.csv"
GOVERNANCE_TERMS = [
    "governance", "oversight", "oversee", "oversees", "agency", "agencies",
    "state body", "state bodies", "state board", "state boards", "shareholding", "aegis",
]


def canonical_url(html, path):
    link = BeautifulSoup(html, "html.parser").select_one("link[rel=canonical]")
    if link is None or not link.get("href"):
        raise CaptureError(f"no canonical link: {path}")
    return str(link["href"])


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def role_terms():
    with open(BODIES_CSV, encoding="utf-8") as f:
        bodies = [row["name"] for row in csv.DictReader(f) if not row["name"].startswith("Department of ")]
    short = list(json.loads(SHORT_NAMES.read_text())) if SHORT_NAMES.exists() else []
    return GOVERNANCE_TERMS + bodies + short


def capture_departments(departments, retrieved):
    by_slug = {d["slug"]: d for d in departments}
    for folder in sorted(p for p in (DATA / "html/departments").iterdir() if p.is_dir()):
        pages = sorted(folder.glob("*.html"))
        if folder.name not in by_slug or len(pages) != 1:
            raise CaptureError(f"expected one page for a listed department: {folder}")
        html = pages[0].read_text(encoding="utf-8")
        url = canonical_url(html, pages[0])
        if url != by_slug[folder.name]["page_url"]:
            raise CaptureError(f"{pages[0]} is {url}, not the listed page for {folder.name}")
        write_json(DATA / "captures" / f"{folder.name}.json", capture_department_page(html, url, retrieved))
        print(folder.name)


def capture_roles(retrieved):
    terms = role_terms()
    for folder in sorted(p for p in (DATA / "html/roles").iterdir() if p.is_dir()):
        capture_path = DATA / "captures" / f"{folder.name}.json"
        if not capture_path.exists():
            raise CaptureError(f"no department capture for {folder.name}")
        listed = {b.get("role_url") for b in json.loads(capture_path.read_text())["blocks"]}
        results = []
        for page in sorted(folder.glob("*.html")):
            html = page.read_text(encoding="utf-8")
            url = canonical_url(html, page)
            # Agency role pages sit under other organisations' paths, so check the listing.
            result = capture_role_page(html, url, retrieved, terms)
            if not result["role_url"]:
                print(f"skipped a page whose address names its holder: {folder.name}")
                continue
            if url not in listed:
                raise CaptureError(f"{page} ({url}) is not listed by {folder.name}")
            results.append(result)
        write_json(DATA / "role_pages" / f"{folder.name}.json", sorted(results, key=lambda r: r["role_url"]))
        print(folder.name, len(results))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["departments", "roles"])
    parser.add_argument("--retrieved", required=True, help="date the pages were saved, YYYY-MM-DD")
    args = parser.parse_args()
    if args.what == "departments":
        capture_departments(json.loads((DATA / "departments.json").read_text()), args.retrieved)
    else:
        capture_roles(args.retrieved)


if __name__ == "__main__":
    main()
