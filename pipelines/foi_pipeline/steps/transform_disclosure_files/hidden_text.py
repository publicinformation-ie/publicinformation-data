"""Remove the text a dark box hides, so that no extractor can read it.

Some bodies "redact" a PDF by drawing a black box over a name. The text is still
in the file. A character counts as hidden when a dark, solid box (page drawing,
or Highlight or Square annotation) covers its centre and either the box is
painted after it or the character is dark too. White text on a dark header
painted first stays. A page where only punctuation is hidden is left as it is.

Not covered: boxes that are images, thick strokes or dark grey, and white text
on white. See README.md.
"""
_DARK_BOX = 0.2
_DARK_TEXT = 0.35
_MIN_SIDE = 5.0
_SOLID = 0.9


def _luminance(colour) -> float | None:
    if colour is None:
        return None
    if len(colour) == 1:
        return colour[0]
    if len(colour) == 3:
        return 0.3 * colour[0] + 0.59 * colour[1] + 0.11 * colour[2]
    if len(colour) == 4:  # CMYK
        return 1 - min(1.0, 0.3 * colour[0] + 0.59 * colour[1] + 0.11 * colour[2] + colour[3])
    return None


def _dark_boxes(page) -> list[tuple]:
    """(paint order, rect) of each dark box; annotations are painted last."""
    boxes = []

    def add(order, rect, colour):
        lum = _luminance(colour)
        page_sized = rect.width > 0.9 * page.rect.width and rect.height > 0.9 * page.rect.height
        if (lum is not None and lum < _DARK_BOX and rect.width > _MIN_SIDE
                and rect.height > _MIN_SIDE and not page_sized):
            boxes.append((order, rect))

    for drawing in page.get_drawings():
        if "f" not in drawing["type"] or (drawing.get("fill_opacity") or 0) < _SOLID:
            continue
        rects = [item[1] if item[0] == "re" else item[1].rect
                 for item in drawing["items"] if item[0] in ("re", "qu")] or [drawing["rect"]]
        for rect in rects:
            # An even-odd fill of two nested rects paints only the frame between them
            if drawing.get("even_odd") and any(o != rect and (o in rect or rect in o) for o in rects):
                continue
            add(drawing["seqno"], rect, drawing["fill"])
    for annot in page.annots():
        kind = annot.type[1]
        if kind == "Highlight":
            points = annot.vertices or []
            for i in range(0, len(points) - 3, 4):
                xs, ys = zip(*points[i:i + 4])
                add(float("inf"), type(page.rect)(min(xs), min(ys), max(xs), max(ys)),
                    annot.colors.get("stroke"))
        elif kind == "Square":
            add(float("inf"), annot.rect, annot.colors.get("fill"))
    return boxes


def _hidden_chars(page) -> list[tuple[str, float, float]]:
    """(character, x, y) of each hidden character, at its centre."""
    boxes = _dark_boxes(page)
    if not boxes:
        return []
    hidden = []
    for span in page.get_texttrace():
        lum = _luminance(span["color"])
        dark = lum is not None and lum < _DARK_TEXT
        for char in span["chars"]:
            if not chr(char[0]).strip():
                continue
            x0, y0, x1, y1 = char[3]
            x, y = (x0 + x1) / 2, (y0 + y1) / 2
            if any((dark or order > span["seqno"])
                   and r.x0 <= x <= r.x1 and r.y0 <= y <= r.y1 for order, r in boxes):
                hidden.append((chr(char[0]), x, y))
    return hidden


def remove_hidden_text(file_bytes: bytes) -> tuple[bytes, list[int]]:
    """Return the PDF without its hidden text, and the 1-based pages changed.

    A file with no hidden text is returned as it is. Raises when hidden text
    cannot be removed, so that the file gives no rows.
    """
    import pymupdf
    # candidates imports process, which imports this module
    from steps.transform_disclosure_files.candidates import _PYMUPDF_LOCK

    with _PYMUPDF_LOCK, pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
        changed = []
        for number, page in enumerate(doc, 1):
            hidden = _hidden_chars(page)
            # Punctuation alone names nobody, and rewriting a page can change
            # which extractor wins
            if not any(c.isalnum() for c, _, _ in hidden):
                continue
            for _, x, y in hidden:
                # A point-sized mark: a character-sized one would take its neighbours too
                page.add_redact_annot(pymupdf.Rect(x - 0.2, y - 0.2, x + 0.2, y + 0.2),
                                      fill=False, cross_out=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                                  graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
            if _hidden_chars(page):
                raise ValueError(f"hidden text could not be removed from page {number}")
            changed.append(number)
        if not changed:
            return file_bytes, []
        # garbage=3 drops the old content streams, which still hold the text
        return doc.tobytes(garbage=3, deflate=True, no_new_id=True), changed
