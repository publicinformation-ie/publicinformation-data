import hashlib

from steps.transform_disclosure_files import process as step

AAI = "https://aai.gov.ie/en/media/238/download?inline"


def test_a_relatives_life_dates_and_home_are_removed_from_the_listed_log():
    rows = [["FOI 1", "Personal",
             "Medical Records of grandfather (01/02/1801 -\n03/04/1890) from St Example,\nTown Home.", "Granted"]]
    assert step.redact_rows(AAI, rows)[0][2] == (
        "Medical Records of grandfather [personal details removed] from [personal details removed].")


def test_other_logs_keep_their_dates():
    text = "Records of the home (01/02/1801 - 03/04/1890) from St Example."
    assert step.redact_rows("u", [[text]]) == [[text]]


def test_a_listed_surname_is_removed_with_its_title(monkeypatch):
    monkeypatch.setattr(step, "NAMED_PEOPLE",
                        {"u": frozenset({hashlib.sha256(b"mr example").hexdigest()})})
    assert step.redact_rows("u", [["a complaint by Mr Example to SIPO"]]) == [
        ["a complaint by [name removed] to SIPO"]]
