import pathlib

import pytest

from steps.extract_actions.cap_further_actions import (
    Word,
    classify_line,
    extract_cap_further_actions,
    find_header,
    group_by_band,
    group_lines,
    header_action_x0,
    join_action_lines,
)

_PDF_DIR = pathlib.Path(__file__).resolve().parents[1] / "steps/fetch_pdfs/pdfs"
_PDF = _PDF_DIR / "climate-action-plan-2026-2027.pdf"
_PDF_25 = _PDF_DIR / "climate-action-plan-2025.pdf"
_PDF_24 = _PDF_DIR / "climate-action-plan-2024.pdf"


def _header():
    return [
        Word("Action", 70.6, 107.9, 145.9, 158.0),
        Word("Number", 111.3, 156.6, 145.9, 158.0),
        Word("Action", 227.0, 264.3, 145.9, 158.0),
    ]


def test_group_lines_sorts_and_joins_words_on_the_same_baseline():
    words = [
        Word("future", 296.8, 340.0, 195.2, 207.0),
        Word("EL/26/1", 70.6, 109.2, 176.0, 188.0),
        Word("Deliver", 227.0, 263.8, 176.2, 188.0),
        Word("RESS", 266.8, 294.7, 195.1, 207.0),
    ]
    lines = group_lines(words)
    assert [[w.text for w in line] for line in lines] == [
        ["EL/26/1", "Deliver"],
        ["RESS", "future"],
    ]


def test_header_action_x0_reads_the_action_column_edge_from_the_header():
    assert header_action_x0(_header()) == 227.0
    assert header_action_x0([Word("Action", 70.6, 107.9, 1, 2)]) is None


def test_classify_line_splits_code_rows_heading_rows_and_continuations():
    code_line = [
        Word("IN/26/", 70.6, 100.0, 283.5, 295.0),
        Word("1", 103.1, 109.2, 283.5, 295.0),
        Word("Secure", 223.8, 260.6, 283.5, 295.0),
        Word("a", 263.7, 269.8, 283.5, 295.0),
    ]
    assert classify_line(code_line, 223.8) == (
        "action", "IN/26/ 1", "Secure a")

    heading = [
        Word("Accelerate", 70.6, 140.0, 231.9, 243.0),
        Word("EV", 145.0, 160.0, 231.9, 243.0),
        Word("transition", 165.0, 197.2, 231.9, 243.0),
    ]
    assert classify_line(heading, 202.2)[0] == "heading"

    continuation = [
        Word("industrial", 223.8, 273.5, 302.5, 314.0),
        Word("decarbonisation", 276.5, 361.5, 302.5, 314.0),
    ]
    assert classify_line(continuation, 223.8) == (
        "continuation", "", "industrial decarbonisation")


def test_join_action_lines_heals_hyphenated_line_breaks_and_keeps_bullets():
    assert join_action_lines([
        "Achieve ability to operate up to 100% System Non-",
        "Synchronous Penetration (SNSP).",
    ]) == "Achieve ability to operate up to 100% System Non-Synchronous Penetration (SNSP)."
    assert join_action_lines([
        "Delivery including:",
        "• Deliver first corridor",
        "• Commence DART+",
    ]) == "Delivery including: • Deliver first corridor • Commence DART+"


@pytest.mark.skipif(not _PDF.exists(), reason="CAP 2026/2027 source PDF not fetched")
def test_extract_cap_further_actions_yields_all_107_printed_rows():
    actions, errors = extract_cap_further_actions(str(_PDF), "cap-2026")
    assert errors == []
    assert len(actions) == 107
    codes = [a["columns"]["Action Number"] for a in actions]
    assert len(set(codes)) == 107
    assert codes[0] == "EL/26/1"
    assert codes[-1] == "LU/26/11"
    assert "IN/26/ 1" in codes
    # The printed BE sequence skips BE/26/12; the parser neither invents nor
    # renumbers it.
    assert "BE/26/11" in codes and "BE/26/13" in codes
    assert "BE/26/12" not in codes
    assert all(a["source_page"] in {51, 52, 65, 66, 76, 77, 78,
                                    83, 84, 93, 94, 106, 107} for a in actions)


@pytest.mark.skipif(not _PDF.exists(), reason="CAP 2026/2027 source PDF not fetched")
def test_extract_cap_further_actions_rebuilds_wrapped_topics_and_headings():
    actions, _ = extract_cap_further_actions(str(_PDF), "cap-2026")
    by_code = {a["columns"]["Action Number"]: a for a in actions}

    el9 = by_code["EL/26/9"]
    assert el9["action"] == (
        "Achieve ability to operate up to 100% System "
        "Non-Synchronous Penetration (SNSP).")

    tr7 = by_code["TR/26/7"]
    assert tr7["source_page"] == 65
    assert "SMP Action Plan 2026-2030" in tr7["action"]
    assert "• Deliver the first Core Bus Corridors in Dublin" in tr7["action"]
    assert "• Commence construction on MetroLink" in tr7["action"]

    in6 = by_code["IN/26/6"]
    assert in6["action"] == "Incentivise improved energy efficiency in industry."
    in7 = by_code["IN/26/7"]
    assert in7["action"].endswith("industrial decarbonisation.")

    # A reference cited inside the action prose (AG/25/5) stays text; it is not
    # mistaken for another action row.
    assert by_code["AG/26/6"]["action"].startswith(
        "In addition to AG/25/5, support the investments")


def test_classify_line_reads_a_printed_flag_as_part_of_the_reference_cell():
    for printed in ("TR/24/1(TF)", "TR/24/4 (TF)", "TR/24/17 TF", "TR/24/23 (NR)"):
        words = [Word(printed.split(" ")[0], 61.0, 100.0, 328.0, 340.0)]
        if " " in printed:
            words.append(Word(printed.split(" ", 1)[1], 104.0, 120.0, 328.0, 340.0))
        words.append(Word("Progress", 192.0, 230.0, 328.0, 340.0))
        kind, left, right = classify_line(words, 192.0)
        assert (kind, left, right) == ("action", printed, "Progress"), printed


def test_find_header_reads_the_one_line_and_the_wrapped_header():
    one = [Word("Action", 61.0, 90.0, 150.0, 160.0), Word("Number", 101.0, 140.0, 150.0, 160.0),
           Word("Action", 164.0, 190.0, 150.0, 160.0)]
    assert find_header([one]) == (0, 164.0, 61.0)
    # CAP24: the narrow Number cell wraps under the first Action.
    top = [Word("Action", 61.0, 90.0, 215.0, 225.0), Word("Action", 135.0, 160.0, 215.0, 225.0)]
    below = [Word("Number", 61.0, 100.0, 230.0, 240.0)]
    assert find_header([top, below]) == (1, 135.0, 61.0)
    assert find_header([top]) is None
    assert find_header([[Word("Action", 61.0, 90.0, 1.0, 2.0)]]) is None


def test_group_by_band_keeps_lines_of_one_ruled_row_together():
    def line(top):
        return (Word("x", 100.0, 110.0, top, top + 10.0),)
    lines = [line(185.0), line(189.0), line(197.0), line(222.0)]
    edges = [179.0, 216.0, 244.0]
    groups = group_by_band(lines, edges)
    assert [len(g) for g in groups] == [3, 1]
    # No rules: every line stays alone, so the line-by-line reading is unchanged.
    assert [len(g) for g in group_by_band(lines, [])] == [1, 1, 1, 1]


@pytest.mark.skipif(not _PDF.exists(), reason="CAP 2026/2027 source PDF not fetched")
def test_cap_2026_rows_carry_the_reference_font_that_marks_annex_actions():
    actions, _ = extract_cap_further_actions(str(_PDF), "cap-2026")
    fonts = {}
    for action in actions:
        fonts.setdefault(action["columns"]["Reference Font"], []).append(
            action["columns"]["Action Number"])
    assert {font: len(codes) for font, codes in fonts.items()} == {
        "Arial-BoldMT": 103, "ArialMT": 4}
    assert sorted(fonts["ArialMT"]) == ["LU/26/1", "TR/26/4", "TR/26/5", "TR/26/6"]


@pytest.mark.skipif(not _PDF_25.exists(), reason="CAP 2025 source PDF not fetched")
def test_cap_2025_plan_yields_167_rows_with_their_whole_text_and_fonts():
    actions, errors = extract_cap_further_actions(str(_PDF_25), "cap-2025")
    assert errors == []
    assert len(actions) == 167
    by_code = {a["columns"]["Action Number"]: a for a in actions}
    assert len(by_code) == 167
    fonts = [a["columns"]["Reference Font"] for a in actions]
    assert fonts.count("Lato-Heavy") == 82 and fonts.count("Lato-Semibold") == 85
    # The reference is centred in a tall row: the first text line prints above
    # the line that holds it, and must still start the action.
    assert by_code["JM/25/1"]["action"] == (
        "Support the economic diversification of the local economy through the "
        "development of the regenerative Tourism sector.")
    assert by_code["JM/25/3"]["action"].startswith("Support piloting, demonstration")


@pytest.mark.skipif(not _PDF_24.exists(), reason="CAP 2024 source PDF not fetched")
def test_cap_2024_plan_yields_227_rows_across_both_header_layouts():
    actions, errors = extract_cap_further_actions(str(_PDF_24), "cap-2024")
    assert errors == []
    assert len(actions) == 227
    codes = [a["columns"]["Action Number"] for a in actions]
    assert len(set(codes)) == 227
    assert "TR/24/1(TF)" in codes and "TR/24/4 (TF)" in codes and "TR/24/23 (NR)" in codes
    assert {"TR/24/8 (TF)", "TR/24/10", "TR/24/26"} <= set(codes)
    assert {a["columns"]["Reference Font"] for a in actions} == {"Lato-Regular"}
    by_code = {a["columns"]["Action Number"]: a for a in actions}
    assert by_code["CE/24/1"]["action"].startswith("Develop a new levy on")
