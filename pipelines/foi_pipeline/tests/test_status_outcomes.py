"""A decision is published only when the cell states one outcome for the whole request."""
import pytest

from lib.status_map import canonicalize_status


@pytest.mark.parametrize("raw", [
    "37(1) – Personal Information",
    "36 (1) - Commercially Sensitive 37(1) – Personal Information",
    "Section 37(1) - Personal Information (mobile, personal email and twitter handles)",
    "37(1) Personal information redacted",
    "non-personal",
    "Fee estimate for non-personal records issued, deposit requested",
])
def test_personal_inside_other_text_is_not_an_outcome(raw):
    assert canonicalize_status(raw) is None


@pytest.mark.parametrize("raw", ["Personal", "PERSONAL", "Personal."])
def test_a_cell_that_says_personal_keeps_it(raw):
    assert canonicalize_status(raw) == "Personal"


@pytest.mark.parametrize("raw", [
    "Some information was granted but not the entirety of the request.",
    "Part 1: Granted. Part 2: Section 15 (1) (a) of the FOI Act invoked as records do not exist.",
    "Parts 1, 2, 4 granted. Part 3: Section 15 (1) (a)",
    "Parts 1 & 3 – Sections 29(1)(a), 30(1)(a), 36(1)(b), 37(1) Parts 2, 4, 5 – Granted",
    "Part 1 - Admin Access Part 2 - Referral",
    "3 records released.  Other record requested not available",
    "Access granted to certain records. Access denied to certain records pursuant to Section 15(1)(a) of the Act.",
    "Granted (for 2017). Section 15(1)(a) – records for earlier years not retained under Data Protection legislation.",
    "Granted No records exist for second part of request",
    "Released all except Geography because Geography consultation was ongoing.",
    "Released info where available and s 15(1)(a) where records did not exist",
    "Withheld Granted",
    "(i) Released                    (ii) Refused under section 15(1)(a) as Ombudsman may only examine complaints",
])
def test_mixed_outcomes_are_left_for_a_reviewer(raw):
    assert canonicalize_status(raw) is None


@pytest.mark.parametrize("raw, expected", [
    ("Part 1 & 2 - Partial Access Granted – Part 3 - Granted", "Part-Granted"),
    ("Part 1, 2: Granted.", "Granted"),
    ("Part A: Decision Granted in Full Part B: Decision Granted in Full", "Granted"),
    ("Granted - 5 records with redactions Clause 31(1)(a) - FOI", "Granted"),
    ("Granted. 1 Record not already in the public domain provided.", "Granted"),
    ("Refused - Records already released; no additional records", "Refused"),
    ("Refused (released previously to same requester)", "Refused"),
    ("37(1)", "Refused"),
])
def test_single_outcomes_are_unchanged(raw, expected):
    assert canonicalize_status(raw) == expected
