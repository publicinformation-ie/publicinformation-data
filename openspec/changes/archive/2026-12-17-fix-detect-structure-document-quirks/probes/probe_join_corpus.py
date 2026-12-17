"""Across every document's TOC pages (as currently selected), list rows that a
candidate 'first-line page' join rule would join onto a paged previous row:
row unnumbered, unpaged, unlabelled, same size, hanging indent (x0 > prev x0 + 2),
directly below (gap within [-0.2*size, 0.6*size]). Variant A also requires the
previous row to carry a heading number."""
import json, sys
from pathlib import Path

import process as P

inp = Path(sys.argv[1])
captured = []
orig = P._join_wrapped_rows
P._join_wrapped_rows = lambda rows: (captured.append(rows), orig(rows))[1]

for rec in json.load(open(inp))["results"]:
    pages = P.load_pages(inp.parent, rec)
    if not pages:
        continue
    captured.clear()
    P.parse_toc(pages, P.body_size(pages))
    for rows in captured:
        paged = P._paged_columns(rows)
        for prev, row in zip(rows, rows[1:]):
            gap = row["top"] - prev["bottom"]
            if (prev["printed_page"] is not None and row["printed_page"] is None
                    and row["number"] is None and not row.get("label")
                    and P._column(row) in paged and P._column(prev) in paged
                    and not P._ENTRY_LABEL_RE.match(row["title"])
                    and abs(row["size"] - prev["size"]) <= P.TOC_WRAP_SIZE_TOLERANCE
                    and row["x0"] > prev["x0"] + 2.0
                    and -0.2 * row["size"] <= gap <= P.TOC_WRAP_MAX_GAP * row["size"]):
                tag = "A" if prev["number"] else "B"
                print(f"{tag} {rec['doc_slug'][:40]:40} gap={gap:5.1f} dx={row['x0']-prev['x0']:5.1f} "
                      f"| {prev['number']!s:5} {prev['title'][-45:]!r} (p{prev['printed_page']}) + {row['title'][:50]!r}")
