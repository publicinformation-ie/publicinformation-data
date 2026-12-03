"""Reproduce the 2026-12-02 text-loss triage (task 8.2/8.3 evidence).

Read-only. Joins assemble_html errors and output with extract_pages pages,
convert_pdfs blocks and the built section HTML, and classifies every TextLoss
page by where its missing words came from:

  figure     span centre inside an image-bearing converter block (Figure,
             Picture, FigureGroup, ...) - the text is in the published image
  table      span centre inside a Table/TableGroup block
  prose      anything else - text the converter dropped
  garble     the PDF text layer itself is obfuscated (Caesar +3 shift or
             mojibake), detected against a vocabulary built from clean pages
  toc/list   a TableOfContents block lost its entries, or a list group's items
             were emptied

Writes a JSON sidecar next to itself and prints the summary used in
textloss-triage-2026-12-02.md. Nothing outside the report and the sidecar is
written.
"""
from __future__ import annotations

import collections
import glob
import gzip
import json
import re
import sys

REPO = "/Volumes/ext/dev/publicinformation/publicinformation-data"
sys.path.insert(0, f"{REPO}/src")
sys.path.insert(0, f"{REPO}/pipelines/document_pipeline")
from steps.assemble_html import recall  # noqa: E402

DP = f"{REPO}/pipelines/document_pipeline"
HERE = f"{REPO}/openspec/changes/adopt-marker-html-conversion"
MOJIBAKE = re.compile(r"[\u0100-\u024f\u02b0-\u02ff\u1e00-\u1eff]")
SHIFT = {c: chr((ord(c) - 97 - 3) % 26 + 97) for c in "abcdefghijklmnopqrstuvwxyz"}
SHIFT.update({c.upper(): chr((ord(c) - 65 - 3) % 26 + 65) for c in "abcdefghijklmnopqrstuvwxyz"})


def caesar(word: str) -> str:
    return "".join(SHIFT.get(c, c) for c in word)


def centre_inside(bbox, boxes) -> bool:
    cx = (bbox[0] + bbox[2]) / 2
    cy = (bbox[1] + bbox[3]) / 2
    return any(b[0] <= cx <= b[2] and b[1] <= cy <= b[3] for b in boxes)


def load_pages(slug: str) -> dict:
    return {d["number"]: d for d in
            (json.load(open(p)) for p in glob.glob(f"{DP}/steps/extract_pages/pages/{slug}/*.json"))}


def load_blocks(slug: str, cache_dir: str) -> list:
    with gzip.open(f"{REPO}/.cache/document_pipeline/{cache_dir}/blocks.json.gz") as f:
        return json.load(f)["blocks"]


def published_by_page(slug: str) -> dict:
    files = glob.glob(f"{DP}/steps/assemble_html/bundles/{slug}/sections/**/*.html", recursive=True)
    return recall.published_text_by_page([open(f).read() for f in sorted(files)])


assembled = json.load(open(f"{DP}/steps/assemble_html/output.json"))
by_slug = {r["doc_slug"]: r for r in assembled["results"]}
errors = json.load(open(f"{DP}/steps/assemble_html/errors.json"))
converted = {r["doc_slug"]: r for r in json.load(open(f"{DP}/steps/convert_pdfs/output.json"))["results"]}
graphic = {r["doc_slug"]: set(r["candidates"])
           for r in json.load(open(f"{DP}/steps/detect_graphic_pages/output.json"))["results"]}
override = json.load(open(f"{DP}/steps/assemble_html/override.json"))
accepted = collections.defaultdict(set)
for doc, entry in override.items():
    if isinstance(entry, dict):
        for a in entry.get("accepted_text_loss") or []:
            accepted[doc].add(int(a["page"]))

tl_pages: dict[str, set] = collections.defaultdict(set)
cov_pages: dict[str, set] = collections.defaultdict(set)
for e in errors:
    if e["error_type"] == "TextLoss":
        tl_pages[e["context"]["doc_slug"]].add(e["context"]["page"])
    elif e["error_type"] == "CoverageGap":
        cov_pages[e["context"]["doc_slug"]].add(e["context"]["page"])

# Vocabulary of ordinary words, from pages whose text layer looks clean.
normal_vocab: set[str] = set()
for path in glob.glob(f"{DP}/steps/extract_pages/pages/*/*.json"):
    d = json.load(open(path))
    text = " ".join(s["text"] for s in d["spans"])
    letters = [c for c in text if c.isalpha()]
    if letters and sum(1 for c in letters if c.isupper()) / len(letters) < 0.2 and len(letters) >= 40:
        normal_vocab.update(w.lower() for w in re.findall(r"[A-Za-z]{4,}", text))

rows = []
for slug in sorted(tl_pages):
    ext = load_pages(slug)
    blocks = load_blocks(slug, converted[slug]["cache_dir"])
    pub = published_by_page(slug)
    margin = recall.margin_furniture_boxes(ext)
    for page in sorted(tl_pages[slug]):
        p = ext[page]
        bl = [b for b in blocks if b["page"] == page]
        img_boxes = [b["bbox"] for b in bl
                     if b.get("images") and b["type"] not in ("PageHeader", "PageFooter")]
        tbl_boxes = [b["bbox"] for b in bl if b["type"] in ("Table", "TableGroup")]
        furn = ([b["bbox"] for b in bl
                 if b.get("furniture") or b["type"] in ("PageHeader", "PageFooter")]
                + margin.get(page, []))
        kept = [s for s in p["spans"] if not centre_inside(s["bbox"], furn)]
        ref_list = recall.normalise_words(recall.reference_text(kept, furn, 3.0))
        pub_words = collections.Counter(recall.normalise_words(pub.get(page, "")))
        ref = collections.Counter(ref_list)
        lost = ref - pub_words
        matched = sum((ref & pub_words).values())
        groups = collections.Counter()
        for s in kept:
            where = ("figure" if centre_inside(s["bbox"], img_boxes)
                     else "table" if centre_inside(s["bbox"], tbl_boxes) else "prose")
            for w in recall.normalise_words(s["text"]):
                if lost.get(w, 0) > 0:
                    groups[where] += 1
                    lost[w] -= 1
        total = len(ref_list)
        words4 = [w.lower() for w in re.findall(r"[A-Za-z]{4,}", " ".join(s["text"] for s in p["spans"]))]
        cae = sum(1 for w in words4 if caesar(w) in normal_vocab and w not in normal_vocab)
        text = " ".join(s["text"] for s in p["spans"])
        rows.append({
            "doc": slug, "page": page, "pages": len(ext),
            "recall": round(matched / total, 4) if total else None,
            "ref_words": total, "missing": sum(groups.values()),
            "missing_figure": groups["figure"], "missing_table": groups["table"],
            "missing_prose": groups["prose"],
            "post_rule_recall": round((matched + groups["figure"]) / total, 4) if total else None,
            "image_blocks": len(img_boxes), "table_blocks": len(tbl_boxes),
            "empty_blocks": sum(1 for b in bl if b["type"] in ("Text", "ListGroup", "ListItem")
                                and not (b.get("html") or "").strip()),
            "toc_blocks": sum(1 for b in bl if b["type"] == "TableOfContents"),
            "empty_lists": sum(1 for b in bl if '<li block-type="ListItem"></li>' in (b.get("html") or "")),
            "swallowed": sum(1 for b in bl if not b.get("furniture")
                             and b["type"] not in ("PageHeader", "PageFooter")),
            "caesar_share": round(cae / len(words4), 2) if words4 else 0,
            "mojibake_share": round(len(MOJIBAKE.findall(text)) / max(1, len(text)), 3),
            "graphic_candidate": page in graphic.get(slug, set()),
            "accepted": page in accepted.get(slug, set()),
        })

json.dump(rows, open(f"{HERE}/textloss-triage-2026-12-02.json", "w"), indent=1)
print(f"{len(rows)} TextLoss pages triaged -> textloss-triage-2026-12-02.json")
