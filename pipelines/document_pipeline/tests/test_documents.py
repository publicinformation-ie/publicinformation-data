import re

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
    # converter_default and doc_type are required; fixtures that do not exercise
    # them get one, the type following the policy_role.
    if "doc_type" not in text:
        text = re.sub(
            r"^( +)policy_role: (\S+)(.*)$",
            lambda m: (f"{m[0]}\n{m[1]}doc_type: "
                       f"{'progress-report' if m[2] == 'progress-report' else 'plan'}"),
            text, flags=re.M)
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
        "doc_type": "plan",
        "policy_area": "transport-strategy-and-funding",
        "period": None,
        "reported_parts": None, "supplied_file": None,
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
        "action_anchor": None,
        "annex_marker_font": None,
        "companions": None,
        "section_titles": None,
        "text_alternatives": None,
        "status_glyphs": None,
        "infographic_subset": None,
        "expected_parts": None,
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


# --- text_alternatives -------------------------------------------------------

ALT = """    text_alternatives:
      - page: 35
        caption: "Governance"
        columns: [Body, Role]
        rows:
          - [Government, "Sets policy"]
          - [Board, ""]
        source_pages: [36, 34]
"""


def test_text_alternatives_accepted_and_normalised(tmp_path):
    (rec,) = _load(write_yaml(tmp_path, PLAN + ALT))
    (alt,) = rec["text_alternatives"]
    assert alt["page"] == 35 and alt["source_pages"] == [34, 36]
    assert alt["rows"][1] == ["Board", ""]
    assert _load(write_yaml(tmp_path, PLAN))[0]["text_alternatives"] is None


@pytest.mark.parametrize("old,new", [
    ("[Government, \"Sets policy\"]", "[Government]"),
    ("page: 35", "page: 0"),
    ("page: 35", "page: x"),
    ("columns: [Body, Role]", "columns: []"),
    ("caption: \"Governance\"", "caption: \"\""),
    ("source_pages: [36, 34]", "source_pages: [34, 34]"),
    ("source_pages: [36, 34]", "extra: 1"),
])
def test_text_alternatives_rejects_malformed(tmp_path, old, new):
    with pytest.raises(ValueError, match="text_alternatives"):
        _load(write_yaml(tmp_path, PLAN + ALT.replace(old, new)))


def test_text_alternatives_one_per_page(tmp_path):
    two = ALT + ALT.split("text_alternatives:\n")[1]
    with pytest.raises(ValueError, match="two items for page 35"):
        _load(write_yaml(tmp_path, PLAN + two))


# --- status_glyphs / infographic_subset ---------------------------------------

def test_status_glyphs_and_infographic_subset_accepted(tmp_path):
    body = (PLAN + "    status_glyphs:\n      tick: Delivered\n      cross: Delayed\n"
            "    infographic_subset:\n      page: 12\n"
            "      statement: 'There are 24 high impact actions'\n      count: 24\n")
    (rec,) = _load(write_yaml(tmp_path, body))
    assert rec["status_glyphs"] == {"cross": "Delayed", "tick": "Delivered"}
    assert rec["infographic_subset"] == {"page": 12, "count": 24,
                                         "statement": "There are 24 high impact actions"}


@pytest.mark.parametrize("bad", [
    "    status_glyphs: {}\n", "    status_glyphs: {tick: ''}\n",
    "    status_glyphs: {tick: '[Delivered]'}\n", "    status_glyphs: [tick]\n",
    "    infographic_subset: {page: 1, statement: x}\n",
    "    infographic_subset: {page: 0, statement: x, count: 1}\n",
    "    infographic_subset: {page: 1, statement: '', count: 1}\n"])
def test_status_glyphs_and_infographic_subset_reject_malformed(tmp_path, bad):
    with pytest.raises(ValueError, match="status_glyphs|infographic_subset"):
        _load(write_yaml(tmp_path, PLAN + bad))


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


def test_converter_options_accept_marker_disable_ocr(tmp_path):
    """An option kept out of config.json, so no other document's cache key moves."""
    body = PLAN + "    converter_options:\n      disable_ocr: true\n"
    (record,) = _load(write_yaml(tmp_path, body))
    assert record["converter_options"] == {"disable_ocr": True}


def test_disable_ocr_is_not_a_docling_option(tmp_path):
    body = PLAN + "    converter: docling\n    converter_options:\n      disable_ocr: true\n"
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
                                      ("primary", "made-up-format")])
def test_table_format_rejects_unknown_values(tmp_path, role, fmt):
    with pytest.raises(ValueError, match="table_format"):
        _load(_write(tmp_path, _ACTION_PLAN.format(role=role, fmt=fmt)))


def test_a_primary_plan_that_declares_table_format_is_an_action_source(tmp_path):
    from documents import is_action_source
    (record,) = _load(_write(tmp_path, _ACTION_PLAN.format(
        role="primary", fmt="cap-further-actions")))
    assert record["table_format"] == "cap-further-actions"
    assert is_action_source(record)


def test_a_primary_plan_without_table_format_is_not_an_action_source(tmp_path):
    from documents import is_action_source
    (record,) = _load(write_yaml(tmp_path, ACTION_PLAN.replace("action-plan", "primary")))
    assert not is_action_source(record)
    assert is_action_source({"policy_role": "action-plan", "table_format": None})


def test_action_table_layout_on_a_primary_plan_needs_a_table_format(tmp_path):
    text = (ACTION_PLAN.replace("action-plan", "primary")
            + "    action_table_layout: [carry_header]\n")
    with pytest.raises(ValueError, match="action_table_layout"):
        _load(write_yaml(tmp_path, text))
    ok = text + "    table_format: cap-further-actions\n"
    assert _load(write_yaml(tmp_path, ok))[0]["action_table_layout"] == ["carry_header"]


def test_a_progress_report_cannot_declare_table_format(tmp_path):
    text = _ACTION_PLAN.format(role="progress-report", fmt="cap-further-actions")
    with pytest.raises(ValueError):
        _load(_write(tmp_path, text))


# --- action_anchor and annex_marker_font --------------------------------------

def _anchored(*, anchor="cap-2025-annex", plan_slug="cap-2025", annex_slug="cap-2025-annex",
              annex_role="action-plan", annex_policy="greater-dublin-area-transport-strategy",
              extra=""):
    return (
        "documents:\n"
        f"  - doc_slug: {annex_slug}\n"
        '    title: "Annex"\n'
        '    url: "https://example.org/annex.pdf"\n'
        f"    policy_id: {annex_policy}\n"
        f"    policy_role: {annex_role}\n"
        f"  - doc_slug: {plan_slug}\n"
        '    title: "Plan"\n'
        '    url: "https://example.org/plan.pdf"\n'
        "    policy_id: greater-dublin-area-transport-strategy\n"
        "    policy_role: primary\n"
        "    table_format: cap-further-actions\n"
        f"    action_anchor: {anchor}\n" + extra)


def test_a_valid_action_anchor_is_carried(tmp_path):
    records = _load(_write(tmp_path, _anchored()))
    assert {r["doc_slug"]: r["action_anchor"] for r in records} == {
        "cap-2025-annex": None, "cap-2025": "cap-2025-annex"}


def test_the_annex_marker_font_is_carried_and_trimmed(tmp_path):
    records = _load(_write(tmp_path, _anchored(extra="    annex_marker_font: ' Lato-Heavy '\n")))
    assert records[1]["annex_marker_font"] == "Lato-Heavy"


@pytest.mark.parametrize("font", ["''", "12", "[a]"])
def test_a_malformed_annex_marker_font_is_rejected(tmp_path, font):
    with pytest.raises(ValueError, match="annex_marker_font"):
        _load(_write(tmp_path, _anchored(extra=f"    annex_marker_font: {font}\n")))


def test_an_anchor_from_another_edition_is_fatal(tmp_path):
    text = _anchored(anchor="cap-2024-annex", annex_slug="cap-2024-annex")
    with pytest.raises(ValueError, match="cap-2025.*action_anchor.*cap-2024-annex.*edition"):
        _load(_write(tmp_path, text))


def test_an_anchor_of_another_policy_is_fatal(tmp_path):
    text = _anchored(annex_policy="national-sustainable-mobility-policy-nsmp")
    with pytest.raises(ValueError, match="cap-2025.*action_anchor.*different policy"):
        _load(_write(tmp_path, text))


def test_an_anchor_that_is_not_an_action_source_is_fatal(tmp_path):
    text = _anchored(annex_role="primary")
    with pytest.raises(ValueError, match="cap-2025.*action_anchor.*not an action source"):
        _load(_write(tmp_path, text))


def test_an_anchor_naming_no_document_is_fatal(tmp_path):
    with pytest.raises(ValueError, match="action_anchor.*not a doc_slug"):
        _load(_write(tmp_path, _anchored(anchor="cap-2025-missing")))


def test_anchor_and_marker_font_are_not_allowed_on_a_non_source(tmp_path):
    for key, value in (("action_anchor", "an-annex"), ("annex_marker_font", "Lato-Heavy")):
        text = (ACTION_PLAN.replace("action-plan", "primary") + f"    {key}: {value}\n")
        with pytest.raises(ValueError, match=key):
            _load(write_yaml(tmp_path, text))


# --- companions -----------------------------------------------------------

_COMPANION = (
    "    companions:\n"
    "      - kind: {kind}\n"
    '        title: "Annex of Actions"\n'
    '        landing_url: "{landing_url}"\n'
    "        status: {status}\n"
    "        evidence: {evidence}\n"
    "        checked_on: {checked_on}\n"
)
_COMPANION_DEFAULTS = {
    "kind": "annex-of-actions",
    "landing_url": "https://www.gov.ie/en/publication/a-plan/",
    "status": "pending",
    "evidence": '"(Actions in bold appear in the Annex)"',
    "checked_on": "2026-12-17",
}


def _companion(extra="", **overrides):
    return _COMPANION.format(**{**_COMPANION_DEFAULTS, **overrides}) + extra


def test_valid_pending_companion_is_carried_normalised(tmp_path):
    (record,) = _load(write_yaml(tmp_path, PLAN + _companion()))
    assert record["companions"] == [{
        "kind": "annex-of-actions",
        "title": "Annex of Actions",
        "landing_url": "https://www.gov.ie/en/publication/a-plan/",
        "status": "pending",
        "doc_slug": None,
        "evidence": "(Actions in bold appear in the Annex)",
        "checked_on": "2026-12-17",
        "expected_fields": [],
    }]


def test_quoted_checked_on_is_accepted(tmp_path):
    (record,) = _load(write_yaml(tmp_path, PLAN + _companion(checked_on='"2026-12-17"')))
    assert record["companions"][0]["checked_on"] == "2026-12-17"


def test_companions_default_to_none(tmp_path):
    assert _load(write_yaml(tmp_path, PLAN))[0]["companions"] is None


def test_unknown_companion_kind_is_fatal_and_lists_allowed_kinds(tmp_path):
    with pytest.raises(ValueError, match=r"a-plan.*annexe.*annex-of-actions"):
        _load(write_yaml(tmp_path, PLAN + _companion(kind="annexe")))


def test_unknown_companion_status_is_fatal(tmp_path):
    with pytest.raises(ValueError, match=r"a-plan.*status 'released'"):
        _load(write_yaml(tmp_path, PLAN + _companion(status="released")))


@pytest.mark.parametrize("url", ["ftp://example.ie/annex", "www.gov.ie/annex", ""])
def test_companion_landing_url_must_be_http(tmp_path, url):
    with pytest.raises(ValueError, match=r"a-plan.*landing_url"):
        _load(write_yaml(tmp_path, PLAN + _companion(landing_url=url)))


@pytest.mark.parametrize("evidence", ['""', '"   "', "null"])
def test_empty_companion_evidence_is_fatal(tmp_path, evidence):
    with pytest.raises(ValueError, match=r"a-plan.*evidence"):
        _load(write_yaml(tmp_path, PLAN + _companion(evidence=evidence)))


def test_missing_companion_evidence_is_fatal(tmp_path):
    text = PLAN + _companion().replace(
        '        evidence: "(Actions in bold appear in the Annex)"\n', "")
    with pytest.raises(ValueError, match=r"a-plan.*evidence"):
        _load(write_yaml(tmp_path, text))


@pytest.mark.parametrize("bad", ['"17/12/2026"', '"2026-13-01"', '"yesterday"', "20261217"])
def test_bad_companion_checked_on_is_fatal(tmp_path, bad):
    with pytest.raises(ValueError, match=r"a-plan.*checked_on"):
        _load(write_yaml(tmp_path, PLAN + _companion(checked_on=bad)))


@pytest.mark.parametrize("bad", ['"annex"', "{kind: annex-of-actions}", "[]"])
def test_companions_must_be_a_non_empty_list(tmp_path, bad):
    with pytest.raises(ValueError, match=r"a-plan.*companions"):
        _load(write_yaml(tmp_path, PLAN + f"    companions: {bad}\n"))


def test_unknown_companion_key_is_fatal(tmp_path):
    with pytest.raises(ValueError, match=r"a-plan.*companion"):
        _load(write_yaml(tmp_path, PLAN + _companion("        owner: DECC\n")))


def test_duplicate_companion_is_fatal(tmp_path):
    text = PLAN + _companion() + _companion().replace("    companions:\n", "")
    with pytest.raises(ValueError, match=r"a-plan.*duplicate companion"):
        _load(write_yaml(tmp_path, text))


# --- companions: cross-entry rules ------------------------------------------

_ANNEX_DOC = """  - doc_slug: a-plan-annex
    title: "A Plan Annex"
    url: "https://example.ie/annex.pdf"
    policy_id: greater-dublin-area-transport-strategy
    policy_role: primary
"""


def test_published_companion_names_a_curated_document(tmp_path):
    text = PLAN + _companion("        doc_slug: a-plan-annex\n", status="published") + _ANNEX_DOC
    records = _load(write_yaml(tmp_path, text))
    assert records[0]["companions"][0]["doc_slug"] == "a-plan-annex"
    assert records[0]["companions"][0]["status"] == "published"


def test_published_companion_may_name_a_later_entry_or_an_earlier_one(tmp_path):
    text = ("documents:\n" + _ANNEX_DOC + PLAN.replace("documents:\n", "")
            + _companion("        doc_slug: a-plan-annex\n", status="published"))
    records = _load(write_yaml(tmp_path, text))
    assert records[1]["companions"][0]["doc_slug"] == "a-plan-annex"


def test_published_companion_without_doc_slug_is_fatal(tmp_path):
    with pytest.raises(ValueError, match=r"a-plan.*published.*doc_slug"):
        _load(write_yaml(tmp_path, PLAN + _companion(status="published")))


def test_published_companion_with_unknown_doc_slug_is_fatal(tmp_path):
    text = PLAN + _companion("        doc_slug: no-such-doc\n", status="published")
    with pytest.raises(ValueError, match=r"a-plan.*no-such-doc"):
        _load(write_yaml(tmp_path, text))


def test_pending_companion_with_doc_slug_is_fatal(tmp_path):
    text = PLAN + _companion("        doc_slug: a-plan-annex\n") + _ANNEX_DOC
    with pytest.raises(ValueError, match=r"a-plan.*pending companion has no document yet"):
        _load(write_yaml(tmp_path, text))


# --- companions: expected_fields ---------------------------------------------

def test_expected_fields_load_in_declared_order(tmp_path):
    text = PLAN + _companion("        expected_fields: [lead, deadline, output, kpi]\n")
    (record,) = _load(write_yaml(tmp_path, text))
    assert record["companions"][0]["expected_fields"] == ["lead", "deadline", "output", "kpi"]


@pytest.mark.parametrize("bad,match", [
    ("[owner]", r"a-plan.*expected_fields.*owner.*lead"),
    ("[lead, kpi, lead]", r"a-plan.*expected_fields"),
    ("[]", r"a-plan.*expected_fields"),
    ("lead", r"a-plan.*expected_fields"),
])
def test_bad_expected_fields_are_fatal(tmp_path, bad, match):
    text = PLAN + _companion(f"        expected_fields: {bad}\n")
    with pytest.raises(ValueError, match=match):
        _load(write_yaml(tmp_path, text))


def test_readme_companions_example_passes_validation(tmp_path):
    from pathlib import Path
    import re
    readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    m = re.search(r"<!-- companions-example -->\n```yaml\n(.*?)```", readme, re.S)
    assert m, "README companions example block not found"
    (record,) = _load(_write(tmp_path, m.group(1)))
    (companion,) = record["companions"]
    assert companion["status"] == "pending"
    assert companion["doc_slug"] is None
    assert companion["expected_fields"] == ["lead", "deadline", "output", "kpi"]


# --- section_titles -----------------------------------------------------------

def test_section_titles_load_as_a_slug_to_title_map(tmp_path):
    extra = ("    section_titles:\n"
             "      260707-front-cover-v2: Cover\n"
             "      draft-1: Progress report\n")
    (record,) = _load(_write(tmp_path, "documents:\n" + _doc(extra=extra)))
    assert record["section_titles"] == {
        "260707-front-cover-v2": "Cover", "draft-1": "Progress report"}


@pytest.mark.parametrize("value", [
    "section_titles: [Cover]\n",
    "section_titles: Cover\n",
    "section_titles:\n      Not_A_Slug: Cover\n",
    "section_titles:\n      1-intro: \"\"\n",
    "section_titles:\n      1-intro: null\n",
    "section_titles:\n      1-intro: 5\n",
    "section_titles:\n      1-intro: DRAFT 2\n",
])
def test_malformed_section_titles_are_fatal(tmp_path, value):
    with pytest.raises(ValueError, match="section_titles"):
        _load(_write(tmp_path, "documents:\n" + _doc(extra="    " + value.replace("\n      ", "\n      "))))


def test_unknown_document_entry_key_is_fatal(tmp_path):
    extra = "    section_title:\n      1-intro: Cover\n"
    with pytest.raises(ValueError, match="unknown"):
        _load(_write(tmp_path, "documents:\n" + _doc(extra=extra)))


def test_readme_section_titles_example_passes_validation(tmp_path):
    from pathlib import Path
    import re
    readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    m = re.search(r"<!-- section-titles-example -->\n```yaml\n(.*?)```", readme, re.S)
    assert m, "README section_titles example block not found"
    (record,) = _load(_write(tmp_path, m.group(1)))
    assert record["section_titles"] == {
        "260707-front-cover-v2": "Cover", "draft-1": "Progress report"}


def test_readme_text_alternatives_example_passes_validation(tmp_path):
    from pathlib import Path
    import re
    readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    m = re.search(r"<!-- text-alternatives-example -->\n```yaml\n(.*?)```", readme, re.S)
    assert m, "README text_alternatives example block not found"
    (record,) = _load(_write(tmp_path, m.group(1)))
    assert record["text_alternatives"][0]["page"] == 35
    assert record["status_glyphs"] == {"cross": "Delayed", "tick": "Delivered"}
    assert record["infographic_subset"]["count"] == 24


# --- expected_parts (publish-document-coverage-manifest) ---------------------

def test_expected_parts_accepts_entries_with_and_without_absent_from_pdf(tmp_path):
    body = (PLAN + "    expected_parts:\n"
            "      - label: 'Appendix 1'\n"
            "        evidence: 'Information on each reportable action is contained at Appendix 1'\n"
            "        absent_from_pdf: true\n"
            "      - label: 'Appendix 2'\n"
            "        evidence: 'The legacy exercise is at Appendix 2'\n")
    (record,) = _load(write_yaml(tmp_path, body))
    assert record["expected_parts"] == [
        {"label": "Appendix 1",
         "evidence": "Information on each reportable action is contained at Appendix 1",
         "absent_from_pdf": True},
        {"label": "Appendix 2",
         "evidence": "The legacy exercise is at Appendix 2",
         "absent_from_pdf": False},
    ]
    assert _load(write_yaml(tmp_path, PLAN))[0]["expected_parts"] is None


@pytest.mark.parametrize("bad", [
    "[]",
    "not-a-list",
    "[not-a-mapping]",
    "[{label: '', evidence: 'quoted', absent_from_pdf: true}]",
    "[{label: '   ', evidence: 'quoted'}]",
    "[{label: 'Appendix 1', evidence: ''}]",
    "[{label: 'Appendix 1', evidence: 3}]",
    "[{label: 3, evidence: 'quoted'}]",
    "[{label: 'Appendix 1', evidence: 'quoted', absent_from_pdf: 'yes'}]",
    "[{label: 'Appendix 1', evidence: 'quoted', unknown: true}]",
    "[{label: 'Appendix 1'}]",
])
def test_expected_parts_rejects_malformed_entries_naming_doc_and_part(tmp_path, bad):
    with pytest.raises(ValueError, match=r"a-plan.*expected_parts"):
        _load(write_yaml(tmp_path, PLAN + f"    expected_parts: {bad}\n"))


def _supplied_doc(filename="A Report.pdf", sha="a" * 64, date="2027-01-01"):
    return "documents:\n" + _doc(extra=(
        f'    supplied_file: {{filename: "{filename}", sha256: "{sha}", '
        f'retrieved_on: "{date}"}}\n'))


def test_supplied_file_is_parsed(tmp_path):
    (record,) = _load(_write(tmp_path, _supplied_doc()))
    assert record["supplied_file"] == {
        "filename": "A Report.pdf", "sha256": "a" * 64, "retrieved_on": "2027-01-01"}


@pytest.mark.parametrize("bad", [
    {"filename": "../a.pdf"}, {"filename": "dir/a.pdf"}, {"sha": "abc"},
    {"date": "1 Jan 2027"},
])
def test_a_malformed_supplied_file_is_fatal(tmp_path, bad):
    with pytest.raises(ValueError, match="supplied_file"):
        _load(_write(tmp_path, _supplied_doc(**bad)))
