"""Dump the TOC rows of one page just before _join_wrapped_rows runs."""
import json, sys
from pathlib import Path

import process as P

pages_dir, slug, num = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
inp = pages_dir.parent / "output.json"
rec = next(r for r in json.load(open(inp))["results"] if r["doc_slug"] == slug)
pages = P.load_pages(inp.parent, rec)
running, leads = P.running_header_texts(pages), P.running_header_leads(pages)
page = next(p for p in pages if p["number"] == num)

orig = P._join_wrapped_rows
def spy(rows):
    print("paged columns:", P._paged_columns(rows))
    for r in rows:
        print(f"col={P._column(r):3} x0={r['x0']:6} top={r['top']:6.1f} bot={r['bottom']:6.1f} "
              f"size={r['size']:4.1f} num={r['number']!s:5} pg={r['printed_page']!s:4} {r['title'][:60]}")
    return orig(rows)
P._join_wrapped_rows = spy
P._parse_toc_page(page, running, leads)
