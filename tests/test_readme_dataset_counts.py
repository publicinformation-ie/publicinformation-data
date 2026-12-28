"""Pin root README dataset record counts to csv-module row counts.

`wc -l` is not a record count: quoted fields contain embedded newlines
(foi-disclosures is off by 2,112 lines). This test parses properly so the
published numbers cannot regress to line counts again.
"""

import csv
import json
import re
from pathlib import Path

from src.lib.foi_dataset import load_parts

REPO_ROOT = Path(__file__).resolve().parent.parent
README = REPO_ROOT / "README.md"

# dataset label in the README table -> (slug, primary CSV). The primary CSV
# is the table a reader means by "records" for multi-table datasets.
PRIMARY = {
    "Public Bodies": ("public-bodies", "public-bodies.csv"),
    "FOI Disclosures": ("foi-disclosures", "foi-disclosures.csv"),
    "FOI Request Files": ("foi-request-files", "foi-request-files.csv"),
    "Who Does What": ("who-does-what", "who-does-what.csv"),
    "data.gov.ie Links": ("data-gov-ie-links", "data-gov-ie-links.csv"),
    "datacatalogue.gov.ie Links": ("datacatalogue-gov-ie-links", "datacatalogue-gov-ie-links.csv"),
    "lobbying.ie Links": ("lobbying-ie-links", "lobbying-ie-links.csv"),
    "Department Units": ("department-units", "units.csv"),
    "Staff Numbers": ("staff-numbers", "staff-numbers.csv"),
    "Public Body Actions": ("public-body-actions", "actions.csv"),
    "Motions": ("motions", "motions.csv"),
    "Transport Policies": ("transport-policies", "transport-policies.csv"),
    "Consultation Feeds": ("consultation-feeds", "consultation-feeds.csv"),
    "Active Travel Allocations": ("active-travel-allocations", "active-travel-allocations.csv"),
    "SPC Meetings": ("spc-meetings", "meetings.csv"),
    "Transport RACI": ("transport-raci", "rows.csv"),
}


def _csv_records(slug: str, basename: str) -> int:
    if slug == "foi-disclosures":
        # The CSV is a built (uncommitted) form; count the committed per-body rows.
        return len(load_parts(REPO_ROOT / "public" / "latest" / slug / "bodies"))
    if slug == "motions":
        # The CSV is a built (uncommitted) form; count the committed per-council rows.
        total = 0
        for path in sorted((REPO_ROOT / "public/latest/motions/bodies").glob("*.csv")):
            with path.open(newline="", encoding="utf-8") as fh:
                total += sum(1 for _ in csv.DictReader(fh))
        return total
    path = REPO_ROOT / "public" / "latest" / slug / basename
    with path.open(newline="", encoding="utf-8") as fh:
        return sum(1 for _ in csv.DictReader(fh))


def test_readme_record_counts_match_primary_csvs():
    text = README.read_text(encoding="utf-8")
    for label, (slug, basename) in PRIMARY.items():
        match = re.search(rf"\| {re.escape(label)} \| \S+ \| ([\d,]+) \|",
                          text)
        assert match, f"README table row missing for {label}"
        claimed = int(match.group(1).replace(",", ""))
        assert claimed == _csv_records(slug, basename), (
            f"{label}: README claims {claimed}, "
            f"{slug}/{basename} has {_csv_records(slug, basename)} records")


# ---- stated dataset count, table rows and marked count claims ----

PUBLIC = REPO_ROOT / "public"
MARKER = re.compile(r"<!-- count:([a-z0-9_]+) -->([\d,]+)<!-- /count -->")
ANY_MARKER = re.compile(r"<!-- count:([^ >]*) -->")
ROW_SLUG = re.compile(r"^\| [^|]+ \| [^|]+ \| [\d,]+ \| \[`public/latest/([a-z0-9-]+)/README\.md`\]", re.M)


def _status_ids(root: Path = REPO_ROOT) -> list[str]:
    return [d["id"] for d in json.loads((root / "public/status.json").read_text(encoding="utf-8"))["datasets"]]


def _rows(path: Path, name: str) -> list[dict]:
    with (path / name).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


# name -> function over the committed public/ data (design D9)
COUNTS = {
    "datasets": lambda root: len(_status_ids(root)),
    "public_bodies_with_website": lambda root: sum(1 for r in _rows(root / "public/latest/public-bodies", "public-bodies.csv") if r["website"]),
    "public_bodies_crawled": lambda root: sum(1 for r in _rows(root / "public/latest/public-bodies", "public-bodies.csv") if r["website_url_status"]),
    "action_observations": lambda root: len(_rows(root / "public/latest/public-body-actions", "action-status-observations.csv")),
}


def check_readme_counts(root: Path, readmes: list[Path]) -> list[str]:
    """Problems found in the count markers of `readmes`: unknown names and stale values."""
    problems = []
    for path in readmes:
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(root)
        for name in ANY_MARKER.findall(text):
            if name not in COUNTS:
                problems.append(f"{rel}: unknown count marker '{name}'")
        for name, stated in MARKER.findall(text):
            if name in COUNTS:
                computed = COUNTS[name](root)
                if int(stated.replace(",", "")) != computed:
                    problems.append(f"{rel}: count '{name}' states {stated}, computed {computed}")
    return problems


def check_root_table(text: str, ids: list[str]) -> list[str]:
    rows = ROW_SLUG.findall(text)
    return [f"README table has no row for dataset '{i}'" for i in ids if i not in rows] + [
        f"README table row for '{i}' is not in status.json" for i in rows if i not in ids]


def _readmes(root: Path = REPO_ROOT) -> list[Path]:
    return [root / "README.md", *sorted((root / "public/latest").glob("*/README.md"))]


def test_root_readme_states_the_dataset_count():
    stated = [int(n) for n in re.findall(r"<!-- count:datasets -->(\d+)<!-- /count -->", README.read_text(encoding="utf-8"))]
    assert stated == [len(_status_ids())]


def test_root_readme_table_has_one_row_per_dataset():
    assert check_root_table(README.read_text(encoding="utf-8"), _status_ids()) == []


def test_root_table_check_names_a_missing_dataset():
    text = README.read_text(encoding="utf-8")
    cut = "\n".join(line for line in text.splitlines() if "latest/spc-meetings/README.md" not in line.split("|")[-2:][0])
    assert check_root_table(cut, _status_ids()) == ["README table has no row for dataset 'spc-meetings'"]


def test_marked_counts_match_the_published_data():
    assert check_readme_counts(REPO_ROOT, _readmes()) == []


def test_the_three_known_drift_claims_are_marked():
    for rel, name in (("README.md", "datasets"), ("public/latest/public-bodies/README.md", "public_bodies_crawled"),
                      ("public/latest/public-body-actions/README.md", "action_observations")):
        assert f"<!-- count:{name} -->" in (REPO_ROOT / rel).read_text(encoding="utf-8"), (rel, name)


def test_stale_marker_reports_path_stated_and_computed(tmp_path):
    (tmp_path / "public/latest/public-body-actions").mkdir(parents=True)
    for rel in ("public/status.json", "public/latest/public-body-actions/action-status-observations.csv"):
        (tmp_path / rel).write_bytes((REPO_ROOT / rel).read_bytes())
    readme = tmp_path / "public/latest/public-body-actions/README.md"
    readme.write_text("It has <!-- count:action_observations -->5<!-- /count --> rows.\n", encoding="utf-8")
    assert check_readme_counts(tmp_path, [readme]) == [
        f"public/latest/public-body-actions/README.md: count 'action_observations' states 5, computed {COUNTS['action_observations'](tmp_path)}"]


def test_unknown_marker_fails_instead_of_being_skipped(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("x <!-- count:made_up -->3<!-- /count -->\n", encoding="utf-8")
    assert check_readme_counts(tmp_path, [readme]) == ["README.md: unknown count marker 'made_up'"]
