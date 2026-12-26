"""Cavan's 2017 log wraps request 17/FOI/5 over two spreadsheet rows."""
import json
from pathlib import Path

STEP_DIR = Path(__file__).parents[1] / "steps" / "extract_disclosures_normalize_header"
URL = ("https://www.cavancoco.ie/file-library/your-council/Freedom-of-information/"
       "Disclosure-Log/disclosure-log-'17.xlsx")


def test_split_ufo_request_is_one_row():
    overrides = json.loads((STEP_DIR / "override.json").read_text())
    [record] = [r for r in overrides if r["file_url"] == URL]
    rows = record["rows"]

    assert rows[4] == [
        "17/FOI/5", "2017-01-09T00:00:00", "UFO sightings or similar incidents by the Council",
        "Journalist", "Granted", "2017-01-24T00:00:00", None, None, None, None,
    ]
    # The second half stays as an empty row so later rows keep their row_id.
    assert rows[5] == []
    assert rows[6][0] == "17/FOI/6"
