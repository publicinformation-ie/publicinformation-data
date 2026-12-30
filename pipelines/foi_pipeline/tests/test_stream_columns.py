"""An extractor override can give camelot_stream the column boundaries it misses."""
import json

import pymupdf
import pytest

from steps.transform_disclosure_files.candidates import camelot_stream_columns
from steps.transform_disclosure_files.process import _load_extractor_overrides


def write(step_dir, entry):
    (step_dir / "extractor_overrides.json").write_text(json.dumps({"https://x/y.pdf": entry}))


def test_positions_are_loaded_for_camelot_stream(tmp_path):
    write(tmp_path, {"extractor": "camelot_stream", "positions": [100, 280], "reason": "r"})
    assert _load_extractor_overrides(tmp_path) == {"https://x/y.pdf": ("camelot_stream", [100, 280])}


@pytest.mark.parametrize("positions", [[], [280, 100], ["100"]])
def test_positions_must_be_increasing_numbers(tmp_path, positions):
    write(tmp_path, {"extractor": "camelot_stream", "positions": positions, "reason": "r"})
    with pytest.raises(ValueError, match="positions"):
        _load_extractor_overrides(tmp_path)


def test_positions_split_columns_that_run_together():
    pytest.importorskip("cv2", reason="camelot needs opencv (absent in CI)")
    doc = pymupdf.open()
    page = doc.new_page()
    rows = [("Ref", "Description"), ("R1924", "Plant hire"), ("R1923", "Pond records"),
            ("R1922", "Test results")]
    for i, (ref, text) in enumerate(rows):
        y = 100 + 20 * i
        page.insert_text((50, y), ref, fontsize=9)
        page.insert_text((80, y), text, fontsize=9)
    candidate = camelot_stream_columns(doc.tobytes(), [77])
    assert candidate is not None
    assert candidate.name == "camelot_stream"
    assert candidate.rows == [list(r) for r in rows]
