"""HTML logs after the transform step: canonical records, ids, redactions and the whole run."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from lib.column_map import compute_row_id
from lib.file_utils import IncrementalWriter
from lib.html_log_tables import FIELD_LABELS, extract_page, html_row_id, key_rows, page_cache_path
from steps.extract_disclosures_canonicalize import process as canonicalize
from steps.extract_disclosures_detect_header_row.process import process as detect_header
from steps.extract_disclosures_normalize_header.process import process as normalize_header
from steps.extract_disclosures_split_combined_columns.process import split_file

REPO = Path(__file__).resolve().parents[3]
sys.path.append(str(REPO))
from scripts import foi_replay_common as replay  # noqa: E402
from src.lib.redaction_testing import require_real_key  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures" / "html_logs"
GNI_URL = "https://www.gasnetworks.ie/about/model-publication-scheme/disclosure-log"

REF, RECEIVED, DESC, DECISION = (FIELD_LABELS[f] for f in (
    "foi_reference_id", "date_received", "request_description", "decision_status"))


def html_item(header, rows, keys, url=GNI_URL, **extra):
    return {"public_body_id": 1349, "name": "GNI", "file_url": url, "file_type": "html",
            "rows": [header, *rows], "row_keys": [None, *keys], **extra}


# 5.1 ---------------------------------------------------------------------

SPARSE = html_item([REF, RECEIVED, DECISION, DESC, "Notes"],
                   [["F1", None, None, "Minutes", None], ["F2", "01/02/2024", "Granted", "Contracts", "x"]],
                   ["ref:f1", "ref:f2"])


def through(step, item, tmp_path, *args):
    writer = IncrementalWriter(tmp_path / "output.json", "step", key_field="file_url", force=True)
    step({"results": [item]}, *args, writer)
    return writer.results[0]


def test_sparse_first_row_is_not_merged_into_the_header(tmp_path):
    detected = through(detect_header, SPARSE, tmp_path, tmp_path)
    assert detected["header_row_idx"] == 0
    out = through(normalize_header, detected, tmp_path, tmp_path)
    assert out == {**SPARSE, "header_row_idx": 0}


def test_html_columns_are_not_split():
    """A decision cell with a spreadsheet day number must not become a new column."""
    item = html_item([RECEIVED, DESC], [["44328", "Minutes"], ["1 May 2024", "Contracts"]],
                     ["content:a", "content:b"], header_row_idx=0)
    assert split_file(item) == (item, [])


# 5.2 ---------------------------------------------------------------------

def test_row_id_comes_from_the_row_key():
    records, errors, _ = canonicalize.canonicalize_file({**SPARSE, "header_row_idx": 0})
    assert [r["row_id"] for r in records] == [html_row_id(GNI_URL, k) for k in ("ref:f1", "ref:f2")]


@pytest.mark.parametrize("keys", [None, [None, "ref:f1"], [None, "a", "b", "c"]])
def test_keys_that_do_not_match_the_rows_stop_the_run(keys):
    with pytest.raises(ValueError, match="row_keys"):
        canonicalize.canonicalize_file({**SPARSE, "row_keys": keys, "header_row_idx": 0})


def test_other_files_keep_their_positional_ids():
    item = {**SPARSE, "file_type": "xlsx", "header_row_idx": 0, "file_url": "https://x.ie/log.xlsx"}
    records, _, _ = canonicalize.canonicalize_file(item)
    assert [r["row_id"] for r in records] == [compute_row_id(item["file_url"], i) for i in (1, 2)]


# 5.3 ---------------------------------------------------------------------

GNI = {"action": "extract", "page_url": GNI_URL, "identity": "reference",
       "columns": {"Status": None, "Request Outcome": "decision_status", "Date": "decision_date",
                   "Target Completion Date": None, "Clock Started": None, "FOI Type": None}}


def gni_records(fixture):
    page = extract_page((FIXTURES / fixture).read_text(encoding="utf-8"), GNI)
    rows, keys, _ = key_rows(page.header, page.rows, "reference")
    records, _, _ = canonicalize.canonicalize_file(html_item(page.header, rows, keys, header_row_idx=0))
    return records


def test_redaction_follows_its_row_down_the_page(monkeypatch):
    before = {r["foi_reference_id"]: r for r in gni_records("gni_20250715111046.html")}
    target = before["GNI-FOIR-57"]
    redactions = {target["row_id"]: {"field": "request_description", "file_url": GNI_URL, "reason": "x"}}
    monkeypatch.setattr(canonicalize, "_REDACTIONS", redactions)
    after = gni_records("gni.html")
    [record] = [r for r in after if r["foi_reference_id"] == "GNI-FOIR-57"]
    assert record["row_id"] == target["row_id"] and record["request_description"] is None
    canonicalize.check_redactions(after, {GNI_URL})  # matched


@pytest.mark.parametrize("input_urls", [{GNI_URL}, None])
def test_redaction_that_matches_nothing_stops(monkeypatch, input_urls):
    monkeypatch.setattr(canonicalize, "_REDACTIONS", {
        "000000000000": {"field": "request_description", "file_url": GNI_URL, "reason": "x"}})
    with pytest.raises(ValueError, match="000000000000"):
        canonicalize.check_redactions(gni_records("gni.html"), input_urls)


def test_scoped_run_ignores_redactions_of_other_pages(monkeypatch):
    monkeypatch.setattr(canonicalize, "_REDACTIONS", {
        "000000000000": {"field": "request_description", "file_url": "https://other.ie/", "reason": "x"},
        "111111111111": {"field": "requester_type", "reason": "an entry without file_url"}})
    canonicalize.check_redactions([], {GNI_URL})


# The pipeline as a user runs it, on a copy of the code --------------------

def entry(page_url, identity, **extra):
    return {"action": "extract", "page_url": page_url, "identity": identity, **extra}


CCPC = "https://www.ccpc.ie/about-us/corporate-information/governance/freedom-of-information"
DPC = "https://www.dataprotection.ie/en/freedom-information-disclosure-log-"
PHECC_URL = "https://phecc.ie/freedom-of-information-foi-publication-scheme/"

ENTRIES = {
    1349: GNI,
    1156: entry(CCPC, "content", year_page_pattern="/foi-disclosure-log-"),
    1238: entry("https://www.dcu.ie/foi/freedom-information-disclosure-logs", "reference"),
    1782: entry("https://www.dataprotection.ie/en/about/corporate-governance/freedom-information/"
                "freedom-information-disclosure-log", "content",
                year_page_pattern="freedom-information-disclosure-log[-/]20"),
    1469: entry("https://loetb.ie/organisation-support-development/corporate-services/"
                "freedom-of-information/foi-publication-scheme/foi-disclosure-log/", "reference",
                columns={"Granted / Refused": "decision_status"}),
    1298: entry("https://www.fiosru.ie/compliance/publication-scheme/", "reference",
                year_page_pattern="/foi-disclosure-log-"),
    1152: entry("https://crr.ie/corporate-governance", "reference"),
    1643: entry(PHECC_URL, "content"),
}

PAGES = {
    "gni.html": (1349, GNI_URL),
    "ccpc_2025.html": (1156, f"{CCPC}/foi-disclosure-log-2025"),
    "ccpc_2026-q1.html": (1156, f"{CCPC}/foi-disclosure-log-2026-q1"),
    "dcu.html": (1238, ENTRIES[1238]["page_url"]),
    "dpc_2022.html": (1782, f"{DPC}2022"),
    "dpc_2023.html": (1782, f"{DPC}2023"),
    "loetb.html": (1469, ENTRIES[1469]["page_url"]),
    "fiosru.html": (1298, "https://www.fiosru.ie/compliance/publication-scheme/foi-disclosure-log-2024/"),
    "crr.html": (1152, ENTRIES[1152]["page_url"]),
    "phecc.html": (1643, PHECC_URL),
}


class Tree:
    """A copy of the working tree's pipeline with the fixtures as saved pages."""

    def __init__(self, root: Path, pages: dict):
        self.pipeline = replay.make_tree(replay.WORKTREE, root) / replay.PIPELINE
        self.steps = self.pipeline / "steps"
        self.env = {**os.environ, "PYTHONPATH": str(root / "src")}
        config = json.loads((self.pipeline / "pipeline.json").read_text())["steps"]
        for step in config[config.index("transform_disclosure_files"):]:
            (self.steps / step / "output.json").unlink(missing_ok=True)
        # Real manual records would join the fixture rows
        (self.steps / "transform_disclosure_files" / "override.json").unlink(missing_ok=True)
        (self.steps / "find_disclosure_files" / "html_logs.json").write_text(
            json.dumps({str(k): v for k, v in ENTRIES.items()}))
        cache = self.steps / "verify_disclosure_files" / "cache"
        cache.mkdir(parents=True, exist_ok=True)
        records = []
        for name, (body, url) in pages.items():
            page_cache_path(cache, url).write_bytes((FIXTURES / name).read_bytes())
            records.append({"public_body_id": body, "name": name, "disclosure_page_url": url,
                            "file_url": url, "file_type": "html", "link_text": "",
                            "verification_status": "verified", "verification_signal": "html_listed"})
        (self.steps / "verify_disclosure_files" / "output.json").write_text(
            json.dumps({"results": records}))
        (self.steps / "verify_disclosure_files" / "dirty_ids.json").unlink(missing_ok=True)

    def run(self, *args, check=True):
        require_real_key()
        result = subprocess.run(
            [sys.executable, str(self.pipeline / "process.py"), str(self.pipeline),
             "--from", "transform_disclosure_files", "--to", "extract_disclosures_deduplicate",
             "--stop-on-error", *args], env=self.env, capture_output=True, text=True)
        if check:
            assert result.returncode == 0, result.stdout + result.stderr
        return result

    def output(self, step):
        return json.loads((self.steps / step / "output.json").read_text())["results"]

    def errors(self, step):
        return json.loads((self.steps / step / "errors.json").read_text())


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    tree = Tree(tmp_path_factory.mktemp("html_all"), PAGES)
    tree.run("--force")
    return tree


# 5.4 ---------------------------------------------------------------------

COUNTS = {1349: 143, 1156: 63, 1238: 247, 1782: 20, 1469: 62, 1298: 49, 1152: 44, 1643: 19}


def test_row_counts_and_unique_ids(published):
    records = published.output("extract_disclosures_deduplicate")
    counts = {body: sum(r["public_body_id"] == body for r in records) for body in COUNTS}
    assert counts == COUNTS
    # override.json adds other bodies' records to the copy
    ids = [r["row_id"] for r in records if r["public_body_id"] in COUNTS]
    assert len(set(ids)) == len(ids) == sum(COUNTS.values())


# Read by hand from the tables in the fixtures. Each row is found by its reference,
# or by date received and the start of its description; only the listed fields are compared.
J, O, P, B = "Journalist", "Other", "Member of the Public", "Business/Interest Group"


def sample(body, find, received=..., decided=..., requester=..., decision=..., description=...):
    fields = {"date_received": received, "decision_date": decided, "requester_type": requester,
              "decision_status": decision, "request_description": description}
    return body, find, {k: v for k, v in fields.items() if v is not ...}


SAMPLES = [
    sample(1349, "FOI_2025_024", None, None, O, description="Personal Information request."),
    sample(1349, "FOI_2026_001", None, None, O, "Refused"),
    sample(1349, "FOI_2025_07", None, None, J, "Withdrawn", "Information relating to Gas Shrinkage."),
    sample(1349, "GNI-FOIR-57", None, "2021-02-23", B, "Refused", "GNI corr with Predator Oil & gas"),
    sample(1349, "GNI-FOIR11", None, "2015-10-22", B, "Part-Granted", "Personal records"),
    sample(1156, ("2025-01-06", "Copies of any correspondence between the CCPC and Temu"),
           decided="2025-02-11", requester=B, decision="Part-Granted"),
    sample(1156, ("2025-02-21", "The date range for this request is 01/01/2021"),
           decided="2025-03-20", requester=J, decision="Part-Granted"),
    sample(1156, ("2025-06-04", "Records concerning a complaint lodged in Poland"),
           decided="2025-06-12", requester=O, decision="Refused"),
    sample(1156, ("2025-12-15", "Records relating to the CCPC’s Phase 1"), decided=None, requester=O),
    sample(1156, ("2026-01-02", "Copies of all correspondence in all formats between Muintir Na Tire"),
           decided="2026-01-16", requester=O, decision="Refused"),
    sample(1156, ("2026-03-05", "Correspondence issued by the CCPC to Minister Otto Fairweather"),
           decided="2026-04-07", requester=J, decision="Part-Granted"),
    sample(1238, "2025.01", "2025-01-15", "2025-02-12", J, "Refused", "Sexual Harrassment cases"),
    sample(1238, "2025.02", "2025-01-21", "2025-02-19", O, "Refused",
           "Information about students in private accommodation"),
    sample(1238, "2024.37", "2024-11-28", "2025-02-11", O, "Part-Granted", "SPHE Course (008)"),
    sample(1238, "2022-13", "2022-03-01", "2022-04-01", J, "Granted"),
    sample(1238, "2020-55", "2020-12-18", "2021-01-18", J, "Granted", "Presidents Expenses"),
    sample(1782, ("2021-12-07", "Breakdown of a series of costs"),
           decided="2022-01-07", requester=J, decision="Granted"),
    sample(1782, ("2022-08-01", "Copy of DPC Risk Register"),
           decided="2022-08-30", requester=J, decision="Granted"),
    sample(1782, ("2022-11-29", "Breakdown of DPC staff salaries"),
           decided="2022-12-23", requester=J, decision="Granted"),
    sample(1782, ("2023-01-03", "A copy of any progress reports"),
           decided="2023-02-01", requester=J, decision="Part-Granted"),
    sample(1782, ("2023-07-12", "Records concerning provision of email services"),
           decided="2023-08-10", requester="Individual", decision="Part-Granted"),
    sample(1782, ("2023-11-28", "Correspondence between DPC and OPW"),
           decided="2023-12-28", requester=J, decision="Part-Granted"),
    sample(1469, "FOI 1 (2015)", None, None, J, "Granted"),
    sample(1469, "FOI 2 (2015)", None, None, P, "Granted",
           "Rates of pay of tutors in Further Education and Training"),
    sample(1469, "FOI 3 (2018)", None, None, P, "Granted", "Documentation in relation to Child Protection"),
    sample(1469, "FOI 04 (2022)", None, None, P,
           description="Information pertaining to potential future spends on ICT equipment."),
    sample(1469, "FOI.003.25", None, None, B, "Refused"),
    sample(1298, "1", "2024-01-10", "2024-01-15", P, "Transferred", "Information relating to Garda file"),
    sample(1298, "2", "2024-02-01", "2024-02-06", None, "Refused"),  # "Garda" is withheld
    sample(1298, "12", "2024-04-16", "2024-04-16", None, "Refused"),  # "(Complainant)" is withheld
    sample(1298, "25", "2024-07-03", "2024-07-31", P, "Refused",
           "Information relating to Translation Services"),
    sample(1298, "37", "2024-09-30", "2024-10-24", None, "Refused"),
    sample(1298, "49", "2024-12-20", "2024-12-24", None, "Refused"),
    # The page prints "05/10/ 2026": not a date the pipeline reads, so left empty and logged
    sample(1152, "FOI260929", "2026-09-29", None, J, "Withdrawn"),
    sample(1152, "FOI250630", "2025-06-30", "2025-07-24", B, "Withdrawn"),
    sample(1152, "FOI230824", "2023-08-24", "2023-09-19", J, "Part-Granted"),
    sample(1152, "FOI211105", "2021-11-05", "2021-12-01", P, "Granted"),
    sample(1152, "FOI170403", "2017-04-03", "2017-05-04", J, "Granted"),
    sample(1643, ("2022-06-20", "Details of CCTV cameras"), decided="2022-06-27", requester=O,
           decision="Granted"),
    sample(1643, ("2022-10-04", "Documentation created by PHECC Panel"), decided="2022-10-28",
           requester="Client", decision="Granted"),
    sample(1643, ("2022-12-12", "Information regarding current print equipment"),
           decided="2022-12-14", requester=O, decision="Granted"),
    sample(1643, ("2023-02-02", "Queries related to FTP Committee"), decided="2023-03-01",
           requester=None, decision="Granted"),  # "Client*" is withheld
    sample(1643, ("2025-05-26", "Details of complaints upheld"), decided="2025-06-16", requester=J,
           decision="Granted"),
]


@pytest.mark.parametrize("body, find, expected", SAMPLES, ids=[f"{s[0]}-{s[1]}"[:40] for s in SAMPLES])
def test_hand_checked_row(published, body, find, expected):
    records = [r for r in published.output("extract_disclosures_deduplicate")
               if r["public_body_id"] == body]
    if isinstance(find, str):
        matches = [r for r in records if r["foi_reference_id"] == find]
    else:
        matches = [r for r in records if r["date_received"] == find[0]
                   and str(r["request_description"]).startswith(find[1])]
    assert len(matches) == 1
    assert {k: matches[0][k] for k in expected} == expected


# 4.5 the documented release of a held page --------------------------------

def test_documented_commands_review_and_release_a_held_page(tmp_path):
    tree = Tree(tmp_path, {"phecc.html": (1643, PHECC_URL)})
    scoped = ("--public-body", "1643")
    tree.run(*scoped)
    [first] = tree.output("transform_disclosure_files")

    html = (FIXTURES / "phecc.html").read_text(encoding="utf-8")
    old, new = "Details of CCTV cameras", "Details of all CCTV cameras"
    assert html.count(old) == 1
    page_cache_path(tree.steps / "verify_disclosure_files" / "cache", PHECC_URL).write_text(
        html.replace(old, new), encoding="utf-8")
    tree.run(*scoped)
    [held] = tree.output("transform_disclosure_files")
    assert held == {**first, "held": True}
    [error] = [e for e in tree.errors("transform_disclosure_files") if e["error_type"] == "HtmlLogHeld"]
    [missing], [added] = error["context"]["missing"], error["context"]["new"]
    assert added["description"].startswith(new)

    config = tree.steps / "find_disclosure_files" / "html_logs.json"
    entries = json.loads(config.read_text())
    entries["1643"]["row_aliases"] = {added["key"]: missing["key"]}
    config.write_text(json.dumps(entries))
    tree.run(*scoped)
    [released] = tree.output("transform_disclosure_files")
    assert "held" not in released and released["row_keys"] == first["row_keys"]
    assert not tree.errors("transform_disclosure_files")
    records = tree.output("extract_disclosures_deduplicate")
    [record] = [r for r in records if r["row_id"] == html_row_id(PHECC_URL, missing["key"])]
    assert record["request_description"].startswith(new) and len(records) == 19


def test_unmatched_redaction_stops_the_run(tmp_path):
    tree = Tree(tmp_path, {"phecc.html": (1643, PHECC_URL)})
    path = tree.steps / "extract_disclosures_canonicalize" / "redactions.json"
    redactions = json.loads(path.read_text())
    redactions["000000000000"] = {"field": "request_description", "file_url": PHECC_URL, "reason": "x"}
    path.write_text(json.dumps(redactions))
    result = tree.run("--public-body", "1643", check=False)
    assert result.returncode != 0 and "000000000000" in result.stdout + result.stderr
    assert not (tree.steps / "extract_disclosures_canonicalize" / "output.json").exists()


def test_withheld_decision_is_a_known_issue_on_the_row():
    item = html_item([REF, DECISION, DESC], [["F1", None, "Minutes"], ["F2", "Granted", "Invoices"]],
                     ["ref:f1", "ref:f2"], header_row_idx=0, withheld_decision_keys=["ref:f1"])
    records, _, _ = canonicalize.canonicalize_file(item)
    assert [r["known_issues"] for r in records] == [
        [{"field": "decision_status", "issue_type": "HtmlDecisionWithheld"}], []]
    assert records[0]["decision_status"] is None
