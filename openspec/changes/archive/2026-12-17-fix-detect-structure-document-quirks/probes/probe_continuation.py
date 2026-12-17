"""For every document: the TOC block, and the first page after it with the
outcome of each continuation test. Shows which pages the running-header guard
alone excludes."""
import json, sys
from pathlib import Path

import process as P  # detect_structure/process.py via PYTHONPATH

inp = Path(sys.argv[1])
recs = json.load(open(inp))["results"]
for rec in recs:
    pages = P.load_pages(inp.parent, rec)
    if not pages:
        continue
    body = P.body_size(pages)
    _e, toc_pages, _l, _f = P.parse_toc(pages, body)
    if not toc_pages:
        continue
    running = P.running_header_texts(pages)
    leads = P.running_header_leads(pages)
    by = {p["number"]: p for p in pages}
    nxt = by.get(toc_pages[-1] + 1)
    if nxt is None:
        continue
    sig = P._page_toc_signals(nxt, body)
    nums = sig[3] + P._leader_page_lines(nxt)
    listof = P._opens_with_list_of_title(nxt, running, leads)
    hdr_ok = P._shares_contents_header(by[toc_pages[-1]], nxt, running, leads)
    verdict = ("HEADER-GUARD-ONLY" if nums >= 3 and not listof and not hdr_ok
               else "nums<3" if nums < 3 else "list-of" if listof else "?")
    print(f"{rec['doc_slug'][:55]:55} toc={toc_pages} next={nxt['number']} "
          f"nums={nums} listof={listof} hdr_ok={hdr_ok} {verdict}")
