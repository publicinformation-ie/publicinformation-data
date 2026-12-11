"""Image-coverage guard metric (task 3.1; design D5, audit findings)."""
from steps.assemble_html.image_coverage import image_loss_pages
from steps.assemble_html.process import load_config

CONFIG = load_config()
W, H = 612, 792


def page(images=(), drawings=0, text="Body text here", n=1):
    return {"spans": [{"text": text}], "images": list(images),
            "drawings": drawings, "width": W, "height": H}


def img(xref, bbox, w=800, h=400):
    return {"xref": xref, "bbox": bbox, "width": w, "height": h}


def blk(page_n, bbox, html="<p>words</p>", images=(), furniture=False):
    return {"page": page_n, "bbox": bbox, "html": html, "images": list(images),
            "furniture": furniture}


# bbox covering ~28% of the page: a real photo placement
PHOTO = img(5, [50, 100, 500, 400])


def test_unaccounted_chart_page_logs():
    losses = image_loss_pages({1: page([PHOTO])}, [blk(1, [50, 500, 500, 520])],
                              page_count=1, exempt_pages=set(), config=CONFIG)
    assert losses[1]["xrefs"][0]["xref"] == 5 and not losses[1]["vector"]


def test_declared_graphic_page_does_not_log():
    losses = image_loss_pages({1: page([PHOTO])}, [], page_count=1,
                              exempt_pages={1}, config=CONFIG)
    assert losses == {}


def test_decorative_repeat_does_not_log():
    logo = img(9, [500, 10, 550, 40], 148, 39)   # ~0.3% of page, on 15 pages
    pages = {n: page([logo]) for n in range(1, 16)}
    losses = image_loss_pages(pages, [], page_count=15, exempt_pages=set(), config=CONFIG)
    assert losses == {}


def test_converter_image_accounts_for_page():
    losses = image_loss_pages({1: page([PHOTO])},
                              [blk(1, [50, 100, 500, 400], html="", images=["images/a.jpg"])],
                              page_count=1, exempt_pages=set(), config=CONFIG)
    assert losses == {}


def test_table_block_covering_image_accounts_for_it():
    # moving-together p29 class: one large embedded image duplicated by the
    # converter's HTML table over the same bbox.
    table_img = img(7, [60, 180, 540, 640], 741, 640)
    losses = image_loss_pages(
        {1: page([table_img])},
        [blk(1, [63, 182, 537, 646], html="<table><tr><td>GHG</td></tr></table>")],
        page_count=1, exempt_pages=set(), config=CONFIG)
    assert losses == {}


def test_small_image_below_threshold_does_not_log():
    tiny = img(3, [10, 10, 40, 30], 100, 80)     # ~0.1% of page
    losses = image_loss_pages({1: page([tiny])}, [], page_count=1,
                              exempt_pages=set(), config=CONFIG)
    assert losses == {}


def test_vector_figure_with_caption_logs():
    losses = image_loss_pages(
        {1: page(drawings=120, text="Figure 5.3 Investment chart")}, [],
        page_count=1, exempt_pages=set(), config=CONFIG)
    assert losses[1]["vector"] is True and losses[1]["xrefs"] == []


def test_drawings_without_figure_caption_do_not_log():
    # national-roads p85 class: a table page's gridlines are drawings too.
    losses = image_loss_pages({1: page(drawings=120, text="Theme Comment TII Response")},
                              [], page_count=1, exempt_pages=set(), config=CONFIG)
    assert losses == {}


def test_edge_spine_sliver_does_not_log():
    # climate-action-plan-2024-annex p13 class: a full-height design spine
    # (~1.7% of page area but <2% of page width).
    spine = img(36, [-1, -1, 13, 595], 30, 1245)
    losses = image_loss_pages(
        {1: {**page([spine]), "width": 842, "height": 595}}, [],
        page_count=1, exempt_pages=set(), config=CONFIG)
    assert losses == {}


def test_vector_prose_mention_on_table_page_does_not_log():
    # national-roads p71 / cycle-network p277 class: a consultation/list table
    # whose prose mentions "Figure 5.1"; gridlines are the drawings.
    table_blk = {"page": 1, "bbox": [50, 100, 550, 700], "type": "TableGroup",
                 "html": "<table><tr><td>Figure 5.1 discussed</td></tr></table>",
                 "images": [], "furniture": False}
    losses = image_loss_pages(
        {1: page(drawings=200, text="Figure 5.1 Interurban Connectivity")},
        [table_blk], page_count=1, exempt_pages=set(), config=CONFIG)
    assert losses == {}


def test_vector_caption_must_start_a_span():
    losses = image_loss_pages(
        {1: page(drawings=200, text="as shown in Figure 5.3 in the chart")}, [],
        page_count=1, exempt_pages=set(), config=CONFIG)
    assert losses == {}


# --- follow-up: per-image converter matching (design D6, audit-decided) ---

PHOTO2 = img(6, [50, 450, 500, 750])


def test_second_chart_unaccounted_when_only_first_extracted():
    losses = image_loss_pages(
        {1: page([PHOTO, PHOTO2])},
        [blk(1, [50, 100, 500, 400], html="", images=["images/a.jpg"])],
        page_count=1, exempt_pages=set(), config=CONFIG)
    assert [x["xref"] for x in losses[1]["xrefs"]] == [6]


def test_both_charts_accounted_when_both_extracted():
    losses = image_loss_pages(
        {1: page([PHOTO, PHOTO2])},
        [blk(1, [50, 100, 500, 400], html="", images=["images/a.jpg"]),
         blk(1, [50, 450, 500, 750], html="", images=["images/b.jpg"])],
        page_count=1, exempt_pages=set(), config=CONFIG)
    assert losses == {}


def test_converter_crop_inside_placement_accounts():
    # Footer-banner class from the audit: the converter picture is a tight
    # crop lying wholly inside a much larger placement. Min-area share is 1.
    banner = img(18, [4, 781, 329, 860], 732, 177)
    losses = image_loss_pages(
        {1: {**page([banner]), "width": 595, "height": 842}},
        [blk(1, [23, 777, 120, 834], html="", images=["images/logo.jpg"])],
        page_count=1, exempt_pages=set(), config=CONFIG)
    assert losses == {}


def test_partial_overlap_below_half_min_share_logs():
    # One large converter bbox overlapping only 40% of the placement
    # (180x300 of 450x300): below the 50% min-area threshold, so it logs.
    losses = image_loss_pages(
        {1: page([PHOTO])},
        [blk(1, [320, 50, 900, 500], html="", images=["images/a.jpg"])],
        page_count=1, exempt_pages=set(), config=CONFIG)
    assert [x["xref"] for x in losses[1]["xrefs"]] == [5]


def test_two_crops_inside_one_placement_account():
    # Two converter crops, each lying wholly inside the placement: min-area
    # share is 1 for each, so the placement is accounted.
    losses = image_loss_pages(
        {1: page([PHOTO])},
        [blk(1, [50, 100, 230, 400], html="", images=["images/a.jpg"]),
         blk(1, [320, 100, 500, 400], html="", images=["images/b.jpg"])],
        page_count=1, exempt_pages=set(), config=CONFIG)
    assert losses == {}


def test_non_overlapping_converter_image_does_not_account():
    losses = image_loss_pages(
        {1: page([PHOTO])},
        [blk(1, [50, 450, 500, 750], html="", images=["images/elsewhere.jpg"])],
        page_count=1, exempt_pages=set(), config=CONFIG)
    assert [x["xref"] for x in losses[1]["xrefs"]] == [5]


def test_furniture_block_does_not_account():
    losses = image_loss_pages(
        {1: page([PHOTO])},
        [blk(1, [50, 100, 500, 400], furniture=True)],
        page_count=1, exempt_pages=set(), config=CONFIG)
    assert 1 in losses
