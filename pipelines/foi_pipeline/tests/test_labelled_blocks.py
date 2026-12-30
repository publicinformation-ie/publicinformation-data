"""A log printed as labelled blocks, one per request (National Gallery)."""
import json

import fitz
import pytest

from steps.transform_disclosure_files.candidates import labelled_blocks
from steps.transform_disclosure_files.process import _load_extractor_overrides

SPEC = {"extractor": "labelled_blocks", "labels": ["Reference", "Date of Request", "Description"],
        "pages": [2, 3], "end": "B Reports", "footer": "Updated June 2026", "reason": "x"}


def _pdf(*pages):
    doc = fitz.open()
    for lines in pages:
        page = doc.new_page()
        for i, line in enumerate(lines):
            page.insert_text((50, 60 + 20 * i), line, fontsize=10)
    return doc.tobytes()


def test_blocks_become_rows_across_pages():
    pdf = _pdf(
        ["Reference: not on these pages"],
        ["Intro text", "2025", "Reference: F1", "Date of Request: 2 May 2025", "Description:",
         "First line", "second line.", "Reference: F2", "2", "Updated June 2026"],
        ["Date of Request: 3 May 2025", "Description:", "Records from", "2024", "2024",
         "Reference: F3", "Date of Request: 4 May 2025", "Description: inline", "B Reports", "other"],
    )
    cand = labelled_blocks(pdf, SPEC)
    assert cand.rows == [
        SPEC["labels"],
        ["F1", "2 May 2025", "First line\nsecond line."],
        ["F2", "3 May 2025", "Records from\n2024"],
        ["F3", "4 May 2025", "inline"],
    ]


@pytest.mark.parametrize("lines", [
    ["Reference: F1", "Decision: Granted", "Description:", "x"],
    ["Reference: F1", "Date of Request: 2 May 2025", "Description:"],
])
def test_a_block_laid_out_otherwise_is_an_error(lines):
    with pytest.raises(ValueError):
        labelled_blocks(_pdf([], lines, []), SPEC)


def test_loader(tmp_path):
    (tmp_path / "extractor_overrides.json").write_text(json.dumps({"u": SPEC}))
    assert _load_extractor_overrides(tmp_path)["u"] == SPEC
    (tmp_path / "extractor_overrides.json").write_text(json.dumps({"u": {**SPEC, "pages": [3]}}))
    with pytest.raises(ValueError):
        _load_extractor_overrides(tmp_path)


def test_a_value_that_wraps_stays_in_its_column():
    pdf = _pdf([], ["Reference: F1", "Date of Request: 2 May", "2025", "Description: x"], [])
    assert labelled_blocks(pdf, SPEC).rows[1] == ["F1", "2 May 2025", "x"]
