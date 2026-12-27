"""All names, numbers and dates here are invented."""
import json

import pytest

from src.lib.redact_personal import PLACEHOLDER, redact_personal, redact_personal_csv, redact_personal_json


@pytest.mark.parametrize("text", [
    "All information about Ann Example, Date of Birth 1/2/1950, PPSN 1234567T, 1 Main Street",
    "Records on my son\nD.O.B is 3rd March, 1990. Last known address",
    "Client: A Example\nDOB: 04 April 1980\nRoad accident",
    "PPS No. 1234567TA", "PPS Number: 1234567 T", "date of birth: 01.02.1950",
])
def test_cell_with_personal_details_is_removed(text):
    assert redact_personal(text) == PLACEHOLDER


@pytest.mark.parametrize("text", [
    "The number of PPS numbers issued in 2021", "Policy on PPSN 2019 review",
    "Women born before 1 September 1946", "Rank, Name; DOB; address at date of discharge",
    "confirm the date of birth of person X ? 01/02/2019", "PPS numbers 2020 to 2021",
])
def test_requests_about_the_subject_are_kept(text):
    assert redact_personal(text) == text


def test_json_source_keeps_its_layout():
    source = '{\n  "a": ["DOB:\\n1 May 1970 said \\"x\\"", "Granted"],\n  "b": 1\n}\n'
    out = redact_personal_json(source)
    assert out == source.replace('DOB:\\n1 May 1970 said \\"x\\"', PLACEHOLDER)
    assert json.loads(out)["a"][1] == "Granted"


def test_details_split_over_two_json_strings_are_not_joined():
    source = '["the date of birth", "01/02/2019"]'
    assert redact_personal_json(source) == source


def test_only_the_table_cell_goes_from_cached_ocr():
    """A cached OCR document is one JSON string holding Markdown tables."""
    source = '{"markdown": "| 1 | My son\\\\nDOB: 1 May 1970 | Granted |\\\\n| 2 | Roads | Refused |"}'
    assert redact_personal_json(source, cell_edges='"|') == (
        '{"markdown": "| 1 |' + PLACEHOLDER + '| Granted |\\\\n| 2 | Roads | Refused |"}')


def test_only_the_csv_cell_goes():
    source = 'ref,request\r\n1,"My ""son"", A\nDOB: 1 May 1970"\r\n2,DOB 1 May 1970\r\n3,Roads\r\n'
    assert redact_personal_csv(source) == f"ref,request\r\n1,{PLACEHOLDER}\r\n2,{PLACEHOLDER}\r\n3,Roads\r\n"
