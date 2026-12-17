import json
from pathlib import Path

from documents import SLUG_RE
from steps.detect_structure.process import (
    Node,
    _below_score_floor,
    _legacy_cascade,
    _parse_toc_page,
    _supplement_numbered_nodes,
    _heading_continuation,
    body_size,
    clean_title,
    from_font_hierarchy,
    from_numbering,
    build_occurrence_index,
    detect_structure,
    find_occurrences,
    is_heading_candidate,
    merge_overrides,
    normalize_heading_text,
    page_lines,
    reading_order_lines,
    parse_toc,
    process,
    running_header_leads,
    running_header_texts,
    score_occurrence,
    validate_split,
)
from steps.detect_structure.process import READING_ORDER_Y_GRID, resolve_outline_positions, filter_outline
from steps.extract_pages.process import extract_page

import pymupdf

FIXTURES = Path(__file__).parent / "fixtures"


def load_pages(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def span(text, size=10.0, font="Helvetica", y0=100.0, x0=72.0, block=0, line=0, index=0):
    return {"text": text, "font": font, "size": size,
            "bbox": [x0, y0, x0 + 6.0 * len(text), y0 + size],
            "block": block, "line": line, "span": index}


def page(spans, number=1):
    return {"number": number, "width": 595.0, "height": 842.0, "rotation": 0,
            "spans": spans, "drawings": [], "images": [], "tables": []}


def write_upstream(tmp_path, pages, doc_slug="fixture-doc", outline=None):
    """Lay out an extract_pages step directory the way that step writes it."""
    upstream = tmp_path / "extract_pages"
    (upstream / "pages" / doc_slug).mkdir(parents=True, exist_ok=True)
    index = []
    for record in pages:
        relative = f"pages/{doc_slug}/{record['number']:03d}.json"
        (upstream / relative).write_text(json.dumps(record), encoding="utf-8")
        index.append({"number": record["number"], "file": relative,
                      "width": record["width"], "height": record["height"],
                      "rotation": record["rotation"], "span_count": len(record["spans"])})
    return upstream, [{"doc_slug": doc_slug, "doc_title": "Fixture", "page_count": len(pages),
                       "outline": outline or [], "pages": index}]


def by_slug(nodes):
    return {node.slug: node for node in nodes}


# --- strategy cascade ------------------------------------------------------

def test_the_outline_strategy_wins_when_the_pdf_has_an_outline():
    outline = [{"level": 1, "title": "1 First Chapter", "page": 2, "y": 76.0},
               {"level": 2, "title": "1.1 Introduction", "page": 2, "y": 118.0},
               {"level": 1, "title": "2 Second Chapter", "page": 3, "y": 76.0}]
    nodes, method, _ = detect_structure(load_pages("pages_numbered.json"), outline, 4)

    assert method == "outline"
    assert [n.slug for n in nodes] == ["1-first-chapter", "1-1-introduction", "2-second-chapter"]
    assert nodes[0].number == "1"
    assert nodes[1].title == "Introduction"
    assert all(n.confidence == 1.0 for n in nodes)


def test_the_numbering_strategy_detects_chapters_sections_and_parents():
    nodes, method, _ = detect_structure(load_pages("pages_numbered.json"), [], 4)

    assert method == "numbering"
    assert [n.slug for n in nodes] == ["1-first-chapter", "1-1-introduction", "1-2-figures",
                                       "2-second-chapter", "2-1-methods"]
    assert [n.level for n in nodes] == [1, 2, 2, 1, 2]
    assert all(n.confidence == 0.9 for n in nodes)

    indexed = by_slug(nodes)
    assert indexed["1-first-chapter"].parent is None
    assert indexed["1-1-introduction"].parent == "1-first-chapter"
    assert indexed["1-2-figures"].parent == "1-first-chapter"
    assert indexed["2-1-methods"].parent == "2-second-chapter"


def test_a_numeric_line_at_body_size_is_not_a_heading():
    """`10.5% of trips …` and `2.4 million trips …` are prose. The second one
    even matches the heading pattern; only the font-size guard rejects it."""
    nodes, _, _ = detect_structure(load_pages("pages_numbered.json"), [], 4)

    assert not any("trips" in node.title for node in nodes)


def test_the_font_strategy_ranks_larger_styles_into_levels():
    nodes, method, _ = detect_structure(load_pages("pages_font.json"), [], 2)

    assert method == "font"
    assert [n.title for n in nodes] == ["Introduction", "Methodology", "A sub point",
                                        "Conclusions"]
    assert [n.level for n in nodes] == [1, 1, 2, 1]
    assert all(n.confidence == 0.6 for n in nodes)


def test_the_flat_fallback_fires_when_there_is_no_signal_and_is_logged(tmp_path, make_writer):
    upstream, records = write_upstream(tmp_path, load_pages("pages_flat.json"))
    nodes, method, _ = detect_structure(load_pages("pages_flat.json"), [], 3)

    assert method == "flat"
    assert [n.slug for n in nodes] == ["page-001", "page-002", "page-003"]
    assert all(n.confidence == 0.2 for n in nodes)

    step_dir = tmp_path / "detect_structure"
    step_dir.mkdir()
    writer = make_writer("detect_structure")
    process(records, upstream, step_dir, writer)
    writer.finalize()

    (record,) = json.loads((tmp_path / "output.json").read_text())["results"]
    assert record["detection_method"] == "flat"
    errors = json.loads((step_dir / "errors.json").read_text())
    assert [e["error_type"] for e in errors] == ["LowConfidenceStructure"]


# --- node fields -----------------------------------------------------------

def test_end_page_stops_before_the_next_same_or_higher_level_node():
    nodes, _, _ = detect_structure(load_pages("pages_numbered.json"), [], 4)
    indexed = by_slug(nodes)

    # 1.1 ends on page 2 because 1.2 (same level) starts on page 3.
    assert (indexed["1-1-introduction"].start_page, indexed["1-1-introduction"].end_page) == (2, 2)
    # Chapter 1 runs to page 3 because chapter 2 (higher level) starts on page 4.
    assert (indexed["1-first-chapter"].start_page, indexed["1-first-chapter"].end_page) == (2, 3)
    assert (indexed["1-2-figures"].start_page, indexed["1-2-figures"].end_page) == (3, 3)
    # The last nodes run to the document's last page.
    assert indexed["2-second-chapter"].end_page == 4
    assert indexed["2-1-methods"].end_page == 4


def test_slugs_retain_heading_numbers_and_match_the_repo_slug_pattern():
    nodes, _, _ = detect_structure(load_pages("pages_numbered.json"), [], 4)

    assert by_slug(nodes)["1-1-introduction"].title == "Introduction"
    for node in nodes:
        assert SLUG_RE.match(node.slug), node.slug


def test_a_repeated_heading_gets_a_numeric_suffix():
    pages = [page([span("1 First Chapter", size=18.0, font="Helvetica-Bold", y0=76.0, block=0),
                   span("1.1 Introduction", size=14.0, font="Helvetica-Bold", y0=118.0, block=1),
                   span("Body text about walking and cycling in the city.", y0=160.0, block=2)],
                  number=1),
             page([span("1.1 Introduction", size=14.0, font="Helvetica-Bold", y0=76.0, block=0),
                   span("Body text continued from the preceding page.", y0=118.0, block=1)],
                  number=2)]

    nodes, _, _ = detect_structure(pages, [], 2)

    assert [n.slug for n in nodes] == ["1-first-chapter", "1-1-introduction",
                                       "1-1-introduction-2"]


# --- override merge --------------------------------------------------------

def test_merge_overrides_replaces_a_title_and_leaves_other_nodes_alone():
    nodes, _, _ = detect_structure(load_pages("pages_numbered.json"), [], 4)
    before = {n.slug: n.title for n in nodes}

    merged, errors = merge_overrides(
        nodes, [{"slug": "1-1-introduction", "title": "Introduction and context"}], 4)

    assert errors == []
    indexed = by_slug(merged)
    assert indexed["1-1-introduction"].title == "Introduction and context"
    assert indexed["1-1-introduction"].slug == "1-1-introduction"
    assert indexed["1-1-introduction"].start_page == 2
    for slug, title in before.items():
        if slug != "1-1-introduction":
            assert indexed[slug].title == title


def test_merge_overrides_can_flatten_a_staircase_outline():
    """Some PDFs' own bookmark outlines have a 'staircase' bug: each heading
    nested one level deeper than the last, never returning to level 1, even
    though the headings are all the same visual level in the document. The
    override.json escape hatch fixes this by patching `level`, which must
    recompute `parent` for every affected node, not just the patched one."""
    outline = [{"level": 1, "title": "Foreword", "page": 1, "y": 0.0},
               {"level": 1, "title": "Preface", "page": 1, "y": 10.0},
               {"level": 2, "title": "Introduction", "page": 2, "y": 0.0},
               {"level": 3, "title": "Safe System Approach", "page": 3, "y": 0.0},
               {"level": 4, "title": "Vision Zero", "page": 4, "y": 0.0},
               {"level": 4, "title": "Abbreviations", "page": 5, "y": 0.0}]
    nodes, method, _ = detect_structure([], outline, 5)
    assert method == "outline"

    merged, errors = merge_overrides(
        nodes,
        [{"slug": slug, "level": 1} for slug in
         ("introduction", "safe-system-approach", "vision-zero", "abbreviations")],
        5)

    assert errors == []
    indexed = by_slug(merged)
    assert all(indexed[slug].level == 1 for slug in
               ("foreword", "introduction", "safe-system-approach", "vision-zero",
                "abbreviations"))
    assert all(indexed[slug].parent is None for slug in
               ("foreword", "introduction", "safe-system-approach", "vision-zero",
                "abbreviations"))
    assert [n.order for n in merged] == sorted(n.order for n in merged)


def _two_column_outline_nodes():
    """Two section headings side by side on one baseline (emra p6 shape): the
    one-dimensional boundary model cannot separate them."""
    outline = [{"level": 1, "title": "Introduction", "page": 1, "y": 50.0},
               {"level": 2, "title": "Vision", "page": 2, "y": 396.8},
               {"level": 2, "title": "Regional Assembly", "page": 2, "y": 396.8},
               {"level": 1, "title": "Next Steps", "page": 4, "y": 50.0}]
    nodes, method, _ = detect_structure([], outline, 5)
    assert method == "outline"
    return nodes


def test_merge_overrides_drop_removes_a_node_and_its_predecessor_absorbs_it():
    nodes = _two_column_outline_nodes()
    assert validate_split(nodes, 5)  # duplicate boundary before the override

    merged, errors = merge_overrides(nodes, [{"slug": "regional-assembly", "drop": True}], 5)

    assert errors == []
    assert [n.slug for n in merged] == ["introduction", "vision", "next-steps"]
    vision = by_slug(merged)["vision"]
    assert vision.parent == "introduction"
    assert vision.end_page == 3  # runs on to the page before `next-steps`
    assert validate_split(merged, 5) == []


def test_merge_overrides_drop_must_be_alone_and_literally_true():
    nodes = _two_column_outline_nodes()

    merged, errors = merge_overrides(
        nodes, [{"slug": "regional-assembly", "drop": True, "title": "x"},
                {"slug": "vision", "drop": "yes"}], 5)

    assert [e["error_type"] for e in errors] == ["MalformedOverride", "MalformedOverride"]
    assert [n.slug for n in merged] == [n.slug for n in nodes]


def test_merge_overrides_reports_a_slug_that_no_longer_exists():
    nodes, _, _ = detect_structure(load_pages("pages_numbered.json"), [], 4)

    merged, errors = merge_overrides(nodes, [{"slug": "1-9-mystery", "title": "Mystery"}], 4)

    assert [n.slug for n in merged] == [n.slug for n in nodes]
    assert [e["error_type"] for e in errors] == ["UnknownOverrideSlug"]
    assert "1-9-mystery" in errors[0]["error_message"]


def test_the_fixture_pdf_detects_as_two_chapters_with_one_section_each():
    """The fixture's tree is a fixed contract: every later step's golden output
    is written against exactly these four nodes."""
    doc = pymupdf.open(FIXTURES / "fixture.pdf")
    pages = [extract_page(doc[i], i + 1) for i in range(doc.page_count)]

    nodes, method, _ = detect_structure(pages, [], doc.page_count)

    assert method == "numbering"
    assert [(n.level, n.slug, n.start_page, n.end_page) for n in nodes] == [
        (1, "1-first-chapter", 2, 3),
        (2, "1-1-introduction", 2, 3),
        (1, "2-second-chapter", 4, 4),
        (2, "2-1-methods", 4, 4),
    ]


def test_process_applies_the_override_file(tmp_path, make_writer):
    upstream, records = write_upstream(tmp_path, load_pages("pages_numbered.json"))
    step_dir = tmp_path / "detect_structure"
    step_dir.mkdir()
    (step_dir / "override.json").write_text(json.dumps(
        {"fixture-doc": [{"slug": "1-1-introduction", "title": "Introduction and context"}]}),
        encoding="utf-8")

    writer = make_writer("detect_structure")
    process(records, upstream, step_dir, writer)
    writer.finalize()

    (record,) = json.loads((tmp_path / "output.json").read_text())["results"]
    assert record["detection_method"] == "numbering"
    assert record["overridden"] is True
    node = next(n for n in record["nodes"] if n["slug"] == "1-1-introduction")
    assert node["title"] == "Introduction and context"
    assert node["title_source"] == "override"
    assert node["artefact_title"] is False
    assert set(node) == {"level", "number", "title", "slug", "start_page", "start_y",
                         "end_page", "confidence", "parent", "order",
                         "artefact_title", "title_source"}


# --- TOC-name helpers ------------------------------------------------------

def test_normalize_heading_text_strips_control_chars_and_punctuation():
    assert normalize_heading_text("  Executive\u2009Summary\x08  ") == "executive summary"
    assert normalize_heading_text("Introduction .....") == "introduction"
    assert normalize_heading_text("Glossary\u2026") == "glossary"
    assert normalize_heading_text("1.1 Purpose of National Roads 2040") == \
        "1.1 purpose of national roads 2040"


def test_is_heading_candidate_rejects_junk():
    assert is_heading_candidate("Introduction")
    assert not is_heading_candidate("")
    assert not is_heading_candidate("123")
    assert not is_heading_candidate("x")
    assert not is_heading_candidate("Intro....")
    assert not is_heading_candidate("\u2022 bullet")
    assert not is_heading_candidate("\u20ac100 million")


def test_running_header_texts_threshold():
    pages = []
    for i in range(5):
        spans = [span("Running Header", size=8.0, block=0, line=0, y0=10.0)]
        if i == 0:
            spans.append(span("One-off title", size=12.0, block=1, line=0, y0=50.0))
        pages.append(page(spans, number=i + 1))
    running = running_header_texts(pages)
    assert "running header" in running
    assert "one-off title" not in running


def test_parse_toc_detects_page_and_parses_entries():
    body = 10.0
    toc_page = page([
        span("Contents", size=16.0, y0=40.0, block=0),
        span("Introduction", size=12.0, y0=80.0, block=1),
        span("3", size=12.0, y0=80.0, x0=540.0, block=2),
        span("Methodology", size=12.0, y0=95.0, block=3),
        span("5", size=12.0, y0=95.0, x0=540.0, block=4),
        span("Abbreviations", size=12.0, y0=110.0, block=5),
        span("12", size=12.0, y0=110.0, x0=540.0, block=6),
    ], number=2)
    entries, toc_pages, level_signal, flags = parse_toc([toc_page], body)

    assert toc_pages == [2]
    assert [e["title"] for e in entries] == ["Introduction", "Methodology", "Abbreviations"]
    assert [e["furniture"] for e in entries] == [False, False, True]
    assert flags["right_page_number"] is True


def test_parse_toc_infers_levels_from_numbering():
    body = 10.0
    toc_page = page([
        span("Contents", size=16.0, y0=40.0, block=0),
        span("1 Introduction", size=12.0, y0=80.0, block=1),
        span("1.1 Background", size=12.0, y0=95.0, block=2),
        span("2 Method", size=12.0, y0=110.0, block=3),
    ], number=2)
    entries, _, level_signal, _ = parse_toc([toc_page], body)

    assert level_signal == "numbering"
    assert [e["level"] for e in entries] == [1, 2, 1]


def test_find_occurrences_number_tolerant_alias():
    body = 10.0
    pages = [
        page([span("1.1 Introduction", size=14.0, y0=80.0, block=0)], number=3),
        page([span("Introduction", size=14.0, y0=80.0, block=0)], number=4),
    ]
    index = build_occurrence_index(pages, set(), set(), body)
    occs = find_occurrences(index, "Introduction")
    assert sorted(o["page"] for o in occs) == [3, 4]


def test_build_occurrence_index_excludes_toc_pages_and_running_headers():
    body = 10.0
    pages = [
        page([span("Introduction", size=14.0, y0=80.0, block=0)], number=2),
        page([span("Introduction", size=14.0, y0=80.0, block=0)], number=3),
    ]
    running = running_header_texts(pages)
    assert "introduction" in running  # on both pages
    index = build_occurrence_index(pages, {2}, running, body)
    assert find_occurrences(index, "Introduction") == []


def test_score_occurrence_and_floor():
    body = 10.0
    assert score_occurrence({"size": 14.0, "bold": False, "isolated": True}, body) == \
        14.0 / 10.0 + 0.3
    assert score_occurrence({"size": 14.0, "bold": True, "isolated": True}, body) == \
        14.0 / 10.0 + 0.5 + 0.3

    assert _below_score_floor({"size": 10.0, "bold": False}, body) is True
    assert _below_score_floor({"size": 10.5, "bold": False}, body) is False
    assert _below_score_floor({"size": 8.0, "bold": True}, body) is False


def test_validate_split_flags_junk_duplicate_and_gap():
    junk = Node(level=1, number=None, title="", slug="empty",
                start_page=4, start_y=80.0, end_page=4)
    assert any("empty" in i for i in validate_split([junk], 4))

    a = Node(level=1, number=None, title="A", slug="a", start_page=2, start_y=80.0, end_page=4)
    b = Node(level=1, number=None, title="B", slug="b", start_page=2, start_y=80.0, end_page=4)
    assert any("duplicate" in i for i in validate_split([a, b], 4))

    early = Node(level=1, number=None, title="Intro", slug="intro",
                 start_page=2, start_y=1.0, end_page=2)
    late = Node(level=1, number=None, title="End", slug="end",
                start_page=5, start_y=1.0, end_page=5)
    gaps = [i for i in validate_split([early, late], 5) if "gap" in i]
    assert len(gaps) == 2  # pages 3 and 4; page 1 is front matter, not a gap


def test_validate_split_valid_tree_has_no_issues():
    a = Node(level=1, number=None, title="Intro", slug="intro",
             start_page=2, start_y=1.0, end_page=3)
    b = Node(level=2, number=None, title="Detail", slug="detail",
             start_page=4, start_y=1.0, end_page=5)
    assert validate_split([a, b], 5) == []


# --- reading order ---------------------------------------------------------

def test_reading_order_puts_header_then_title_then_body_then_footer():
    """SMP foreword page 6: raw span order is header, footer, body, then the
    40pt `Foreword` title last. Reading order is top to bottom."""
    lines = reading_order_lines(load_pages("pages_two_column.json")[0])
    texts = [l.text for l in lines]

    assert texts[0].startswith("National Sustainable Mobility Policy")
    assert texts[-1] == "4"  # footer page number, bottom-most and left-most
    assert texts.index("Foreword") < texts.index(
        next(t for t in texts if t.startswith("The National Sustainable Mobility Policy provides")))
    # y is monotonically non-decreasing up to the grid, so nothing is out of order
    ys = [round(l.y0 / READING_ORDER_Y_GRID) for l in lines]
    assert ys == sorted(ys)


def test_reading_order_sorts_same_baseline_lines_left_to_right():
    """The two columns of page 6 share baselines; the left column's line
    precedes the right column's line at the same y."""
    lines = reading_order_lines(load_pages("pages_two_column.json")[0])
    texts = [l.text for l in lines]
    left = texts.index(next(t for t in texts if t.startswith("The National Sustainable")))
    right = texts.index(next(t for t in texts if t.startswith("in rural areas and that")))

    assert left + 1 == right


def test_reading_order_ignores_sub_grid_baseline_noise():
    spans = [span("right", y0=100.2, x0=300.0, block=0, line=0),
             span("left", y0=100.0, x0=72.0, block=1, line=0),
             span("below", y0=140.0, x0=72.0, block=2, line=0)]
    assert [l.text for l in reading_order_lines(page(spans))] == ["left", "right", "below"]


# --- toc_filtering ---------------------------------------------------------

def _smp_toc_parse():
    """SMP page 4 (the TOC), page 6, and eight further body pages (copies of
    page 28 renumbered) so the running-header lead repeats on enough pages,
    and `Foreword`, which appears on pages 4 and 6, stays below the
    running-header fraction as it does in the full 60-page document."""
    pages = load_pages("pages_smp_toc.json") + load_pages("pages_two_column.json")
    for number in range(10, 18):
        pages.append({**load_pages("pages_smp_quote.json")[0], "number": number})
    return parse_toc(pages, 10.0)


def test_toc_filtering_skips_the_footer_number_and_the_running_header():
    entries, toc_pages, _signal, _flags = _smp_toc_parse()
    titles = [e["title"] for e in entries]

    assert toc_pages == [4]
    # the footer `2` is not a section number; the only numbered entries are the
    # `Chapter N` labels, which are read as heading numbers
    assert not any(e["number"] == "2" and not e["label"] for e in entries)
    assert not any(e["title"] == "2" for e in entries)
    assert not any("National Sustainable Mobility Policy" in t for t in titles)


def test_toc_filtering_starts_at_foreword_and_the_title_line_is_not_an_entry():
    entries, _pages, _signal, _flags = _smp_toc_parse()
    titles = [e["title"] for e in entries]

    assert titles[:3] == ["Foreword", "Summary", "Introduction"]
    assert not any(t.lower() in ("table of contents", "contents") for t in titles)


def test_toc_filtering_skipped_footer_adds_no_indent_bucket_so_levels_are_flat():
    """The footer line (x0 ~ 43) used to become a bogus entry whose x0 made
    `_infer_levels` see two indent buckets and push every real entry to
    level 2. With it skipped, all entries share one left edge, so the levels
    come from the `Chapter N` labels and never from indentation."""
    entries, _pages, signal, _flags = _smp_toc_parse()

    assert signal == "label"
    assert entries and len({e["x0"] for e in entries}) == 1


def test_toc_filtering_skips_a_bare_page_number_at_the_left_edge():
    spans = [span("Contents", size=20.0, y0=60.0, block=0),
             span("First Chapter", y0=120.0, block=1),
             span("5", y0=120.0, x0=500.0, block=1, line=1),
             span("Second Chapter", y0=140.0, block=2),
             span("9", y0=140.0, x0=500.0, block=2, line=1),
             span("3", y0=800.0, x0=40.0, block=3)]  # footer, left edge
    entries, flags = _parse_toc_page(page(spans))

    assert [e["title"] for e in entries] == ["First Chapter", "Second Chapter"]


# --- toc_page_exclusion ----------------------------------------------------

def _body_page(number, heading, size=18.0):
    """A body page: one bold numbered heading and 9pt prose, so 9pt is body."""
    spans = [span(heading, size=size, font="Helvetica-Bold", y0=60.0, block=0)]
    for row in range(12):
        spans.append(span("Prose set at nine points runs on for a good while here.",
                          size=9.0, y0=100.0 + row * 12.0, block=1 + row))
    return page(spans, number=number)


def test_toc_page_exclusion_numbering_and_font_skip_a_dot_leader_toc_page():
    emra = load_pages("pages_emra_toc.json")[0]  # real emra page 2: dot-leader TOC lines

    assert from_numbering([emra], 9.0), "sanity: the TOC lines are heading-like at this body size"
    assert from_numbering([emra], 9.0, skip_pages={2}) == []
    assert from_font_hierarchy([emra], 9.0, skip_pages={2}) == []


def test_toc_page_exclusion_applies_on_the_fallback_path():
    """TOC detected but nothing in the body matches it: match rate 0, below the
    gate, so the cascade falls back — and must still skip the TOC page."""
    pages = [load_pages("pages_emra_toc.json")[0],
             _body_page(3, "1 Alpha Chapter"),
             _body_page(4, "2 Beta Chapter")]

    nodes, method, report = detect_structure(pages, [], 4)

    assert report is not None and report["match_rate"] < 0.6  # the fallback fired
    assert method == "numbering"
    assert [n.title for n in nodes] == ["Alpha Chapter", "Beta Chapter"]
    assert all(n.start_page != 2 for n in nodes)
    assert not any("...." in n.title for n in nodes)


def test_toc_page_exclusion_legacy_cascade_takes_the_toc_page_set():
    emra = load_pages("pages_emra_toc.json")[0]
    pages = [emra, _body_page(3, "1 Alpha Chapter"), _body_page(4, "2 Beta Chapter")]

    with_toc, _ = _legacy_cascade(pages, 9.0)
    without_toc, _ = _legacy_cascade(pages, 9.0, {2})

    assert any(n.start_page == 2 for n in with_toc)
    assert not any(n.start_page == 2 for n in without_toc)


def _chapter(number, title, page):
    from steps.detect_structure.process import _make

    return _make(1, number, title, page, 0.0, 0.95)


def _chapter_entry(number, title):
    return {"title": title, "number": number, "level": 1}


def test_toc_page_exclusion_supplement_adds_nothing_from_a_toc_page():
    toc_page = page([span("Contents", size=20.0, font="Helvetica-Bold", y0=60.0, block=0),
                     span("1.9 Orphan Heading", size=14.0, font="Helvetica-Bold", y0=120.0, block=1)],
                    number=2)
    body = _body_page(3, "1.1 Alpha Section")
    chapters, entries = [_chapter("1", "Alpha", 1)], [_chapter_entry("1", "Alpha")]

    assert [n.title for n in _supplement_numbered_nodes([toc_page, body], 9.0, chapters, entries,
                                                        set(), {2})
            if n.level == 2] == ["Alpha Section"]
    assert "Orphan Heading" in [n.title for n in
                                _supplement_numbered_nodes([toc_page, body], 9.0, chapters,
                                                           entries, set())]


# --- title_cleanup ---------------------------------------------------------

def test_title_cleanup_strips_the_leading_pipe_from_a_real_nifti_toc_page():
    """Nifti page 3 lists `1.2 | Investing in Transport`. The running header
    (`National Investment Framework … | Overview`) repeats, so a second copy of
    the page gives it the two pages it needs to be recognised."""
    toc = load_pages("pages_nifti_toc.json")[0]
    header = toc["spans"][:2]  # the two spans that make up the running header
    # Nine further pages carrying only the same running header, so it repeats
    # on enough pages to be recognised while the TOC entries do not.
    fillers = [page([{**header[0], "block": 0, "line": 0, "span": 0},
                     {**header[1], "block": 0, "line": 0, "span": 1},
                     span("Body text on a later page.", size=10.0, y0=120.0, block=1)],
                    number=number)
               for number in range(10, 19)]
    entries, toc_pages, _signal, _flags = parse_toc([toc] + fillers, 10.0)
    titles = [e["title"] for e in entries]

    assert toc_pages == [3]
    assert "Investing in Transport" in titles
    assert not any("|" in t for t in titles)


def test_a_numbered_line_whose_title_starts_lowercase_is_not_a_heading():
    """A wrapped sentence can begin with a number (`26 weather events. The Q4
    published United Nations...`, CAP 2024 Q3-Q4); a heading's title starts
    with a capital, so the lowercase start rules it out."""
    pg = page([
        span("26 weather events. The Q4 published United Nations", size=12.0, y0=100.0, line=0),
        span("2 Agriculture", size=12.0, y0=200.0, line=1),
    ])
    titles = [n.title for n in from_numbering([pg], 10.0)]

    assert titles == ["Agriculture"]


def test_title_cleanup_strips_control_characters_from_a_matched_heading():
    nodes = from_numbering(load_pages("pages_ev_heading.json"), 10.0)
    by_number = {n.number: n for n in nodes}

    assert by_number["1.1"].title.startswith("National and international")
    assert all("\x07" not in n.title and "\x07" not in n.slug for n in nodes)
    assert by_number["1.1"].slug.startswith("1-1-national-and-international")


def test_title_cleanup_helper_handles_each_fragment():
    assert clean_title("| Investing in Transport") == "Investing in Transport"
    assert clean_title("-Moving towards") == "Moving towards"
    assert clean_title("1.1 \x07National") == "1.1 National"
    assert clean_title("  Spaced   out  ") == "Spaced out"


def test_title_cleanup_does_not_launder_a_bullet_into_a_title():
    """`- 21.3 metres length` is a bullet; cleanup must leave it for the
    heading-candidate guard to reject, not turn it into a passing title."""
    assert clean_title("- 21.3 metres length") == "- 21.3 metres length"
    assert not is_heading_candidate(clean_title("- 21.3 metres length"))


def test_title_cleanup_interior_dot_leaders_are_rejected_not_cleaned():
    leader = page([span("1.1 Landscape and Visual ......... 23", size=14.0, font="Helvetica-Bold",
                        y0=60.0, block=0),
                   span("Prose set at nine points runs on for a good while here.", size=9.0,
                        y0=100.0, block=1)], number=5)

    assert clean_title("Landscape and Visual ......... 23") == "Landscape and Visual ......... 23"
    assert from_numbering([leader], 9.0) == []
    assert from_font_hierarchy([leader], 9.0) == []


# --- cascade_guard ---------------------------------------------------------

def _titles(nodes):
    return [n.title for n in nodes]


def test_cascade_guard_a_lone_chapter_numeral_makes_no_node_but_the_title_survives():
    """SMP page 9: a 119pt `1`, a 32pt `CHAPTER`, and the real 37pt title."""
    nodes = from_font_hierarchy(load_pages("pages_smp_opener.json"), 10.0)

    assert "1" not in _titles(nodes)
    assert "Introduction" in _titles(nodes)


def test_cascade_guard_a_pull_quote_glyph_makes_no_node():
    """SMP page 28: a 70pt quote glyph followed by the real `Targets` heading."""
    pages = load_pages("pages_smp_quote.json")
    nodes = from_font_hierarchy(pages, 10.0)

    assert not [t for t in _titles(nodes) if t.strip(' "\u201d\u201c') == ""]
    assert "Targets" in _titles(nodes)


def test_cascade_guard_cover_text_numeral_makes_no_node():
    """Action plan cover: `2040` (the Project Ireland logo) is set at heading size."""
    nodes = from_font_hierarchy(load_pages("pages_actionplan_cover.json"), 10.0)

    assert "2040" not in _titles(nodes)
    assert not any(t.isdigit() for t in _titles(nodes))


def test_cascade_guard_a_map_glyph_makes_no_node():
    pages = load_pages("pages_gda_glyph.json")
    nodes = from_font_hierarchy(pages, body_size(pages))

    assert nodes, "sanity: the map page still yields real headings"
    assert not [t for t in _titles(nodes) if len(t) == 1]


def test_cascade_guard_joins_a_wrapped_heading_into_one_node():
    """Action plan page 3: `Safe and Green` / `Mobility`, both 33.4pt bold."""
    nodes = from_font_hierarchy(load_pages("pages_actionplan_join.json"), 10.0)

    assert "Safe and Green Mobility" in _titles(nodes)
    assert "Safe and Green" not in _titles(nodes)
    assert "Mobility" not in _titles(nodes)


def test_cascade_guard_joins_the_cover_title_lines():
    nodes = from_font_hierarchy(load_pages("pages_actionplan_cover.json"), 10.0)

    assert "National Sustainable Mobility Policy" in _titles(nodes)


def test_cascade_guard_numbering_joins_a_wrapped_numbered_heading():
    nodes = from_numbering(load_pages("pages_ev_heading.json"), 10.0)
    by_number = {n.number: n for n in nodes}

    assert by_number["1.1"].title == "National and international policy context"


def test_cascade_guard_does_not_join_lines_in_separate_columns():
    """SMP page 6: two body columns share a baseline and a type size. Their
    lines sit next to each other in reading order, but are never continuations
    of one another: a continuation is the line directly below, in-column."""
    lines = reading_order_lines(load_pages("pages_two_column.json")[0])
    left = next(l for l in lines if l.text.startswith("The National Sustainable"))
    right = next(l for l in lines if l.text.startswith("in rural areas and that"))

    assert abs(left.y0 - right.y0) < 1.0  # same baseline, different column
    follow = _heading_continuation(left, lines)
    assert follow is None or lines[follow] is not right
    assert follow is not None and lines[follow].bbox[0] == left.bbox[0]  # the in-column line below


def test_cascade_guard_join_is_bounded_by_the_gap_constant():
    near = [span("Wrapped", size=20.0, font="Helvetica-Bold", y0=100.0, block=0),
            span("Heading", size=20.0, font="Helvetica-Bold", y0=124.0, block=1)]
    far = [span("Wrapped", size=20.0, font="Helvetica-Bold", y0=100.0, block=0),
           span("Heading", size=20.0, font="Helvetica-Bold", y0=170.0, block=1)]
    different_style = [span("Wrapped", size=20.0, font="Helvetica-Bold", y0=100.0, block=0),
                       span("Heading", size=20.0, font="Helvetica", y0=124.0, block=1)]
    sentence = [span("A full sentence.", size=20.0, font="Helvetica-Bold", y0=100.0, block=0),
                span("Heading", size=20.0, font="Helvetica-Bold", y0=124.0, block=1)]

    def joins(spans):
        lines = reading_order_lines(page(spans))
        return _heading_continuation(lines[0], lines) is not None

    assert joins(near)
    assert not joins(far)
    assert not joins(different_style)
    assert not joins(sentence)


# --- validate_split: level invariant (6.1) ----------------------------------

def _n(slug, level, start, end, title="A heading"):
    return Node(level=level, number=None, title=title, slug=slug,
                start_page=start, start_y=1.0, end_page=end)


def test_validate_split_flags_a_tree_with_no_level_1_node():
    """The `sustainable-mobility-policy` failure: every node is level 2, so
    the tree has a single level — a 'more than one level' condition would
    miss it. The invariant is unconditional."""
    tree = [_n("a", 2, 1, 2, "Alpha"), _n("b", 2, 3, 4, "Beta")]

    issues = validate_split(tree, 4)

    assert len(issues) == 1 and "no level-1 node" in issues[0]


def test_validate_split_flags_a_deeper_tree_with_no_level_1_node():
    tree = [_n("a", 2, 1, 2, "Alpha"), _n("b", 3, 3, 4, "Beta")]
    assert any("no level-1 node" in i for i in validate_split(tree, 4))


def test_validate_split_accepts_a_flat_all_level_1_tree():
    tree = [_n("a", 1, 1, 2, "Alpha"), _n("b", 1, 3, 4, "Beta")]
    assert validate_split(tree, 4) == []


def test_validate_split_an_empty_tree_has_no_level_issue():
    assert validate_split([], 4) == []


# --- validation_gate (6.2) ---------------------------------------------------

def _run_process(tmp_path, make_writer, outline=None, overrides=None, pages="pages_numbered.json"):
    upstream, records = write_upstream(tmp_path, load_pages(pages), outline=outline)
    step_dir = tmp_path / "detect_structure"
    step_dir.mkdir()
    writer = make_writer("detect_structure")
    process(records, upstream, step_dir, writer, overrides=overrides or {})
    writer.finalize()
    (record,) = json.loads((tmp_path / "output.json").read_text())["results"]
    errors = json.loads((step_dir / "errors.json").read_text())
    return record, [e for e in errors if e["error_type"] == "InvalidStructure"]


def test_validation_gate_flags_an_invalid_tree_and_still_writes_it(tmp_path, make_writer):
    outline = [{"level": 2, "title": "Alpha", "page": 2, "y": 76.0},
               {"level": 2, "title": "Beta", "page": 3, "y": 76.0}]

    record, flagged = _run_process(tmp_path, make_writer, outline=outline)

    assert [n["level"] for n in record["nodes"]] == [2, 2]  # written unaltered
    assert len(flagged) == 1
    assert flagged[0]["context"]["doc_slug"] == "fixture-doc"
    assert flagged[0]["context"]["check"] == "no-level-1-node"
    assert flagged[0]["context"]["value"] == [2]


def test_validation_gate_runs_after_overrides(tmp_path, make_writer):
    """A junk title introduced by an override is still caught."""
    overrides = {"fixture-doc": [{"slug": "1-1-introduction", "title": "1"}]}

    record, flagged = _run_process(tmp_path, make_writer, overrides=overrides)

    assert record["overridden"] is True
    assert [f["context"]["check"] for f in flagged] == ["non-heading-title"]
    assert flagged[0]["context"]["value"] == "1"


def test_validation_gate_a_valid_tree_records_nothing(tmp_path, make_writer):
    _record, flagged = _run_process(tmp_path, make_writer)

    assert flagged == []


def test_validation_gate_flags_a_duplicate_boundary(tmp_path, make_writer):
    outline = [{"level": 1, "title": "Alpha", "page": 2, "y": 76.0},
               {"level": 1, "title": "Beta", "page": 2, "y": 76.0}]

    _record, flagged = _run_process(tmp_path, make_writer, outline=outline)

    assert [f["context"]["check"] for f in flagged] == ["duplicate-boundary"]


def test_page_lines_keeps_the_raw_span_order_other_steps_rely_on():
    """`clean_text` and `extract_figures` share `page_lines`; it must not sort."""
    raw = page_lines(load_pages("pages_two_column.json")[0])
    ordered = reading_order_lines(load_pages("pages_two_column.json")[0])

    assert [l.text for l in raw][:2] == ["National Sustainable Mobility Policy | Foreword", "4"]
    assert [l.text for l in ordered][-1] == "4"
    assert sorted(l.text for l in raw) == sorted(l.text for l in ordered)


def test_page_lines_drops_an_icon_font_glyph_set_before_a_heading():
    """Cycle Design Manual: every section heading follows a 30pt FontAwesome
    glyph (`¨`) on the same line. Glued on, it hid the heading number and
    title, and as the largest span it set the line's size and font."""
    lines = page_lines(page([
        span("¨", size=30.0, font="FontAwesome", x0=36.0, y0=60.0, index=0),
        span("1.1 General", size=20.0, font="GothamBold", x0=73.0, y0=62.0, index=1),
    ]))

    assert [(l.text, l.size, l.font, l.lead) for l in lines] == [
        ("1.1 General", 20.0, "GothamBold", "1.1 General")]
    assert lines[0].bbox[0] == 73.0


def test_page_lines_drops_a_line_that_is_only_an_icon_font_glyph():
    lines = page_lines(page([span("¨", size=30.0, font="FontAwesome")]))

    assert lines == []


def test_outline_entry_resolves_past_an_icon_font_glyph():
    pages = [page([
        span("¨", size=30.0, font="FontAwesome", x0=36.0, y0=60.0, index=0),
        span("1.1 General", size=20.0, font="GothamBold", x0=73.0, y0=62.0, index=1),
        span("¨", size=30.0, font="FontAwesome", x0=297.0, y0=156.0, line=1, index=0),
        span("1.2 Use of Guidance", size=20.0, font="GothamBold", x0=333.0, y0=158.0, line=1, index=1),
    ], number=6)]
    outline = [{"title": "1.1 General", "page": 6, "level": 2},
               {"title": "1.2 Use of Guidance", "page": 6, "level": 2}]

    resolved, problems = resolve_outline_positions(outline, pages)

    assert problems == []
    assert [e["y"] for e in resolved] == [62.0, 158.0]


# --- joined runs in columns -------------------------------------------------

def _index_for(pages):
    body = body_size(pages)
    return build_occurrence_index(pages, set(), running_header_texts(pages), body), body


def test_joined_runs_join_two_spans_emitted_on_one_baseline():
    """All-island page 139: `Appendix C |` and `Mitigation and Monitoring
    Measures` are separate line groups on one baseline. Raw adjacency used to
    join them; reading order must still join them, across a tiny horizontal gap."""
    pages = load_pages("pages_allisland_appendix.json")
    index, _body = _index_for(pages)

    occurrences = index.get(normalize_heading_text("Appendix C | Mitigation and Monitoring Measures"), [])

    assert occurrences and occurrences[0]["page"] == 139


def test_joined_runs_join_a_wrapped_heading_across_an_interleaved_column():
    """Moving Together page 26: `Economic and Financial` / `Sustainability`
    wrap down the left column while right-column body lines interleave in
    reading order. The run follows the column, not the row."""
    pages = load_pages("pages_moving_together_column.json")
    index, _body = _index_for(pages)

    occurrences = index.get(normalize_heading_text("Economic and Financial Sustainability"), [])

    assert occurrences and occurrences[0]["page"] == 26


def test_joined_runs_do_not_join_two_columns_on_one_baseline():
    """SMP page 6 is one visual row of two columns; no run may splice them."""
    page_record = {**load_pages("pages_two_column.json")[0], "number": 1}
    index, body = _index_for([page_record])
    lines = reading_order_lines(page_record)
    left = next(l for l in lines if l.text.startswith("The National Sustainable"))
    right = next(l for l in lines if l.text.startswith("in rural areas and that"))

    assert abs(left.y0 - right.y0) < 1.0
    assert normalize_heading_text(f"{left.text} {right.text}") not in index


def test_toc_pages_are_read_column_by_column():
    """Emra page 2 is a two-column contents page: the left column's chapters
    come before the right column's, not interleaved row by row."""
    from steps.detect_structure.process import _toc_reading_order

    lines = _toc_reading_order(load_pages("pages_emra_toc.json")[0])
    texts = [l.text for l in lines]
    chapter_1 = texts.index("CHAPTER 1:")
    chapter_4 = texts.index("CHAPTER 4:")

    assert chapter_1 < chapter_4
    assert all(i < chapter_4 for i, t in enumerate(texts) if t.startswith(("1.", "2.", "3.")))


def test_outline_resolve_positions_uses_title_line_y_and_reports_misses():
    pg = page([span("1. Overview", y0=80.0, index=0, line=0),
               span("body text here", y0=120.0, index=1, line=1),
               span("2. Wrapped", y0=300.0, index=2, line=2, block=1),
               span("Heading Title", y0=316.0, index=3, line=3, block=1)], number=5)
    outline = [{"level": 1, "title": "1.\tOverview", "page": 5},
               {"level": 1, "title": "2. Wrapped Heading Title", "page": 5},
               {"level": 1, "title": "Missing", "page": 5},
               {"level": 1, "title": "Given", "page": 5, "y": 42.0}]
    resolved, problems = resolve_outline_positions(outline, [pg])
    assert resolved[0]["y"] == 80.0
    assert resolved[1]["y"] == 300.0
    assert not resolved[2].get("y")
    assert resolved[3]["y"] == 42.0
    assert [p["error_type"] for p in problems] == ["OutlineEntryUnresolved"]
    assert problems[0]["context"] == {"title": "Missing", "page": 5}


def _craft_pages():
    return load_pages("pages_recreational_craft_outline.json")


def test_outline_resolve_chains_three_lines_and_skips_the_running_header():
    outline = [{"level": 3, "title": "1.2.3 The International Convention for the prevention of pollution from ships (MARPOL)", "page": 40}]
    resolved, problems = resolve_outline_positions(outline, _craft_pages())
    assert problems == []
    assert round(resolved[0]["y"], 1) == 39.0 and resolved[0]["page"] == 40


def test_outline_resolve_chains_a_three_line_title_on_page_65():
    outline = [{"level": 2, "title": "1.8.1 Merchant Shipping (Salvage and Wreck) Act 1993 \u2013 Wrecks and stranded vessels", "page": 65}]
    resolved, problems = resolve_outline_positions(outline, _craft_pages())
    assert problems == []
    assert round(resolved[0]["y"], 1) == 478.4


def test_outline_resolve_keeps_a_numeric_continuation_line_as_title_text():
    # The second line starts `13.7 metres`, which must not be read as a section number.
    outline = [{"level": 4, "title": "1.5.2.2 Recreational craft less than 13.7 metres in length", "page": 62}]
    resolved, problems = resolve_outline_positions(outline, _craft_pages())
    assert problems == []
    assert round(resolved[0]["y"], 1) == 39.6


def test_outline_resolve_falls_back_to_the_previous_page_on_an_exact_miss():
    outline = [{"level": 1, "title": "1.8 Other legislation and considerations", "page": 66},
               {"level": 2, "title": "1.8.1 Merchant Shipping (Salvage and Wreck) Act 1993 \u2013 Wrecks and stranded vessels", "page": 66}]
    resolved, problems = resolve_outline_positions(outline, _craft_pages())
    assert problems == []
    assert (resolved[0]["page"], round(resolved[0]["y"], 1)) == (65, 446.3)
    assert (resolved[1]["page"], round(resolved[1]["y"], 1)) == (65, 478.4)


def test_outline_resolve_never_moves_a_title_found_on_its_stated_page():
    pages = _craft_pages()
    outline = [{"level": 1, "title": "1.8 Other legislation and considerations", "page": 65}]
    resolved, problems = resolve_outline_positions(outline, pages)
    assert problems == [] and (resolved[0]["page"], round(resolved[0]["y"], 1)) == (65, 446.3)
    # The same title present on both pages stays on the stated page.
    twin = [{**pages[2], "number": 66, "spans": [dict(s) for s in pages[1]["spans"]]}]
    outline = [{"level": 1, "title": "1.8 Other legislation and considerations", "page": 66}]
    resolved, problems = resolve_outline_positions(outline, [pages[1], *twin])
    assert problems == [] and resolved[0]["page"] == 66


def test_outline_resolve_does_not_fall_back_on_a_partial_match():
    outline = [{"level": 1, "title": "1.8 Other legislation and considerations and more", "page": 66},
               {"level": 1, "title": "No such heading anywhere", "page": 66}]
    resolved, problems = resolve_outline_positions(outline, _craft_pages())
    assert [p["error_type"] for p in problems] == ["OutlineEntryUnresolved"] * 2
    assert all(not r.get("y") and r["page"] == 66 for r in resolved)


def test_outline_resolve_claims_two_column_headings_on_one_baseline():
    pages = load_pages("pages_smp_progress_columns.json")
    outline = [{"level": 1, "title": "SMP Leadership Group, Delivery Team, and Pathfinder Programme", "page": 10},
               {"level": 2, "title": "Leadership Group", "page": 10},
               {"level": 2, "title": "Delivery Team", "page": 10}]
    resolved, problems = resolve_outline_positions(outline, pages)
    assert problems == []
    assert round(resolved[0]["y"], 1) == 63.7
    assert [round(r["y"], 1) for r in resolved[1:]] == [228.9, 228.9]


def test_outline_resolve_fallback_ignores_body_size_text_on_the_previous_page():
    body = [span(f"ordinary body sentence number {i} here", size=10.0, y0=40.0 + 14 * i, index=i, line=i)
            for i in range(12)]
    body.append(span("Delivery Team", size=10.0, y0=300.0, index=50, line=50))
    outline = [{"level": 2, "title": "Delivery Team", "page": 6}]
    resolved, problems = resolve_outline_positions(outline, [page(body, number=5), page([], number=6)])
    assert [p["error_type"] for p in problems] == ["OutlineEntryUnresolved"]
    assert resolved[0]["page"] == 6 and not resolved[0].get("y")


def test_filter_outline_drops_unusable_titles_and_reports_them():
    outline = [{"title": "Introduction", "page": 1}, {"title": "1.", "page": 2},
               {"title": "_Hlk25760943", "page": 3}, {"title": "", "page": 4},
               {"title": "2. Policy", "page": 5}]
    kept, problems = filter_outline(outline)
    assert [e["title"] for e in kept] == ["Introduction", "2. Policy"]
    assert [p["context"]["title"] for p in problems] == ["1.", "_Hlk25760943", ""]
    assert {p["error_type"] for p in problems} == {"OutlineEntryDropped"}


def test_split_number_splits_a_number_glued_to_a_capitalised_word():
    """Climate Action Plan progress reports set the number flush against the
    title (`1Executive Summary`, `1.2.1High impact actions`); their TOC lists
    `1 Executive Summary`, so without the split no entry matched and detection
    fell through to the font strategy."""
    from steps.detect_structure.process import _split_number

    assert _split_number("1Executive Summary") == ("1", "Executive Summary")
    assert _split_number("1.2.1High impact actions in Q1 and Q2 2024") == ("1.2.1", "High impact actions in Q1 and Q2 2024")
    # A capital alone is not a title start: units and model names stay whole.
    assert _split_number("3D modelling") == (None, "3D modelling")
    assert _split_number("5G rollout") == (None, "5G rollout")
    assert _split_number("2024Annual") == (None, "2024Annual")


def test_split_number_keeps_four_level_numbers_whole():
    """`11.7.2.1 Craft without an engine` is number 11.7.2.1, not 11.7.2 with a
    title starting `1 ` (recreational-craft had 16 such titles)."""
    from steps.detect_structure.process import _split_number

    assert _split_number("11.7.2.1 Craft without an engine") == ("11.7.2.1", "Craft without an engine")
    assert _split_number("1.2.3.3 Prevention of pollution by oil") == ("1.2.3.3", "Prevention of pollution by oil")
    assert _split_number("2.5.3\tShannon Foynes Port Company") == ("2.5.3", "Shannon Foynes Port Company")
    assert _split_number("6. Public Consultation") == ("6", "Public Consultation")
    # A five-level number is left whole rather than split mid-number.
    assert _split_number("1.2.3.4.5 Too deep") == (None, "1.2.3.4.5 Too deep")


# --- supplement_dedupe -----------------------------------------------------

def _nifti_chapters():
    """The two chapters whose first section is `N.1 | Introduction` (pages 13 and 21)."""
    chapters = [_chapter("1", "Chapter One", 12), _chapter("2", "Chapter Two", 20)]
    entries = [_chapter_entry("1", "Chapter One"), _chapter_entry("2", "Chapter Two")]
    return chapters, entries


def test_supplement_dedupe_keeps_repeated_numbered_introductions():
    """Real NIFTI pages 13 and 21 each open with `N.1 | Introduction`. A single
    TOC `Introduction` must not drop either one."""
    pages = load_pages("pages_nifti_intro.json")
    chapters, entries = _nifti_chapters()

    nodes = _supplement_numbered_nodes(pages, 10.0, chapters, entries + [{"title": "Introduction"}],
                                       set())

    intros = [(n.number, n.title, n.start_page) for n in nodes if n.title == "Introduction"]
    assert intros == [("1.1", "Introduction", 13), ("2.1", "Introduction", 21)]


def test_supplement_dedupe_does_not_duplicate_the_toc_matched_heading():
    pages = load_pages("pages_nifti_intro.json")
    nodes = from_numbering(pages, 10.0)
    first = next(n for n in nodes if n.start_page == 13 and n.title == "Introduction")
    chapters, entries = _nifti_chapters()
    base = chapters + [Node(**{**first.__dict__})]

    out = _supplement_numbered_nodes(pages, 10.0, base, entries + [{"title": "Introduction"}], set())

    assert [n.start_page for n in out if n.title == "Introduction"] == [13, 21]


# --- supplement confinement (D4) ----------------------------------------------------

def _supplement(pages_by_heading, chapters, entries, errors):
    pages = [_body_page(number, heading) for number, heading in pages_by_heading]
    return _supplement_numbered_nodes(pages, 9.0, chapters, entries, set(), frozenset(), errors)


def test_a_supplemented_heading_cannot_become_a_chapter():
    chapters = [_chapter("8", "Routes", 1)]
    entries = [_chapter_entry("8", "Routes")]
    errors = []

    nodes = _supplement([(2, "30 [approximately 50kph]")], chapters, entries, errors)

    assert [n.title for n in nodes] == ["Routes"]
    (rejected,) = errors
    assert rejected["error_type"] == "SupplementHeadingRejected"
    assert rejected["context"]["page"] == 2 and "approximately 50kph" in rejected["context"]["title"]
    assert "never a chapter" in rejected["context"]["reason"]


def test_a_supplemented_section_under_its_own_numbered_chapter_is_kept():
    chapters = [_chapter("1", "Alpha", 1)]
    entries = [_chapter_entry("1", "Alpha")]
    errors = []

    nodes = _supplement([(2, "1.6 Summary")], chapters, entries, errors)

    assert [(n.number, n.title, n.level) for n in nodes if n.level == 2] == [("1.6", "Summary", 2)]
    assert errors == []


def test_an_unnumbered_toc_chapter_takes_its_number_from_its_numbered_children():
    chapters = [_chapter(None, "Introduction", 1)]
    entries = [{"title": "Introduction", "number": None, "level": 1}] + [
        {"title": f"Child {c}", "number": f"1.{i}", "level": 2} for i, c in enumerate("ABCDE", start=1)]
    errors = []

    nodes = _supplement([(2, "1.6 Summary")], chapters, entries, errors)

    assert [(n.number, n.title) for n in nodes if n.level == 2] == [("1.6", "Summary")]
    assert errors == []


def test_a_heading_whose_number_belongs_to_another_chapter_is_rejected():
    chapters = [_chapter("1", "Alpha", 1), _chapter("2", "Beta", 3)]
    entries = [_chapter_entry("1", "Alpha"), _chapter_entry("2", "Beta")]
    errors = []

    nodes = _supplement([(2, "2.1 Wrong Place")], chapters, entries, errors)   # p. 2 is in chapter 1

    assert [n.title for n in nodes if n.level == 2] == []
    assert errors[0]["error_type"] == "SupplementHeadingRejected"
    assert "does not belong" in errors[0]["context"]["reason"]


def test_a_section_of_an_unmatched_chapter_is_kept_in_the_span_after_the_chapter_before_it():
    """Chapter 2 is in the contents but its title was never found in the body (set
    as artwork), so its sections sit after chapter 1's last match, before chapter 3."""
    chapters = [_chapter("1", "Alpha", 1), _chapter("3", "Gamma", 5)]
    entries = [_chapter_entry("1", "Alpha"), _chapter_entry("2", "Beta"), _chapter_entry("3", "Gamma")]
    errors = []

    nodes = _supplement([(3, "2.4 A Section Of The Missing Chapter")], chapters, entries, errors)

    assert [n.number for n in nodes if n.level == 2] == ["2.4"]
    assert errors == []


def test_a_chapter_with_no_number_cannot_take_supplemented_sections():
    chapters = [_chapter(None, "Infrastructure", 1)]
    entries = [{"title": "Infrastructure", "number": None, "level": 1}]
    errors = []

    nodes = _supplement([(2, "5.1 Some Section")], chapters, entries, errors)

    assert [n.level for n in nodes] == [1]
    assert "no TOC chapter" in errors[0]["context"]["reason"]


# --- toc_separate_number_running -------------------------------------------

def test_toc_separate_number_running_footer_is_not_a_title_line():
    """Real cycleconnects page 2: `6.` + `Next Steps ....` is the last entry, and
    the footer (`Prepared for: …`, `AECOM`) follows it in reading order."""
    toc = load_pages("pages_cycleconnects_toc.json")[0]
    furniture = toc["spans"][:6]  # running header + footer spans
    fillers = [page([{**s, "block": s["block"], "line": s["line"]} for s in furniture]
                    + [span("Body text.", size=10.0, y0=300.0, block=9)], number=n)
               for n in range(10, 19)]
    pages = [toc] + fillers
    running = running_header_texts(pages)
    leads = running_header_leads(pages)

    entries, _flags = _parse_toc_page(toc, running, leads)
    titles = [e["title"] for e in entries]

    assert len(entries) == 6
    assert titles[5] == "Next Steps"
    assert not any("Prepared for" in t or "AECOM" in t for t in titles)


# --- one detection entry point (production and eval agree) ------------------

def _outline_prep_pages():
    """Five pages: `Alpha` is printed on p. 2 and `Beta` on p. 4; the rest is body text."""
    def body(number):
        return [span(f"Body sentence number {i} of page {number}.", size=10.0,
                     y0=200.0 + 14 * i, block=i + 1) for i in range(20)]
    pages = []
    for number in range(1, 6):
        spans = body(number)
        if number == 2:
            spans.append(span("Alpha", size=20.0, y0=80.0, block=0))
        if number == 4:
            spans.append(span("Beta", size=20.0, y0=80.0, block=0))
        pages.append(page(spans, number=number))
    return pages


def _outline_prep_outline():
    return [{"level": 1, "title": "Alpha", "page": 3},          # one page late
            {"level": 1, "title": "_Hlk25760943", "page": 4},   # Word bookmark
            {"level": 1, "title": "Beta", "page": 4}]


def test_detect_document_structure_prepares_the_outline_like_production():
    from steps.detect_structure.process import detect_document_structure

    nodes, method, _report, problems = detect_document_structure(
        _outline_prep_pages(), _outline_prep_outline(), 5)

    assert method == "outline"
    assert [(n.title, n.start_page) for n in nodes] == [("Alpha", 2), ("Beta", 4)]
    assert [p["error_type"] for p in problems] == ["OutlineEntryDropped"]
    assert not any("Hlk" in n.title for n in nodes)


def test_process_and_the_eval_write_identical_trees(tmp_path, make_writer):
    from steps.detect_structure.eval import score

    pages, outline = _outline_prep_pages(), _outline_prep_outline()
    upstream, records = write_upstream(tmp_path, pages, outline=outline)
    step_dir = tmp_path / "detect_structure"
    step_dir.mkdir()
    writer = make_writer("detect_structure")
    process(records, upstream, step_dir, writer, overrides={})
    writer.finalize()
    (record,) = json.loads((tmp_path / "output.json").read_text())["results"]

    document = {"doc_slug": "fixture-doc", "page_count": 5, "outline": outline, "pages": pages}
    nodes, method, page_count = score.detect_document(document)

    assert method == record["detection_method"]
    assert [n.to_dict() for n in nodes] == record["nodes"]
    assert page_count == record["page_count"]


# --- outline entry normalisation (D2) ----------------------------------------

def _wrapped_heading_pages():
    """p. 2 prints one heading wrapped over two lines; p. 3 prints two headings."""
    def body(number):
        return [span(f"Body sentence number {i} of page {number}.", size=10.0,
                     y0=300.0 + 14 * i, block=i + 10) for i in range(15)]
    pages = []
    for number in range(1, 5):
        spans = body(number)
        if number == 2:
            spans += [span("15. Freight, Delivery and", size=20.0, y0=80.0, block=0, line=0),
                      span("Servicing", size=20.0, y0=104.0, block=0, line=1)]
        if number == 3:
            spans += [span("Alpha", size=20.0, y0=80.0, block=0),
                      span("Beta", size=20.0, y0=160.0, block=1)]
        pages.append(page(spans, number=number))
    return pages


def test_multiline_outline_title_loses_its_number():
    from steps.detect_structure.process import from_outline

    (node,) = from_outline([{"level": 1, "page": 21,
                             "title": "3 \x07Long Term Strategic Issues\nfor National Roads"}])

    assert node.number == "3"
    assert node.title == "Long Term Strategic Issues for National Roads"


def test_wrapped_outline_fragments_are_merged_when_the_page_prints_the_joined_title():
    from steps.detect_structure.process import detect_document_structure

    outline = [{"level": 1, "title": "15. Freight, Delivery and", "page": 2},
               {"level": 1, "title": "Servicing", "page": 2},
               {"level": 1, "title": "Alpha", "page": 3}]
    nodes, method, _report, problems = detect_document_structure(_wrapped_heading_pages(), outline, 4)

    assert method == "outline"
    assert [(n.number, n.title, n.start_page) for n in nodes] == [
        ("15", "Freight, Delivery and Servicing", 2), (None, "Alpha", 3)]
    assert not [p for p in problems if p["error_type"] == "OutlineEntryUnresolved"]


def test_unverified_outline_fragments_stay_separate():
    from steps.detect_structure.process import merge_wrapped_outline_entries

    # `Alpha Beta` is not printed anywhere on p. 3, so the entries must not join.
    outline = [{"level": 1, "title": "Alpha", "page": 3},
               {"level": 1, "title": "Beta", "page": 3}]
    merged, count = merge_wrapped_outline_entries(outline, _wrapped_heading_pages())

    assert count == 0
    assert [e["title"] for e in merged] == ["Alpha", "Beta"]


def test_outline_fragments_are_not_merged_across_levels_numbers_or_sentences():
    from steps.detect_structure.process import merge_wrapped_outline_entries

    pages = _wrapped_heading_pages()
    base = [{"level": 1, "title": "15. Freight, Delivery and", "page": 2},
            {"level": 1, "title": "Servicing", "page": 2}]
    assert merge_wrapped_outline_entries(base, pages)[1] == 1
    # different level
    assert merge_wrapped_outline_entries([base[0], {**base[1], "level": 2}], pages)[1] == 0
    # second carries its own number
    assert merge_wrapped_outline_entries([base[0], {**base[1], "title": "16 Servicing"}], pages)[1] == 0
    # first ends a sentence
    assert merge_wrapped_outline_entries([{**base[0], "title": "15. Freight, Delivery and."}, base[1]],
                                         pages)[1] == 0


# --- outline plausibility (D3) -------------------------------------------------

def test_a_single_entry_outline_is_not_chapter_evidence():
    from steps.detect_structure.process import detect_document_structure

    pages = load_pages("pages_numbered.json")
    nodes, method, _report, problems = detect_document_structure(
        pages, [{"level": 1, "title": "Untitled", "page": 1, "y": 0.0}], 4)

    assert method != "outline"                       # names the strategy that produced the tree
    assert [p["error_type"] for p in problems].count("OutlineNotUsed") == 1
    assert "Untitled" not in [n.title for n in nodes]


def test_a_single_root_outline_is_not_chapter_evidence():
    from steps.detect_structure.process import detect_document_structure

    outline = [{"level": 1, "title": "Annex", "page": 1, "y": 0.0}] + [
        {"level": 2, "title": f"Section {i}", "page": 1 + i % 3, "y": 10.0 * i} for i in range(1, 16)]
    _nodes, method, _report, problems = detect_document_structure(
        load_pages("pages_numbered.json"), outline, 4)

    assert method != "outline"
    (problem,) = [p for p in problems if p["error_type"] == "OutlineNotUsed"]
    assert problem["context"]["entries_at_shallowest_level"] == 1
    assert problem["context"]["outline_entries"] == 16


def test_a_plausible_outline_still_wins_and_logs_nothing():
    from steps.detect_structure.process import detect_document_structure

    outline = [{"level": 1, "title": "1 First Chapter", "page": 2, "y": 76.0},
               {"level": 1, "title": "2 Second Chapter", "page": 3, "y": 76.0}]
    _nodes, method, _report, problems = detect_document_structure(
        load_pages("pages_numbered.json"), outline, 4)

    assert method == "outline"
    assert not [p for p in problems if p["error_type"] == "OutlineNotUsed"]


# --- TOC entry continuation and printed pages (D5, 5.1) -----------------------

def _toc_row(spans, text, y, number_page=None, x0=72.0, block=None):
    """One TOC row: the entry text on the left, an optional page number at the right."""
    block = block if block is not None else len(spans) + 1
    spans.append(span(text, y0=y, x0=x0, block=block, line=0))
    if number_page is not None:
        spans.append(span(str(number_page), y0=y, x0=520.0, block=block, line=1))


def test_wrapped_toc_entry_is_joined_and_takes_the_last_lines_page():
    spans = [span("Contents", size=20.0, y0=60.0, block=0)]
    _toc_row(spans, "3 Long Term Strategic Issues", 120.0)
    _toc_row(spans, "for National Roads", 133.0, number_page=11)
    _toc_row(spans, "4 Vision and Key Objectives", 160.0, number_page=33)
    entries, _flags = _parse_toc_page(page(spans))

    assert [(e["number"], e["title"], e["printed_page"]) for e in entries] == [
        ("3", "Long Term Strategic Issues for National Roads", 11),
        ("4", "Vision and Key Objectives", 33)]
    assert not any(e["title"] == "for National Roads" for e in entries)


def test_toc_entries_that_each_carry_a_page_number_stay_separate():
    spans = [span("Contents", size=20.0, y0=60.0, block=0)]
    _toc_row(spans, "Introduction", 120.0, number_page=7)
    _toc_row(spans, "Background", 133.0, number_page=9)
    entries, _flags = _parse_toc_page(page(spans))

    assert [(e["title"], e["printed_page"]) for e in entries] == [("Introduction", 7), ("Background", 9)]


def test_a_pageless_contents_list_is_never_joined():
    spans = [span("Contents", size=20.0, y0=60.0, block=0)]
    for index, title in enumerate(["Introduction", "Background", "Method"]):
        _toc_row(spans, title, 120.0 + 13.0 * index)
    entries, _flags = _parse_toc_page(page(spans))

    assert [e["title"] for e in entries] == ["Introduction", "Background", "Method"]
    assert all(e["printed_page"] is None for e in entries)


def test_a_right_column_page_number_is_recorded_and_a_footer_number_is_not():
    spans = [span("Contents", size=20.0, y0=60.0, block=0)]
    _toc_row(spans, "Introduction", 120.0, number_page=7)
    spans.append(span("3", y0=800.0, x0=40.0, block=9))   # footer, left edge
    entries, _flags = _parse_toc_page(page(spans))

    assert [(e["title"], e["printed_page"]) for e in entries] == [("Introduction", 7)]


def test_a_roman_page_number_is_kept_as_printed():
    spans = [span("Contents", size=20.0, y0=60.0, block=0)]
    spans.append(span("Annex of Actions Guide . . . . . . ii", y0=120.0, block=1))
    _toc_row(spans, "Introduction", 140.0, number_page=1)
    entries, _flags = _parse_toc_page(page(spans))

    assert [(e["title"], e["printed_page"]) for e in entries] == [
        ("Annex of Actions Guide", "ii"), ("Introduction", 1)]


def test_a_line_that_opens_with_its_own_label_is_not_joined_onto_the_entry_before():
    spans = [span("Contents", size=20.0, y0=60.0, block=0)]
    _toc_row(spans, "Goal 6: Take a whole of journey approach", 120.0, number_page=23)
    _toc_row(spans, "for all", 133.0)
    _toc_row(spans, "Goal 7: Design infrastructure according to principles", 146.0, number_page=28)
    entries, _flags = _parse_toc_page(page(spans))

    assert [(e["title"], e["printed_page"]) for e in entries] == [
        ("Goal 6: Take a whole of journey approach", 23),
        ("for all", None),
        ("Goal 7: Design infrastructure according to principles", 28)]


def test_a_line_in_a_different_type_size_is_not_a_wrapped_tail():
    spans = [span("Contents", size=20.0, y0=60.0, block=0)]
    spans.append(span("Foreword", size=11.0, y0=100.0, block=1))
    spans.append(span("General Introduction and Safety Checklists", size=9.5, y0=114.0, block=2))
    spans.append(span("3", size=9.5, y0=114.0, x0=520.0, block=2, line=1))
    _toc_row(spans, "Think and Prepare", 128.0, number_page=5)
    entries, _flags = _parse_toc_page(page(spans))

    assert [e["title"] for e in entries] == [
        "Foreword", "General Introduction and Safety Checklists", "Think and Prepare"]


def test_the_contents_heading_with_a_roman_page_is_not_an_entry():
    spans = [span("Table of Contents . . . . . . i", y0=60.0, block=0)]
    _toc_row(spans, "Introduction", 120.0, number_page=1)
    entries, _flags = _parse_toc_page(page(spans))

    assert [e["title"] for e in entries] == ["Introduction"]


# --- TOC chapter labels (D5, 5.2) ---------------------------------------------

def test_a_chapter_label_on_the_title_line_is_the_heading_number():
    spans = [span("Contents", size=20.0, y0=60.0, block=0)]
    _toc_row(spans, "Chapter 1 – Introduction", 120.0, number_page=7)
    entries, _flags = _parse_toc_page(page(spans))

    (entry,) = entries
    assert (entry["number"], entry["title"], entry["level_hint"], entry["label"]) == (
        "1", "Introduction", 1, True)
    assert entry["printed_page"] == 7


def test_a_chapter_label_on_its_own_line_joins_the_title_below_it():
    spans = [span("Contents", size=20.0, y0=60.0, block=0)]
    spans.append(span("CHAPTER 2:", y0=120.0, block=1))
    _toc_row(spans, "Strategic Vision", 134.0, number_page=20)
    entries, _flags = _parse_toc_page(page(spans))

    assert [(e["number"], e["title"], e["printed_page"]) for e in entries] == [("2", "Strategic Vision", 20)]


def test_entries_between_chapter_labels_are_sections_of_the_chapter_before():
    from steps.detect_structure.process import _infer_levels

    entries = [
        {"title": "Foreword", "number": None, "level_hint": None, "x0": 80.0, "furniture": False, "label": False},
        {"title": "Summary", "number": None, "level_hint": None, "x0": 80.0, "furniture": False, "label": False},
        {"title": "Introduction", "number": "1", "level_hint": 1, "x0": 80.0, "furniture": False, "label": True},
        {"title": "Purpose of Policy", "number": None, "level_hint": None, "x0": 80.0, "furniture": False, "label": False},
        {"title": "Alignment with existing policies", "number": "2", "level_hint": 1, "x0": 80.0, "furniture": False, "label": True},
        {"title": "List of Abbreviations", "number": None, "level_hint": None, "x0": 80.0, "furniture": True, "label": False},
        {"title": "Appendix A | Consultation", "number": None, "level_hint": None, "x0": 80.0, "furniture": False, "label": False},
    ]
    levelled, signal = _infer_levels(entries)

    assert signal == "label"
    assert [(e["title"], e["level"]) for e in levelled] == [
        ("Foreword", 1), ("Summary", 1), ("Introduction", 1), ("Purpose of Policy", 2),
        ("Alignment with existing policies", 1), ("List of Abbreviations", 1),
        ("Appendix A | Consultation", 1)]


def test_a_repeated_chapter_number_is_a_section_of_that_chapter():
    from steps.detect_structure.process import _infer_levels

    def entry(title, number):
        return {"title": title, "number": number, "level_hint": 1, "x0": 62.0,
                "furniture": False, "label": True}
    levelled, signal = _infer_levels([entry("Recommendations", "4"), entry("Freight", "4"),
                                      entry("Benefits and Costs", "5")])

    assert signal == "label"
    assert [e["level"] for e in levelled] == [1, 2, 1]


def test_a_single_chapter_label_is_not_a_level_signal():
    from steps.detect_structure.process import _infer_levels

    entries = [{"title": "Alpha", "number": "1", "level_hint": 1, "x0": 80.0, "furniture": False, "label": True},
               {"title": "Beta", "number": None, "level_hint": None, "x0": 80.0, "furniture": False, "label": False}]
    _levelled, signal = _infer_levels(entries)

    assert signal == "none"


def test_a_body_heading_with_a_chapter_label_meets_the_toc_entry_without_it():
    from steps.detect_structure.process import build_occurrence_index, find_occurrences

    body = page([span("Chapter 1 | Purpose", size=18.0, y0=60.0, block=0)], number=2)
    index = build_occurrence_index([body], set(), set(), 10.0)

    assert find_occurrences(index, "Purpose")


# --- TOC continuation pages (D5, 5.3) ------------------------------------------

def _header_spans(tail):
    """A running header with a constant lead and a tail that changes per page."""
    return [span("Policy | ", size=8.0, y0=20.0, x0=72.0, block=0, index=0),
            span(tail, size=8.0, y0=20.0, x0=120.0, block=0, index=1)]


def _body(number, header="Foreword"):
    spans = _header_spans(header)
    spans += [span(f"Body sentence {i} of page {number}.", size=10.0, y0=100.0 + 14 * i, block=i + 1)
              for i in range(15)]
    return page(spans, number=number)


def _toc_page(number, header, titles, with_title):
    spans = _header_spans(header)
    if with_title:
        spans.append(span("Table of contents", size=20.0, y0=60.0, block=1))
    for index, title in enumerate(titles):
        _toc_row(spans, title, 120.0 + 16.0 * index, number_page=3 + index, block=10 + index)
    return page(spans, number=number)


_NAMES = ["Alpha", "Bravo", "Charlie", "Delta"]


def _continuation_document(second_header="Table of Contents", second_title=None, gap=False):
    first = _toc_page(4, "Table of Contents", _NAMES, True)
    second = _toc_page(6 if gap else 5, second_header,
                       [f"Later {name}" for name in _NAMES],
                       with_title=second_title is not None)
    pages = [_body(1), _body(2), _body(3), first]
    if gap:
        pages.append(_body(5))
    return pages + [second, _body(7)]


def test_an_untitled_second_contents_page_is_part_of_the_main_toc():
    pages = _continuation_document()
    entries, toc_pages, _signal, flags = parse_toc(pages, 10.0)

    assert toc_pages == [4, 5]
    assert [e["title"] for e in entries] == _NAMES + [f"Later {name}" for name in _NAMES]
    assert flags["part_tocs"] == []


def test_a_part_toc_after_a_gap_is_still_not_parsed():
    pages = _continuation_document(second_title="Contents", gap=True)
    entries, toc_pages, _signal, flags = parse_toc(pages, 10.0)

    assert toc_pages == [4]
    assert not any(e["title"].startswith("Later") for e in entries)
    assert flags["multi_toc"] is True


def test_a_following_page_whose_shared_header_does_not_name_the_contents_is_not_added():
    pages = _continuation_document(second_header="Foreword")
    _entries, toc_pages, _signal, _flags = parse_toc(pages, 10.0)

    assert toc_pages == [4]


def test_a_following_list_of_tables_page_is_not_a_contents_continuation():
    pages = _continuation_document()
    # Make the second page open with a list-of title.
    pages[4]["spans"].insert(1, span("List of Tables", size=14.0, y0=40.0, block=2))
    _entries, toc_pages, _signal, _flags = parse_toc(pages, 10.0)

    assert toc_pages == [4]


def test_a_list_of_abbreviations_entry_does_not_disqualify_a_continuation_page():
    pages = _continuation_document()
    spans = pages[4]["spans"]
    spans.append(span("List of Abbreviations", y0=300.0, x0=72.0, block=40))
    spans.append(span("40", y0=300.0, x0=520.0, block=40, line=1))
    _entries, toc_pages, _signal, _flags = parse_toc(pages, 10.0)

    assert toc_pages == [4, 5]


# --- unpaged TOC entries and the gate (D6) --------------------------------------

def _gate_document():
    """Four body pages, each opened by a bold heading the contents list names."""
    names = ["Alpha", "Bravo", "Charlie", "Delta"]
    return [_body_page(index + 2, name) for index, name in enumerate(names)], names


def _entry(title, printed_page, furniture=False, x0=72.0):
    return {"title": title, "number": None, "level_hint": None, "x0": x0, "furniture": furniture,
            "printed_page": printed_page, "label": False, "level": 1}


def _gate_report(entries):
    from steps.detect_structure.process import _tag_unpaged, from_toc

    pages, _names = _gate_document()
    parsed = (_tag_unpaged(entries), [1], "none", {})
    return from_toc(pages, body_size(pages), parsed)


def test_side_panel_prose_without_page_numbers_does_not_depress_the_gate():
    paged = [_entry(name, 2 + index) for index, name in enumerate(["Alpha", "Bravo", "Charlie", "Delta"])]
    # The side panel is a second column of the contents page, with no page numbers.
    prose = [_entry(f"Explanatory sentence number {i} in a side panel", None, x0=435.0)
             for i in range(20)]
    nodes, report = _gate_report(paged + prose)

    assert nodes is not None and [n.title for n in nodes] == ["Alpha", "Bravo", "Charlie", "Delta"]
    assert report["match_rate"] == 1.0            # 4 of the 4 paged entries
    assert report["matched_count"] == 4


def test_without_the_unpaged_rule_the_same_prose_would_fall_below_the_gate():
    # The same entries with page numbers everywhere: 4 matched of 12 is below the gate.
    entries = [_entry(name, 2 + i) for i, name in enumerate(["Alpha", "Bravo", "Charlie", "Delta"])]
    entries += [_entry(f"Explanatory sentence number {i} in a side panel", 9 + i) for i in range(8)]
    nodes, report = _gate_report(entries)

    assert nodes is None and report["errors"][0]["error_type"] == "LowTocMatchRate"


def test_unpaged_appendices_are_excluded_from_the_gate_and_logged_when_unmatched():
    paged = [_entry(name, 2 + index) for index, name in enumerate(["Alpha", "Bravo", "Charlie", "Delta"])]
    appendices = [_entry(f"Appendix {c}", None) for c in "ABC"]
    nodes, report = _gate_report(paged + appendices)

    assert nodes is not None
    unmatched = [e["context"]["title"] for e in report["errors"] if e["error_type"] == "TocEntryUnmatched"]
    assert unmatched == [f"Appendix {c}" for c in "ABC"]


def test_a_column_of_prose_beside_a_paged_column_is_not_part_of_the_gate_but_one_stray_page_is_not_a_column():
    from steps.detect_structure.process import _tag_unpaged

    # One stray page number in an otherwise pageless list does not make a paged column.
    stray = _tag_unpaged([_entry("Alpha", 4), _entry("Bravo", None), _entry("Charlie", None),
                          _entry("Delta", None)])

    assert [e["unpaged"] for e in stray] == [False] * 4


def test_a_toc_that_prints_no_page_numbers_has_no_unpaged_entries():
    from steps.detect_structure.process import _tag_unpaged

    tagged = _tag_unpaged([_entry("Alpha", None), _entry("Bravo", None)])

    assert [e["unpaged"] for e in tagged] == [False, False]


# --- pipe-separated heading codes (D7) -------------------------------------------

def test_a_code_prefix_is_the_heading_number_whatever_surrounds_the_pipe():
    from steps.detect_structure.process import _split_number

    assert _split_number("RE |Research and Innovation") == ("RE", "Research and Innovation")
    assert _split_number("RE | Research and Innovation") == ("RE", "Research and Innovation")
    assert _split_number("RE|Research and Innovation") == ("RE", "Research and Innovation")
    assert _split_number("CAP24 | Legacy Actions") == ("CAP24", "Legacy Actions")


def test_an_ordinary_pipe_keeps_its_title():
    from steps.detect_structure.process import _split_number

    assert _split_number("Walking | Cycling") == (None, "Walking | Cycling")
    assert _split_number("Chapter 1 | Purpose") == (None, "Chapter 1 | Purpose")   # a label, not a code
    assert _split_number("A | Something") == (None, "A | Something")               # one letter is not a code


def test_a_code_in_the_toc_meets_the_code_in_the_body_and_the_slug_keeps_the_code():
    from steps.detect_structure.process import build_occurrence_index, find_occurrences, from_outline

    spans = [span("Contents", size=20.0, y0=60.0, block=0)]
    _toc_row(spans, "RE |Research and Innovation", 120.0, number_page=8)
    _toc_row(spans, "JT |Ensuring a Just Transition", 136.0, number_page=10)
    entries, _flags = _parse_toc_page(page(spans))
    assert [(e["number"], e["title"]) for e in entries] == [
        ("RE", "Research and Innovation"), ("JT", "Ensuring a Just Transition")]

    body = page([span("RE | Research and Innovation", size=18.0, y0=60.0, block=0)], number=8)
    index = build_occurrence_index([body], set(), set(), 10.0)
    assert find_occurrences(index, "Research and Innovation")

    (node,) = from_outline([{"level": 1, "title": "RE | Research and Innovation", "page": 8, "y": 60.0}])
    assert (node.number, node.title, node.slug) == ("RE", "Research and Innovation",
                                                    "re-research-and-innovation")


def test_a_second_contents_page_that_repeats_the_contents_title_is_part_of_the_toc():
    pages = _continuation_document(second_title="Table of contents")
    entries, toc_pages, _signal, _flags = parse_toc(pages, 10.0)

    assert toc_pages == [4, 5]
    assert [e["title"] for e in entries][-4:] == [f"Later {name}" for name in _NAMES]


def test_a_second_contents_page_in_spaced_dot_leader_style_is_part_of_the_toc():
    first = _toc_page(4, "Table of Contents", _NAMES, True)
    spans = _header_spans("Table of Contents") + [span("Contents", size=10.0, y0=60.0, block=1)]
    for index, name in enumerate(["Later Alpha", "Later Bravo", "Later Charlie", "Later Delta"]):
        spans.append(span(f"{name}. . . . . . . . . . . . . . . . . . 7{index}", y0=120.0 + 16.0 * index,
                          block=10 + index))
    pages = [_body(1), _body(2), _body(3), first, page(spans, number=5), _body(6)]
    _entries, toc_pages, _signal, _flags = parse_toc(pages, 10.0)

    assert toc_pages == [4, 5]


def test_a_sentence_ending_in_an_ellipsis_is_not_dot_leader_evidence():
    from steps.detect_structure.process import _leader_page_lines

    spans = [span("And so it goes on... 12", y0=100.0, block=1),
             span("He paused... 3", y0=120.0, block=2),
             span("Version 2. 3", y0=140.0, block=3)]

    assert _leader_page_lines(page(spans)) == 0


# --- a contents header set in the right column (CAP 2023 pp. 5 and 7) ---------

def test_a_contents_title_in_the_right_column_does_not_discard_the_rows_below_it():
    # climate-action-plan-2023's continuation contents pages 5 and 7 repeat the
    # small 'Contents' header on the right edge of the page. Column-major
    # reading order puts that header after every left-column row, so starting
    # collection after the title *in reading order* discarded the whole page
    # and chapters 11-15 and 21-22 never became TOC entries.
    spans = _header_spans("Foreword")
    spans.append(span("Contents", size=10.0, y0=43.4, x0=475.6, block=1))
    rows = [("11. ", "Carbon Pricing and Cross-cutting Policies. . . . . 116"),
            ("12. ", "Electricity. . . . . . . . . . . . . . 128"),
            ("13. ", "Industry. . . . . . . . . . . . . . . . 146")]
    for index, (number, row) in enumerate(rows):
        y = 124.9 + 9.7 * index
        spans.append(span(number, size=9.0, y0=y, x0=79.4, block=10 + 2 * index))
        spans.append(span(row, size=9.0, y0=y, x0=113.4, block=11 + 2 * index))
    pages = [_body(1), _body(2), page(spans, number=3), _body(4)]
    entries, toc_pages, _signal, _flags = parse_toc(pages, 9.0)

    assert toc_pages == [3]
    assert [e["title"] for e in entries] == [
        "Carbon Pricing and Cross-cutting Policies", "Electricity", "Industry"]
    assert [e["printed_page"] for e in entries] == [116, 128, 146]


def test_an_occurrence_score_tie_takes_the_earlier_page_in_document_order():
    # climate-action-plan-2023 prints chapter 11's divider twice: on its own
    # page 116 and again as the artwork on page 128 (the gold notes record the
    # repeat). The two occurrences score identically, so the pick between them
    # must follow document order - the first divider is the chapter start.
    from steps.detect_structure.process import from_toc

    toc = page([span("Table of contents", size=20.0, y0=60.0, block=0),
                span("Industry . . . . . . . . . . . 2", size=12.0, y0=100.0, block=1)], number=1)
    early = page([span("Industry", size=40.0, y0=100.0, block=0)], number=2)
    late = page([span("Industry", size=40.0, y0=100.0, block=0)], number=10)
    # Filler pages keep the shared title below the running-header fraction, so
    # the two real occurrences stay in the index.
    fillers = [_body(number) for number in range(3, 10)]
    nodes, report = from_toc([toc, early] + fillers + [late], 10.0)

    assert nodes is not None
    assert [n.title for n in nodes] == ["Industry"]
    assert nodes[0].start_page == 2


# --- real pages: ev-infrastructure-strategy pp. 4-5 and the p. 45 divider -------
# The contents runs over two pages under one running header that does not name
# the contents, and long titles wrap with the page number level with the first
# line and a hanging indent on the second. Both shapes used to lose entries.

def _ev_infra_pages():
    return load_pages("pages_ev_infra_quirks.json")


def _ev_infra_entries():
    """The two contents pages parsed with no running-header set.

    Running headers are inferred from repetition across the whole document, and
    this fixture holds three pages of a 92-page document, so inference is not
    meaningful here (it would treat the word `Infrastructure` as a header). The
    header rules are covered by the synthetic continuation tests above."""
    entries = []
    for page in _ev_infra_pages()[:2]:
        page_entries, _flags = _parse_toc_page(page)
        entries += page_entries
    return entries


def _entry_titles(entries):
    return [entry["title"] for entry in entries]


def test_ev_infra_contents_page_under_a_document_title_header_is_parsed():
    _entries, toc_pages, _signal, _flags = parse_toc(_ev_infra_pages(), 10.0)

    assert toc_pages == [4, 5]


def test_ev_infra_second_contents_page_entries_are_read():
    entries = _ev_infra_entries()

    titles = _entry_titles(entries)
    for title in ("Delivering Infrastructure", "Implementation",
                  "Appendix A Personas & Journeys", "Appendix B EV Basics"):
        assert title in titles, f"{title!r} missing from {titles}"


def test_ev_infra_wrapped_title_joins_and_keeps_the_first_lines_page():
    entries = _ev_infra_entries()

    by_title = {entry["title"]: entry for entry in entries}
    joined = [t for t in by_title
              if t.startswith("Grid Development and Resilience for Delivery of Higher-Speed")]
    assert joined == ["Grid Development and Resilience for Delivery of "
                      "Higher-Speed Charging Infrastructure"], by_title.keys()
    assert by_title[joined[0]]["printed_page"] == 31


def test_ev_infra_wrapped_lines_do_not_become_entries():
    entries = _ev_infra_entries()

    titles = _entry_titles(entries)
    for phantom in ("Infrastructure", "network", "Needs",
                    "age, health, income, or other needs",
                    "interoperable and as simple as possible to use", "solution"):
        assert phantom not in titles, f"{phantom!r} is not an entry of its own"


def test_a_continuation_page_whose_numbers_restart_is_still_not_parsed():
    # A body page can share the running header and carry a numeric column; if
    # its numbers do not continue the contents' numbering it stays out.
    first = page(_header_spans("Annual Report")
                 + [span("Table of contents", size=20.0, y0=60.0, block=1)], number=4)
    _toc_row(first["spans"], "Alpha", 120.0, number_page=30, block=10)
    _toc_row(first["spans"], "Bravo", 136.0, number_page=31, block=11)
    _toc_row(first["spans"], "Charlie", 152.0, number_page=32, block=12)
    second = page(_header_spans("Annual Report"), number=5)
    for index, name in enumerate(_NAMES):
        _toc_row(second["spans"], name, 120.0 + 16.0 * index, number_page=1 + index,
                 block=10 + index)
    pages = [_body(1), _body(2), _body(3), first, second, _body(6)]

    _entries, toc_pages, _signal, _flags = parse_toc(pages, 10.0)

    assert toc_pages == [4]


def test_an_indented_line_under_an_unnumbered_paged_entry_stays_separate():
    spans = [span("Contents", size=20.0, y0=60.0, block=0)]
    _toc_row(spans, "Alpha", 120.0, number_page=5)
    _toc_row(spans, "a line that is not a wrapped title", 133.0, x0=90.0, block=6)
    _toc_row(spans, "Bravo", 160.0, number_page=9, block=7)
    entries, _flags = _parse_toc_page(page(spans))

    assert [entry["title"] for entry in entries] == [
        "Alpha", "a line that is not a wrapped title", "Bravo"]


def test_a_line_aligned_with_a_numbered_paged_entry_is_not_joined():
    spans = [span("Contents", size=20.0, y0=60.0, block=0)]
    _toc_row(spans, "1 Alpha", 120.0, number_page=5)
    _toc_row(spans, "Beta", 133.0, block=6)
    _toc_row(spans, "2 Gamma", 160.0, number_page=9, block=7)
    entries, _flags = _parse_toc_page(page(spans))

    assert [entry["title"] for entry in entries] == ["Alpha", "Beta", "Gamma"]


# --- a chapter number glued to an all-caps title -------------------------------
# code-of-practice-fishing-vessels-under-15m prints `2CONSTRUCTION…`,
# `4MACHINERY…`, `10NAVIGATION…`; without the split the chapter has no alias
# to match and disappears.

def test_a_number_glued_to_an_all_caps_title_splits():
    from steps.detect_structure.process import _split_number

    assert _split_number("2CONSTRUCTION, STRUCTURAL STRENGTH") == (
        "2", "CONSTRUCTION, STRUCTURAL STRENGTH")
    assert _split_number("10NAVIGATION EQUIPMENT") == ("10", "NAVIGATION EQUIPMENT")


def test_a_number_glued_to_a_short_capital_run_is_not_split():
    from steps.detect_structure.process import _split_number

    assert _split_number("3D Printing") == (None, "3D Printing")
    assert _split_number("2A Approval") == (None, "2A Approval")


# --- artefact titles (change document-toc-and-section-titles) ------------------

def test_is_artefact_title_flags_tool_artefacts():
    from steps.detect_structure.process import is_artefact_title

    for title in [
        "260707 Front Cover v2",
        "DRAFT 1",
        "Untitled",
        "260707 Q2 Climate Action Plan Infographics v2",
        "251211 CAP25 Q2 Q3 Progress Report DRAFT_cór v2",
        "251211 Q2Q3 Climate Action Plan Infographics v3",
        "CAP Q1Q2 Progress Report_for website",
        "Report.pdf",
    ]:
        assert is_artefact_title(title) is True, title


def test_is_artefact_title_accepts_real_headings():
    from steps.detect_structure.process import is_artefact_title

    assert is_artefact_title("Executive Summary", "1") is False
    assert is_artefact_title("Land Use, Land Use Change and Forestry (LULUCF)", "7") is False
    assert is_artefact_title("Draft Guidelines for Planning Authorities") is False
    assert is_artefact_title("Transport Strategy 2022–2042") is False
    # A numbered heading is never an artefact, even if its title looks like one.
    assert is_artefact_title("DRAFT 1", "2") is False


def test_nodes_carry_artefact_and_title_source_flags():
    outline = [{"level": 1, "title": "DRAFT 1", "page": 1, "y": 76.0},
               {"level": 1, "title": "1 Executive Summary", "page": 2, "y": 76.0}]
    pages = [page([span("DRAFT 1", size=18.0, y0=76.0)], number=1),
             page([span("1 Executive Summary", size=18.0, y0=76.0)], number=2)]
    nodes, _method, _ = detect_structure(pages, outline, 2)
    flags = {node.title: (node.artefact_title, node.title_source) for node in nodes}
    assert flags == {"DRAFT 1": (True, "source"), "Executive Summary": (False, "source")}
    assert nodes[0].to_dict()["artefact_title"] is True
    assert nodes[0].to_dict()["title_source"] == "source"


def test_override_title_sets_title_source_and_clears_artefact_flag():
    nodes = detect_structure(
        [page([span("DRAFT 1", size=18.0, y0=76.0)], number=1),
         page([span("2 Methods", size=18.0, y0=76.0)], number=2)],
        [{"level": 1, "title": "DRAFT 1", "page": 1, "y": 76.0},
         {"level": 1, "title": "2 Methods", "page": 2, "y": 76.0}], 2)[0]
    slug = by_slug(nodes)["draft-1"].slug
    merged, _errors = merge_overrides(nodes, [
        {"slug": slug, "title": "Progress report"}], 2)
    node = by_slug(merged)[slug]
    assert node.title == "Progress report"
    assert node.title_source == "override"
    assert node.artefact_title is False


def test_override_without_title_keeps_title_source():
    nodes = detect_structure(
        [page([span("1 First Chapter", size=18.0, y0=76.0)], number=1),
         page([span("2 Second Chapter", size=18.0, y0=76.0)], number=2)],
        [{"level": 1, "title": "1 First Chapter", "page": 1, "y": 76.0},
         {"level": 1, "title": "2 Second Chapter", "page": 2, "y": 76.0}], 2)[0]
    merged, _errors = merge_overrides(nodes, [{"slug": "2-second-chapter", "level": 2}], 2)
    node = by_slug(merged)["2-second-chapter"]
    assert node.level == 2
    assert node.title_source == "source"


# --- outline levels made only of artefacts are skipped ------------------------

def _artefact_outline_pages(count=10):
    return [page([span(f"Page {n}", size=11.0, y0=100.0)], number=n)
            for n in range(1, count + 1)]


def _legacy_outline():
    outline = [{"level": 1, "title": "260707 Front Cover v2", "page": 1, "y": 10.0},
               {"level": 1, "title": "DRAFT 1", "page": 2, "y": 10.0},
               {"level": 2, "title": "CAP Q1Q2 Progress Report_for website", "page": 2, "y": 20.0},
               {"level": 2, "title": "260707 Q2 Climate Action Plan Infographics v2", "page": 3, "y": 10.0}]
    for index, name in enumerate(["Executive Summary", "Agriculture", "Transport", "Electricity",
                                  "Buildings", "Industry", "Land Use, Land Use Change and Forestry (LULUCF)",
                                  "Cross-cutting actions"], start=1):
        outline.append({"level": 3, "title": f"{index} {name}", "page": 2 + index, "y": 50.0})
    return outline


def test_outline_levels_made_only_of_artefacts_are_dropped_for_the_legacy_report():
    from steps.detect_structure.process import detect_document_structure

    nodes, method, _report, _problems = detect_document_structure(
        _artefact_outline_pages(10), _legacy_outline(), 10)

    assert method == "outline"
    assert [n.title for n in nodes] == [
        "Executive Summary", "Agriculture", "Transport", "Electricity", "Buildings",
        "Industry", "Land Use, Land Use Change and Forestry (LULUCF)", "Cross-cutting actions"]
    assert [n.level for n in nodes] == [1] * 8
    assert [n.number for n in nodes] == [str(i) for i in range(1, 9)]
    assert not any(n.artefact_title for n in nodes)
    assert [n.slug for n in nodes] == [
        "1-executive-summary", "2-agriculture", "3-transport", "4-electricity",
        "5-buildings", "6-industry", "7-land-use-land-use-change-and-forestry-lulucf",
        "8-cross-cutting-actions"]


def test_outline_levels_made_only_of_artefacts_are_dropped_for_cap25_q2_q3():
    from steps.detect_structure.process import detect_document_structure

    outline = []
    sectors = [(1, "Executive Summary", 3), (2, "Agriculture", 7), (3, "Transport", 10),
               (4, "Electricity", 13), (5, "Buildings", 17), (6, "Industry", 20),
               (7, "Land Use, Land Use Change and Forestry", 22), (8, "Cross-cutting actions", 26)]
    for number, name, pg in sectors:
        outline.append({"level": 1, "title": "251211 Q2Q3 Climate Action Plan Infographics v3",
                        "page": max(pg - 1, 1), "y": 10.0})
        outline.append({"level": 2, "title": f"{number} {name}", "page": pg, "y": 50.0})
    outline.insert(0, {"level": 1, "title": "251016 Front Cover", "page": 1, "y": 10.0})
    outline.insert(2, {"level": 3, "title": "1.1 Climate change news and activity in Q2 and Q3 2025",
                       "page": 5, "y": 50.0})
    nodes, method, _report, _problems = detect_document_structure(
        _artefact_outline_pages(29), outline, 29)

    assert method == "outline"
    chapters = [n for n in nodes if n.level == 1]
    assert [n.title for n in chapters] == [name for _num, name, _pg in sectors]
    assert not any(n.artefact_title for n in nodes)
    sections = [n for n in nodes if n.level == 2]
    assert [n.title for n in sections] == ["Climate change news and activity in Q2 and Q3 2025"]
    assert sections[0].parent == "1-executive-summary"


def test_a_mixed_outline_level_is_kept_and_flags_the_artefact():
    from steps.detect_structure.process import detect_document_structure

    outline = [{"level": 1, "title": "DRAFT 1", "page": 1, "y": 10.0},
               {"level": 1, "title": "1 Real Chapter", "page": 2, "y": 10.0}]
    nodes, method, _report, _problems = detect_document_structure(
        _artefact_outline_pages(3), outline, 3)

    assert method == "outline"
    assert [(n.title, n.artefact_title) for n in nodes] == [
        ("DRAFT 1", True), ("Real Chapter", False)]


def test_an_outline_skip_that_leaves_one_entry_falls_through_and_is_reported():
    from steps.detect_structure.process import detect_document_structure

    outline = [{"level": 1, "title": "DRAFT 1", "page": 1, "y": 10.0},
               {"level": 1, "title": "DRAFT 2", "page": 2, "y": 10.0},
               {"level": 2, "title": "Real Heading", "page": 2, "y": 40.0}]
    pages = [page([span("DRAFT 1", size=18.0, y0=10.0)], number=1),
             page([span("Real Heading", size=18.0, y0=40.0)], number=2)]
    nodes, method, _report, problems = detect_document_structure(pages, outline, 2)

    assert method != "outline"
    assert [p["error_type"] for p in problems] == ["OutlineNotUsed"]


# --- reconciliation with the printed contents list -----------------------------

def _toc_doc(rows, bodies, page_count=None):
    """A contents page plus body pages with bold headings and prose.

    rows: [(printed line, printed page)]; bodies: {page: [heading, ...]}.
    """
    spans = [span("Contents", size=20.0, y0=60.0, block=0)]
    for index, (text, printed_page) in enumerate(rows):
        _toc_row(spans, text, 120.0 + 20.0 * index, number_page=printed_page,
                 block=10 + index)
    pages = [page(spans, number=1)]
    last = max(page_count or 0, *bodies.keys(), 12)
    for number in range(2, last + 1):
        body_spans = []
        y = 80.0
        for index, heading in enumerate(bodies.get(number, [])):
            body_spans.append(span(heading, size=18.0, font="Helvetica-Bold",
                                   y0=y, block=index))
            y += 40.0
        body_spans.append(span(
            f"prose text for the body of page {number} runs here at body size and is long enough.",
            size=11.0, y0=y + 40.0, block=50))
        pages.append(page(body_spans, number=number))
    return pages


def test_reconciliation_copies_printed_title_number_and_level():
    from steps.detect_structure.process import detect_document_structure_with_contents

    pages = _toc_doc([("1 Beta", 2), ("1.1 Alpha", 4)],
                     {2: ["1 Beta"], 4: ["1.1 ALPHA"]})
    outline = [{"level": 2, "title": "1 Beta", "page": 2, "y": 80.0},
               {"level": 2, "title": "1.1 ALPHA", "page": 4, "y": 80.0}]
    nodes, method, _report, problems, contents = detect_document_structure_with_contents(
        pages, outline, len(pages))

    assert method == "outline" and problems == []
    alpha = by_slug(nodes)["1-1-alpha"]
    assert (alpha.title, alpha.number, alpha.level) == ("Alpha", "1.1", 2)
    assert alpha.parent == "1-beta"
    beta = by_slug(nodes)["1-beta"]
    assert (beta.title, beta.number, beta.level) == ("Beta", "1", 1)
    assert contents == [
        {"title": "Beta", "number": "1", "level": 1, "source_page": 2},
        {"title": "Alpha", "number": "1.1", "level": 2, "source_page": 4}]


def test_reconciliation_promotes_a_printed_top_level_entry_nested_in_the_outline():
    from steps.detect_structure.process import detect_document_structure_with_contents

    pages = _toc_doc([("Foreword", 2), ("Executive Summary", 4), ("Main", 5)],
                     {2: ["Foreword"], 4: ["Executive Summary"], 5: ["Main"]})
    outline = [{"level": 1, "title": "Foreword", "page": 2, "y": 80.0},
               {"level": 2, "title": "EXECUTIVE SUMMARY", "page": 4, "y": 80.0},
               {"level": 1, "title": "Main", "page": 5, "y": 80.0}]
    nodes, _method, _report, problems, _contents = detect_document_structure_with_contents(
        pages, outline, len(pages))

    assert problems == []
    summary = by_slug(nodes)["executive-summary"]
    assert summary.level == 1 and summary.parent is None
    assert summary.title == "Executive Summary"
    assert [n.slug for n in nodes if n.level == 1] == [
        "foreword", "executive-summary", "main"]
    foreword = by_slug(nodes)["foreword"]
    assert (foreword.start_page, foreword.end_page) == (2, 3)
    assert (summary.start_page, summary.end_page) == (4, 4)


def test_reconciliation_adds_a_missing_printed_numbered_chapter_with_a_body_heading():
    from steps.detect_structure.process import detect_document_structure_with_contents

    pages = _toc_doc([("1 Alpha", 2), ("2 Beta", 4), ("3 Gamma", 5)],
                     {2: ["1 Alpha"], 4: ["2 Beta"], 5: ["3 Gamma"]})
    outline = [{"level": 1, "title": "1 Alpha", "page": 2, "y": 80.0},
               {"level": 1, "title": "2 Beta", "page": 4, "y": 80.0}]
    nodes, _method, _report, problems, _contents = detect_document_structure_with_contents(
        pages, outline, len(pages))

    assert problems == []
    gamma = by_slug(nodes)["3-gamma"]
    assert (gamma.title, gamma.number, gamma.level) == ("Gamma", "3", 1)
    assert gamma.parent is None and gamma.start_page == 5
    assert by_slug(nodes)["2-beta"].end_page == 4
    assert [n.slug for n in sorted(nodes, key=lambda n: n.order)] == [
        "1-alpha", "2-beta", "3-gamma"]


def test_reconciliation_reports_an_unmatched_printed_entry_and_does_not_invent_it():
    from steps.detect_structure.process import detect_document_structure_with_contents

    pages = _toc_doc([("1 Alpha", 2), ("2 Beta", 4), ("4 Delta", 6)],
                     {2: ["1 Alpha"], 4: ["2 Beta"]}, page_count=6)
    outline = [{"level": 1, "title": "1 Alpha", "page": 2, "y": 80.0},
               {"level": 1, "title": "2 Beta", "page": 4, "y": 80.0}]
    nodes, _method, _report, problems, contents = detect_document_structure_with_contents(
        pages, outline, len(pages))

    assert not any("delta" in n.slug for n in nodes)
    assert (problems[-1]["error_type"], problems[-1]["context"]) == (
        "PrintedContentsEntryUnmatched", {
            "title": "Delta", "number": "4", "level": 1, "page": 6})
    assert contents[-1] == {
        "title": "Delta", "number": "4", "level": 1, "source_page": 6}
