"""Tusla's 2021-2023 logs: pdfplumber places their text about a line low, which
moved words between requests and joined rows."""
import json
import re
from collections import Counter
from pathlib import Path

from src.lib import foi_dataset

ROOT = Path(__file__).resolve().parent.parent
STEPS = ROOT / "pipelines/foi_pipeline/steps"
LOG = re.compile(r"://www\.tusla\.ie/uploads/content/(202[123])_FOI_Disclosures_Log\.pdf$")


def _published():
    rows = foi_dataset.load_parts(ROOT / "public/latest/foi-disclosures/bodies")
    return [(m.group(1), r) for r in rows if (m := LOG.search(r["file_url"]))]


def test_both_addresses_of_each_log_are_read_with_pymupdf():
    overrides = json.loads(
        (STEPS / "transform_disclosure_files/extractor_overrides.json").read_text())
    used = [entry["extractor"] for url, entry in overrides.items() if LOG.search(url)]
    assert used == ["pymupdf"] * 6


def test_every_request_has_its_own_row():
    rows = _published()
    assert Counter(year for year, _ in rows) == {"2021": 115, "2022": 127, "2023": 115}
    refs = [(year, r["foi_reference_id"]) for year, r in rows]
    assert len(set(refs)) == len(refs)
    assert not [ref for _, ref in refs if len(re.findall(r"(?:CU|T0|T1|FOI[- ])\d", ref)) > 1]


def test_a_description_starts_where_its_own_cell_does():
    by_ref = {r["foi_reference_id"]: r["request_description"] for _, r in _published()}
    assert by_ref["CU2023002"] == "BIT Implementation Group Minutes"
    assert by_ref["FOI-0002-2022"].startswith("I wish to make a request")
    assert by_ref["FOI-0003-2021"].startswith("A copy of Tusla's full FOI disclosure log")


def test_owner_rulings_on_personal_data():
    by_ref = {r["foi_reference_id"]: r["request_description"] for _, r in _published()}
    assert "as held by [name removed] between" in by_ref["CU2023029"]
    for ref in ("CU2023047", "CU2023073", "CU2023076", "FOI-0106-2021"):
        assert by_ref[ref] is None
    ids = {"54f345091edd", "db0c9aecb5c0", "47e6a3836aa4", "528aa536aad6"}
    topics = json.loads((ROOT / "public/topics.json").read_text(encoding="utf-8"))
    assert not [d for t in topics for d in t["disclosures"]
                if d.get("row_id") in ids and d["request_description"]]
