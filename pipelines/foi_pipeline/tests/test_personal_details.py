
import pytest

from lib.redaction_key import fingerprint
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
                        {"u": frozenset({fingerprint("mr example")})})
    assert step.redact_rows("u", [["a complaint by Mr Example to SIPO"]]) == [
        ["a complaint by [name removed] to SIPO"]]


IFI_2023 = "https://www.fisheriesireland.ie/sites/default/files/2024-05/ifi-foi-disclosure-log_q1-q4-2023.pdf"


def test_the_address_beside_a_blanked_name_is_removed_from_the_listed_log():
    rows = [["Stays or other periods of residence at Example House,\nCo. Nowhere over the last year."],
            ["Letters to XXXXXXXXX (Example House,\nTownland, Co. Nowhere, A00 XX00) since May."],
            ["periods of\nresidence at Example House in the last year."]]
    assert step.redact_rows(IFI_2023, rows) == [
        ["Stays or other periods of residence at [personal details removed] over the last year."],
        ["Letters to XXXXXXXXX ([personal details removed]) since May."],
        ["periods of\nresidence at [personal details removed] in the last year."]]


def test_a_whole_cell_that_is_a_house_address_is_removed_from_the_listed_log():
    url = ("https://monaghan.ie/corporateservices/wp-content/uploads/sites/9/2026/09/"
           "Copy-of-Copy-of-disclosure-log-2025A.xlsx")
    rows = [["25/FOI/99", "12 Elmfield, Mill Road Monaghan"],
            ["25/FOI/98", "Works on the Mill Road Monaghan"]]
    assert step.redact_rows(url, rows) == [
        ["25/FOI/99", "[personal details removed]"],
        ["25/FOI/98", "Works on the Mill Road Monaghan"]]


def test_an_eircode_is_removed_from_the_listed_log():
    url = ("https://www.rsa.ie/docs/default-source/about/freedom-of-information/2023/"
           "2nd-quarter-2023.pdf?sfvrsn=40029ae9_3")
    rows = [["FOI-2023-1", "Fines at Townland Letterkenny Co Donegal A65F4E2, on 21.04.2023"]]
    assert step.redact_rows(url, rows)[0][1] == (
        "Fines at Townland Letterkenny Co Donegal [personal details removed], on 21.04.2023")


def test_the_step_checks_the_key_before_any_download(monkeypatch, tmp_path):
    def no_key():
        raise RuntimeError("no redaction key")

    monkeypatch.setattr(step, "require_key", no_key)
    monkeypatch.setattr(step, "DisclosureFileCache", lambda *a: pytest.fail("work began"))
    with pytest.raises(RuntimeError, match="no redaction key"):
        step.process({"results": []}, tmp_path, writer=None)
    assert list(tmp_path.iterdir()) == []
