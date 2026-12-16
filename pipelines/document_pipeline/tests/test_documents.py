import pytest

from documents import InvalidDocumentRole, load_documents

POLICY_IDS = {"greater-dublin-area-transport-strategy", "national-sustainable-mobility-policy-nsmp"}


def _load(path):
    return load_documents(path, policy_ids=POLICY_IDS)


VALID = """
documents:
  - doc_slug: gda-transport-strategy-2022-2042
    title: "GDA Transport Strategy"
    url: "https://example.org/strategy.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: primary
    publisher: "National Transport Authority"
    public_body_id: 1486
    published_date: "2023-01-19"
"""


def _with_default(text):
    # converter_default is required; fixtures that do not exercise it get one.
    return text if "converter_default" in text else "converter_default: marker\n" + text


def _write(tmp_path, text):
    path = tmp_path / "documents.yml"
    path.write_text(_with_default(text), encoding="utf-8")
    return path


def test_load_documents_returns_one_normalised_record(tmp_path):
    records = _load(_write(tmp_path, VALID))
    assert records == [{
        "policy_id": "greater-dublin-area-transport-strategy",
        "policy_role": "primary",
        "doc_slug": "gda-transport-strategy-2022-2042",
        "title": "GDA Transport Strategy",
        "url": "https://example.org/strategy.pdf",
        "publisher": "National Transport Authority",
        "public_body_id": 1486,
        "published_date": "2023-01-19",
        "role": "plan",
        "reports_on": None,
        "expected_action_count": None,
        "expected_status_counts": None,
        "status_source": None,
        "hold": None,
        "ocr_pages": None,
        "action_table_layout": None,
        "reference_corrections": None,
        "status_annex": None,
        "graphic_pages": None,
        "converter_options": None,
        "table_format": None,
        "converter": "marker",
    }]


def test_load_documents_defaults_optional_fields_to_none(tmp_path):
    text = (
        "documents:\n"
        "  - doc_slug: a-doc\n"
        '    title: "A Doc"\n'
        '    url: "https://example.org/a.pdf"\n    policy_id: greater-dublin-area-transport-strategy\n    policy_role: primary\n'
    )
    (record,) = _load(_write(tmp_path, text))
    assert record["publisher"] is None
    assert record["public_body_id"] is None
    assert record["published_date"] is None
    assert record["reports_on"] is None
    assert record["expected_action_count"] is None
    assert record["expected_status_counts"] is None


@pytest.mark.parametrize("slug", ["Not_A_Slug", "trailing-", "-leading", "has space", ""])
def test_load_documents_rejects_a_malformed_slug(tmp_path, slug):
    text = f'documents:\n  - doc_slug: "{slug}"\n    title: "T"\n    url: "https://e.org/a.pdf"\n    policy_id: greater-dublin-area-transport-strategy\n    policy_role: primary\n'
    with pytest.raises(ValueError, match="doc_slug"):
        _load(_write(tmp_path, text))


def test_load_documents_rejects_a_duplicate_slug(tmp_path):
    text = (
        "documents:\n"
        '  - doc_slug: a-doc\n    title: "One"\n    url: "https://e.org/1.pdf"\n    policy_id: greater-dublin-area-transport-strategy\n    policy_role: primary\n'
        '  - doc_slug: a-doc\n    title: "Two"\n    url: "https://e.org/2.pdf"\n    policy_id: greater-dublin-area-transport-strategy\n    policy_role: primary\n'
    )
    with pytest.raises(ValueError, match="duplicate"):
        _load(_write(tmp_path, text))


def test_load_documents_rejects_a_non_http_url(tmp_path):
    text = 'documents:\n  - doc_slug: a-doc\n    title: "T"\n    url: "ftp://e.org/a.pdf"\n    policy_id: greater-dublin-area-transport-strategy\n    policy_role: primary\n'
    with pytest.raises(ValueError, match="url"):
        _load(_write(tmp_path, text))


def test_load_documents_rejects_a_missing_required_field(tmp_path):
    text = 'documents:\n  - doc_slug: a-doc\n    url: "https://e.org/a.pdf"\n    policy_id: greater-dublin-area-transport-strategy\n    policy_role: primary\n'
    with pytest.raises(ValueError, match="title"):
        _load(_write(tmp_path, text))


def write_yaml(tmp_path, body):
    path = tmp_path / "documents.yml"
    path.write_text(_with_default(body), encoding="utf-8")
    return path


PLAN = """documents:
  - doc_slug: a-plan
    title: "A Plan"
    url: "https://example.ie/a.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: primary
"""


def test_role_defaults_to_plan_when_absent(tmp_path):
    records = _load(write_yaml(tmp_path, PLAN))
    assert records[0]["role"] == "plan"
    assert records[0]["reports_on"] is None
    assert records[0]["expected_action_count"] is None
    assert records[0]["expected_status_counts"] is None


def test_report_resolves_reports_on_to_another_slug(tmp_path):
    path = write_yaml(tmp_path, PLAN + """  - doc_slug: a-report
    title: "A Report"
    url: "https://example.ie/b.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: progress-report
    role: report
    reports_on: a-plan
""")
    records = _load(path)
    assert records[1]["role"] == "report"
    assert records[1]["reports_on"] == "a-plan"


def test_report_without_reports_on_is_fatal(tmp_path):
    path = write_yaml(tmp_path, PLAN + """  - doc_slug: a-report
    title: "A Report"
    url: "https://example.ie/b.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: progress-report
    role: report
""")
    with pytest.raises(InvalidDocumentRole, match="reports_on"):
        _load(path)


def test_report_with_unresolvable_reports_on_is_fatal(tmp_path):
    path = write_yaml(tmp_path, PLAN + """  - doc_slug: a-report
    title: "A Report"
    url: "https://example.ie/b.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: progress-report
    role: report
    reports_on: no-such-plan
""")
    with pytest.raises(InvalidDocumentRole, match="no-such-plan"):
        _load(path)


def test_unknown_role_is_fatal(tmp_path):
    path = write_yaml(tmp_path, """documents:
  - doc_slug: a-plan
    title: "A Plan"
    url: "https://example.ie/a.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: primary
    role: annex
""")
    with pytest.raises(InvalidDocumentRole, match="annex"):
        _load(path)


def test_reports_on_is_rejected_on_a_plan(tmp_path):
    path = write_yaml(tmp_path, """documents:
  - doc_slug: a-plan
    title: "A Plan"
    url: "https://example.ie/a.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: primary
    reports_on: a-plan
""")
    with pytest.raises(InvalidDocumentRole, match="reports_on"):
        _load(path)


def test_expected_counts_are_parsed(tmp_path):
    path = write_yaml(tmp_path, """documents:
  - doc_slug: a-plan
    title: "A Plan"
    url: "https://example.ie/a.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: primary
    expected_action_count: 91
  - doc_slug: a-report
    title: "A Report"
    url: "https://example.ie/b.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: progress-report
    role: report
    reports_on: a-plan
    expected_status_counts:
      Complete: 58
      Delayed: 28
""")
    records = _load(path)
    assert records[0]["expected_action_count"] == 91
    assert records[1]["expected_status_counts"] == {"Complete": 58, "Delayed": 28}


def test_non_integer_expected_action_count_is_rejected(tmp_path):
    path = write_yaml(tmp_path, """documents:
  - doc_slug: a-plan
    title: "A Plan"
    url: "https://example.ie/a.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: primary
    expected_action_count: "ninety-one"
""")
    with pytest.raises(ValueError, match="expected_action_count"):
        _load(path)


def test_non_integer_expected_status_count_value_is_rejected(tmp_path):
    path = write_yaml(tmp_path, """documents:
  - doc_slug: a-report
    title: "A Report"
    url: "https://example.ie/b.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: progress-report
    role: report
    reports_on: a-report
    expected_status_counts:
      Complete: many
""")
    with pytest.raises(ValueError):
        _load(path)


def test_the_real_documents_yml_declares_the_smp_corpus():
    """The corpus is the dataset's whole input; a slug typo here is a silent
    empty dataset rather than a failure, so assert the shape directly."""
    records = {r["doc_slug"]: r for r in load_documents()}
    plan = records["sustainable-mobility-policy-action-plan-2022-2025"]
    assert plan["role"] == "plan"
    assert plan["expected_action_count"] == 91
    reports = [r for r in records.values()
               if r["role"] == "report" and r["reports_on"] == plan["doc_slug"]]
    assert len(reports) == 4
    assert all(r["reports_on"] == plan["doc_slug"] for r in reports)
    assert all(r["public_body_id"] == 1213 for r in reports)
    final = records["sustainable-mobility-policy-action-plan-2022-2025-final-progress-report"]
    # Page 7 of this report publishes its own split: 63.7%/30.8%/5.5% of 91
    # actions.
    assert final["expected_status_counts"] == {"Complete": 58, "Delayed": 28, "Modified": 5}


ENTRY = ('  - doc_slug: {slug}\n    title: "T"\n    url: "https://e.org/{slug}.pdf"\n'
         '    policy_id: {policy}\n    policy_role: {prole}\n{extra}')
NSMP = "national-sustainable-mobility-policy-nsmp"
GDA = "greater-dublin-area-transport-strategy"


def _doc(slug="a-doc", policy=GDA, prole="primary", extra=""):
    return ENTRY.format(slug=slug, policy=policy, prole=prole, extra=extra)


@pytest.mark.parametrize("field", ["policy_id", "policy_role"])
def test_policy_fields_are_required(tmp_path, field):
    text = "documents:\n" + _doc()
    text = "\n".join(l for l in text.splitlines() if field + ":" not in l) + "\n"
    with pytest.raises(ValueError, match=field):
        _load(_write(tmp_path, text))


def test_policy_id_must_exist_in_the_inventory(tmp_path):
    with pytest.raises(ValueError, match="policy_id"):
        _load(_write(tmp_path, "documents:\n" + _doc(policy="not-a-policy")))


def test_policy_role_must_be_a_known_value(tmp_path):
    with pytest.raises(ValueError, match="policy_role"):
        _load(_write(tmp_path, "documents:\n" + _doc(prole="appendix")))


def test_a_report_must_be_a_progress_report_and_vice_versa(tmp_path):
    plan = _doc("plan-doc", NSMP, "action-plan")
    wrong = _doc("rep", NSMP, "action-plan", "    role: report\n    reports_on: plan-doc\n")
    with pytest.raises(InvalidDocumentRole, match="progress-report"):
        _load(_write(tmp_path, "documents:\n" + plan + wrong))
    inverse = _doc("rep", NSMP, "progress-report")      # role defaults to plan
    with pytest.raises(InvalidDocumentRole, match="progress-report"):
        _load(_write(tmp_path, "documents:\n" + plan + inverse))


def test_a_report_must_report_on_a_plan_of_the_same_policy(tmp_path):
    plan = _doc("plan-doc", GDA, "primary")
    rep = _doc("rep", NSMP, "progress-report", "    role: report\n    reports_on: plan-doc\n")
    with pytest.raises(InvalidDocumentRole, match="same policy"):
        _load(_write(tmp_path, "documents:\n" + plan + rep))


def test_the_curated_documents_yml_matches_the_real_inventory():
    records = load_documents()                          # real yml + real inventory
    assert records and all(r["policy_id"] and r["policy_role"] for r in records)


_STATUS_REPORT = PLAN + """  - doc_slug: a-report
    title: "A Report"
    url: "https://example.ie/b.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: progress-report
    role: report
    reports_on: a-plan
"""


def test_status_source_annex_is_accepted_on_a_report(tmp_path):
    records = _load(write_yaml(tmp_path, _STATUS_REPORT + "    status_source: annex\n"))
    assert records[1]["status_source"] == "annex"
    assert records[0]["status_source"] is None


def test_status_source_defaults_to_none_on_a_report(tmp_path):
    assert _load(write_yaml(tmp_path, _STATUS_REPORT))[1]["status_source"] is None


def test_status_source_is_rejected_on_a_plan(tmp_path):
    path = write_yaml(tmp_path, PLAN + "    status_source: annex\n")
    with pytest.raises(InvalidDocumentRole, match="status_source"):
        _load(path)


def test_unknown_status_source_is_fatal(tmp_path):
    path = write_yaml(tmp_path, _STATUS_REPORT + "    status_source: spreadsheet\n")
    with pytest.raises(ValueError, match="status_source 'spreadsheet'"):
        _load(path)


# --- hold ---------------------------------------------------------------

def test_hold_is_accepted_and_carried_on_a_plan(tmp_path):
    path = write_yaml(tmp_path, PLAN + '    hold: "Structure is broken."\n')
    assert _load(path)[0]["hold"] == "Structure is broken."


def test_hold_defaults_to_none(tmp_path):
    assert _load(write_yaml(tmp_path, PLAN))[0]["hold"] is None


@pytest.mark.parametrize("bad", ['""', '"   "', "true", "3", "[x]"])
def test_hold_must_be_a_non_empty_string(tmp_path, bad):
    path = write_yaml(tmp_path, PLAN + f"    hold: {bad}\n")
    with pytest.raises(ValueError, match="hold"):
        _load(path)


# --- ocr_pages ----------------------------------------------------------

def test_ocr_pages_is_accepted_sorted_and_defaults_to_none(tmp_path):
    path = write_yaml(tmp_path, PLAN + "    ocr_pages: [20, 1, 4]\n")
    assert _load(path)[0]["ocr_pages"] == [1, 4, 20]
    assert _load(write_yaml(tmp_path, PLAN))[0]["ocr_pages"] is None


@pytest.mark.parametrize("bad", ["[]", "3", '"1,2"', "[0]", "[-1]", "[1, 1]",
                                 "[true]", '["2"]', "[1.5]"])
def test_ocr_pages_must_be_a_non_empty_list_of_unique_positive_ints(tmp_path, bad):
    path = write_yaml(tmp_path, PLAN + f"    ocr_pages: {bad}\n")
    with pytest.raises(ValueError, match="ocr_pages"):
        _load(path)


# --- action_table_layout --------------------------------------------------------

ACTION_PLAN = """documents:
  - doc_slug: an-annex
    title: "An Annex"
    url: "https://example.ie/a.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: action-plan
"""


def test_action_table_layout_defaults_to_none(tmp_path):
    assert _load(write_yaml(tmp_path, ACTION_PLAN))[0]["action_table_layout"] is None


def test_action_table_layout_accepts_the_closed_set(tmp_path):
    path = write_yaml(tmp_path, ACTION_PLAN
                      + "    action_table_layout: [action_number_header, carry_header]\n")
    assert _load(path)[0]["action_table_layout"] == [
        "action_number_header", "carry_header"]


@pytest.mark.parametrize("bad", ["[]", "carry_header", "[unknown_flag]", "[skip_subtitle_header]",
                                 "[carry_header, carry_header]", "[1]"])
def test_action_table_layout_rejects_unknown_or_malformed_values(tmp_path, bad):
    path = write_yaml(tmp_path, ACTION_PLAN + f"    action_table_layout: {bad}\n")
    with pytest.raises(ValueError, match="an-annex.*action_table_layout"):
        _load(path)


@pytest.mark.parametrize("policy_role", ["primary"])
def test_action_table_layout_is_only_permitted_on_action_plans(tmp_path, policy_role):
    text = (ACTION_PLAN.replace("action-plan", policy_role)
            + "    action_table_layout: [carry_header]\n")
    with pytest.raises(ValueError, match="an-annex.*action_table_layout.*action-plan"):
        _load(write_yaml(tmp_path, text))


# --- reference_corrections ------------------------------------------------------------

GOOD = ("    reference_corrections:\n"
        "      - {page: 57, printed: BE/23/36, corrected: BE/23/38, text_starts: Publish a review, evidence: XLSX}\n")


def test_reference_corrections_default_to_none_and_accept_a_valid_list(tmp_path):
    assert _load(write_yaml(tmp_path, ACTION_PLAN))[0]["reference_corrections"] is None
    assert _load(write_yaml(tmp_path, ACTION_PLAN + GOOD))[0]["reference_corrections"] == [
        {"page": 57, "printed": "BE/23/36", "corrected": "BE/23/38",
         "text_starts": "Publish a review", "evidence": "XLSX"}]


@pytest.mark.parametrize("bad", [
    "[]", "x", "[{page: 57, printed: A, corrected: B, evidence: e}]",  # no text_starts
    "[{page: 0, printed: A, corrected: B, text_starts: t, evidence: e}]",
    "[{page: 5, printed: A, corrected: A, evidence: e}]",
    "[{page: 5, printed: A, corrected: B, text_starts: t, evidence: ''}]",
    "[{page: 5, printed: A, corrected: B, text_starts: t, evidence: e, extra: 1}]"])
def test_reference_corrections_reject_malformed_entries(tmp_path, bad):
    with pytest.raises(ValueError, match="an-annex.*reference_corrections"):
        _load(write_yaml(tmp_path, ACTION_PLAN + f"    reference_corrections: {bad}\n"))


def test_reference_corrections_are_only_permitted_on_action_plans(tmp_path):
    with pytest.raises(ValueError, match="an-annex.*reference_corrections.*action-plan"):
        _load(write_yaml(tmp_path, ACTION_PLAN.replace("action-plan", "primary") + GOOD))


# --- reports_on as a list; status_annex (add-climate-action-status-observations) ---

_TWO_PLANS = PLAN + """  - doc_slug: b-plan
    title: "B Plan"
    url: "https://example.ie/c.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: primary
"""


def _report(reports_on_line, extra=""):
    return _TWO_PLANS + f"""  - doc_slug: a-report
    title: "A Report"
    url: "https://example.ie/b.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: progress-report
    role: report
    {reports_on_line}
{extra}"""


def test_reports_on_accepts_a_list_of_plans(tmp_path):
    records = _load(write_yaml(tmp_path, _report("reports_on: [a-plan, b-plan]")))
    assert records[2]["reports_on"] == ["a-plan", "b-plan"]


def test_reports_on_scalar_is_unchanged(tmp_path):
    assert _load(write_yaml(tmp_path, _report("reports_on: a-plan")))[2]["reports_on"] == "a-plan"


@pytest.mark.parametrize("line", [
    "reports_on: []",
    "reports_on: [a-plan, a-plan]",
    "reports_on: [a-plan, no-such-plan]",
    "reports_on: [a-plan, 3]",
    "reports_on: 3",
])
def test_bad_reports_on_lists_are_fatal(tmp_path, line):
    with pytest.raises(InvalidDocumentRole):
        _load(write_yaml(tmp_path, _report(line)))


def test_reports_on_list_naming_a_non_plan_is_fatal(tmp_path):
    text = _report("reports_on: [a-plan, other-report]") + """  - doc_slug: other-report
    title: "Other"
    url: "https://example.ie/d.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: progress-report
    role: report
    reports_on: a-plan
"""
    with pytest.raises(InvalidDocumentRole, match="role: plan"):
        _load(write_yaml(tmp_path, text))


def test_reports_on_list_across_policies_is_fatal(tmp_path):
    text = _report("reports_on: [a-plan, c-plan]") + """  - doc_slug: c-plan
    title: "C"
    url: "https://example.ie/e.pdf"
    policy_id: national-sustainable-mobility-policy-nsmp
    policy_role: action-plan
"""
    with pytest.raises(InvalidDocumentRole, match="same policy_id"):
        _load(write_yaml(tmp_path, text))


_SHA = "a" * 64
_ANNEX = ("    status_source: annex\n    status_annex:\n"
          "      url: https://example.ie/a.xlsx\n      format: xlsx\n"
          f"      sha256: {_SHA}\n")


def test_status_annex_is_accepted_with_status_source(tmp_path):
    records = _load(write_yaml(tmp_path, _report("reports_on: a-plan", _ANNEX)))
    assert records[2]["status_annex"] == {
        "url": "https://example.ie/a.xlsx", "format": "xlsx", "sha256": _SHA}
    assert records[0]["status_annex"] is None


def test_status_annex_without_status_source_is_rejected(tmp_path):
    extra = ("    status_annex:\n      url: https://example.ie/a.xlsx\n      format: xlsx\n"
             f"      sha256: {_SHA}\n")
    with pytest.raises(ValueError, match="status_annex"):
        _load(write_yaml(tmp_path, _report("reports_on: a-plan", extra)))


@pytest.mark.parametrize("annex", [
    f"      url: https://example.ie/a.csv\n      format: csv\n      sha256: {_SHA}\n",
    f"      url: ftp://example.ie/a.xlsx\n      format: xlsx\n      sha256: {_SHA}\n",
    "      url: https://example.ie/a.xlsx\n",
    "      url: https://example.ie/a.xlsx\n      format: xlsx\n",  # no checksum
    "      url: https://example.ie/a.xlsx\n      format: xlsx\n      sha256: ABC\n",
])
def test_bad_status_annex_is_rejected(tmp_path, annex):
    extra = "    status_source: annex\n    status_annex:\n" + annex
    with pytest.raises(ValueError, match="status_annex"):
        _load(write_yaml(tmp_path, _report("reports_on: a-plan", extra)))


# --- converter_default / converter / graphic_pages -----------------------

def test_converter_defaults_and_per_document_override(tmp_path):
    two = PLAN + "    converter: docling\n    graphic_pages: [9, 2]\n"
    path = write_yaml(tmp_path, "converter_default: marker\n" + two)
    (record,) = _load(path)
    assert record["converter"] == "docling"
    assert record["graphic_pages"] == [2, 9]
    (record,) = _load(write_yaml(tmp_path, PLAN))
    assert record["converter"] == "marker"
    assert record["graphic_pages"] is None


@pytest.mark.parametrize("default", ["docling", "marker"])
def test_converter_default_applies_to_documents_without_override(tmp_path, default):
    path = write_yaml(tmp_path, f"converter_default: {default}\n" + PLAN)
    assert _load(path)[0]["converter"] == default


def test_missing_converter_default_is_fatal(tmp_path):
    path = tmp_path / "documents.yml"
    path.write_text(PLAN, encoding="utf-8")
    with pytest.raises(ValueError, match="converter_default"):
        _load(path)


@pytest.mark.parametrize("bad", ["mineru", '""', "null", "[marker]", "Marker"])
def test_converter_default_must_be_a_known_converter(tmp_path, bad):
    path = write_yaml(tmp_path, f"converter_default: {bad}\n" + PLAN)
    with pytest.raises(ValueError, match="converter_default"):
        _load(path)


@pytest.mark.parametrize("bad", ["mineru", '""', "null", "[docling]"])
def test_document_converter_must_be_a_known_converter(tmp_path, bad):
    path = write_yaml(tmp_path, PLAN + f"    converter: {bad}\n")
    with pytest.raises(ValueError, match="converter"):
        _load(path)


@pytest.mark.parametrize("bad", ["[]", "3", '"1,2"', "[0]", "[-1]", "[1, 1]",
                                 "[true]", '["2"]', "[1.5]"])
def test_graphic_pages_must_be_a_non_empty_list_of_unique_positive_ints(tmp_path, bad):
    path = write_yaml(tmp_path, PLAN + f"    graphic_pages: {bad}\n")
    with pytest.raises(ValueError, match="graphic_pages"):
        _load(path)


def test_committed_documents_yml_declares_marker_default():
    from documents import DOCUMENTS_PATH
    records = load_documents(DOCUMENTS_PATH)
    assert {r["converter"] for r in records} == {"marker"}


def test_readme_converter_example_passes_validation(tmp_path):
    from pathlib import Path
    import re
    readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    m = re.search(r"<!-- converter-example -->\n```yaml\n(.*?)```", readme, re.S)
    assert m, "README converter example block not found"
    (record,) = _load(_write(tmp_path, m.group(1)))
    assert record["converter"] == "docling"
    assert record["graphic_pages"] == [12, 31]


# --- converter_options ----------------------------------------------------

def test_converter_options_are_normalised_and_sorted(tmp_path):
    body = PLAN + ("    converter_options:\n"
                   "      paginate_output: false\n"
                   "      force_ocr: true\n")
    (record,) = _load(write_yaml(tmp_path, body))
    assert record["converter_options"] == {"force_ocr": True, "paginate_output": False}


def test_converter_options_absent_is_none(tmp_path):
    (record,) = _load(write_yaml(tmp_path, PLAN))
    assert record["converter_options"] is None


@pytest.mark.parametrize("bad", ["[]", "3", '"force_ocr"', "{}", "null"])
def test_converter_options_must_be_a_non_empty_mapping(tmp_path, bad):
    path = write_yaml(tmp_path, PLAN + f"    converter_options: {bad}\n")
    with pytest.raises(ValueError, match="converter_options"):
        _load(path)


@pytest.mark.parametrize("key", ["force_ocrr", "page", "Output_Format"])
def test_converter_options_reject_an_unknown_option(tmp_path, key):
    body = PLAN + f"    converter_options:\n      {key}: true\n"
    with pytest.raises(ValueError, match="no such option"):
        _load(write_yaml(tmp_path, body))


@pytest.mark.parametrize("key", ["output_format", "page_range"])
def test_converter_options_reject_pipeline_managed_options(tmp_path, key):
    body = PLAN + f"    converter_options:\n      {key}: true\n"
    with pytest.raises(ValueError, match="no such option"):
        _load(write_yaml(tmp_path, body))


@pytest.mark.parametrize("bad", ["[true]", "{a: 1}", "[1, 2]"])
def test_converter_options_values_must_be_json_scalars(tmp_path, bad):
    body = PLAN + f"    converter_options:\n      force_ocr: {bad}\n"
    with pytest.raises(ValueError, match="must be null, a boolean"):
        _load(write_yaml(tmp_path, body))


_ACTION_PLAN = (
    "documents:\n"
    "  - doc_slug: a-plan\n"
    '    title: "A Plan"\n'
    '    url: "https://example.org/a.pdf"\n'
    "    policy_id: greater-dublin-area-transport-strategy\n"
    "    policy_role: {role}\n"
    "    table_format: {fmt}\n"
)


@pytest.mark.parametrize("fmt", ["rss-primary-actions", "cap-further-actions"])
def test_table_format_is_carried_on_an_action_plan(tmp_path, fmt):
    (record,) = _load(_write(tmp_path, _ACTION_PLAN.format(
        role="action-plan", fmt=fmt)))
    assert record["table_format"] == fmt


@pytest.mark.parametrize("role,fmt", [("action-plan", "made-up-format"),
                                      ("primary", "rss-primary-actions")])
def test_table_format_rejects_unknown_values_and_non_action_plans(tmp_path, role, fmt):
    with pytest.raises(ValueError, match="table_format"):
        _load(_write(tmp_path, _ACTION_PLAN.format(role=role, fmt=fmt)))
