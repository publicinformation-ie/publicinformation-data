import pytest

from steps.build_action_files.placement import (
    AMBIGUOUS_PAGE, NO_PAGE, NO_SECTION, NOT_IN_TEXT, place_row, reference_pattern)


def section(chapter, first, last, text="", name="overview"):
    return {"chapter": chapter, "section": name, "source_pages": [first, last], "text": text}


SECTIONS = [
    section("chapter-6-transport", 60, 108, "| TR/26/1 | Do a thing |"),
    section("chapter-7-agriculture", 108, 120, "| AG/26/1 | Farm |"),
]


def test_a_single_section_holding_the_page_wins():
    placement = place_row(65, ["TR/26/1"], SECTIONS)
    assert (placement.chapter_slug, placement.section_slug) == ("chapter-6-transport", "overview")
    assert placement.error_type is None


def test_the_range_includes_both_end_pages():
    assert place_row(60, ["TR/26/1"], SECTIONS).chapter_slug == "chapter-6-transport"
    assert place_row(120, ["AG/26/1"], SECTIONS).chapter_slug == "chapter-7-agriculture"


def test_a_shared_page_goes_to_the_section_whose_text_prints_the_reference():
    assert place_row(108, ["TR/26/1"], SECTIONS).chapter_slug == "chapter-6-transport"
    assert place_row(108, ["AG/26/1"], SECTIONS).chapter_slug == "chapter-7-agriculture"


def test_a_shared_page_where_no_section_prints_the_reference_is_null_with_an_error():
    placement = place_row(108, ["ZZ/26/9"], SECTIONS)
    assert (placement.chapter_slug, placement.section_slug) == (None, None)
    assert placement.error_type == NOT_IN_TEXT
    assert "108" in placement.message


def test_a_shared_page_where_both_sections_print_it_is_null_with_an_error():
    both = [section("a", 5, 9, "TR/26/1"), section("b", 9, 12, "also TR/26/1")]
    placement = place_row(9, ["TR/26/1"], both)
    assert placement.chapter_slug is None
    assert placement.error_type == AMBIGUOUS_PAGE


def test_a_page_no_section_holds_is_null_with_an_error():
    placement = place_row(200, ["TR/26/1"], SECTIONS)
    assert placement.chapter_slug is None
    assert placement.error_type == NO_SECTION


@pytest.mark.parametrize("page", [None, 0])
def test_a_row_without_a_page_is_null_with_an_error(page):
    assert place_row(page, ["TR/26/1"], SECTIONS).error_type == NO_PAGE


def test_the_printed_form_with_a_space_still_matches():
    two = [section("a", 5, 9, "| IN/26/ 1 | text |"), section("b", 9, 12, "nothing")]
    assert place_row(9, ["IN/26/1", "IN/26/ 1"], two).chapter_slug == "a"
    assert place_row(9, ["IN/26/1"], two).chapter_slug == "a"


@pytest.mark.parametrize("text,expected", [
    ("TR/26/1", True), ("| TR/26/1 |", True), ("TR/26/ 1", True),
    ("TR/26/10", False), ("TR/26/1/A", False), ("XTR/26/1", False), ("TR/26/11", False),
])
def test_a_reference_never_matches_inside_a_longer_one(text, expected):
    assert bool(reference_pattern("TR/26/1").search(text)) is expected


def test_sections_in_one_chapter_are_told_apart_by_their_page_range():
    parts = [section("ch", 10, 12, name="one"), section("ch", 13, 15, name="two")]
    assert place_row(14, ["X"], parts).section_slug == "two"
