"""The text of Word paragraphs, for the FOI steps that read .docx logs."""
from docx.oxml.ns import qn

_PROPERTIES = {qn("w:pPr"), qn("w:rPr")}  # hold a w:tab of their own (tab stops)
# Not text of the paragraph: field codes, deleted text, text boxes, and the
# second copy Word writes of a drawing for older readers
_NOT_TEXT = {
    qn("w:instrText"), qn("w:delText"), qn("w:txbxContent"),
    "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback",
}


def paragraph_text(paragraph) -> str:
    """Text of a ``w:p`` element.

    python-docx's ``Paragraph.text`` skips runs inside content controls, fields
    and smart tags, which would lose text without a sign.
    """
    parts: list[str] = []

    def walk(element):
        for child in element:
            tag = child.tag
            if tag in _PROPERTIES or tag in _NOT_TEXT:
                continue
            if tag == qn("w:t"):
                parts.append(child.text or "")
            elif tag == qn("w:tab"):
                parts.append("\t")
            elif tag == qn("w:noBreakHyphen"):
                parts.append("-")
            elif tag == qn("w:cr") or (
                    tag == qn("w:br") and child.get(qn("w:type")) in (None, "textWrapping")):
                parts.append("\n")
            else:
                walk(child)

    walk(paragraph)
    return "".join(parts)
