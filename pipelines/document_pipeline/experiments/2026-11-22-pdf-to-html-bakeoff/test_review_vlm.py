"""review.py with a page-scoped VLM row: 'not converted' cells and the write guard (temp results dir)."""
import http.server
import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

import review

DOC = "climate-action-plan-2025-annex-of-actions"


class VlmRow(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._old = (review.RESULTS, review.RUBRIC)
        review.RESULTS = self.tmp
        review.RUBRIC = self.tmp / "rubric.json"
        row = self.tmp / "docling_vlm_500m" / DOC
        (row / "fragments").mkdir(parents=True)
        (row / "fragments" / "p001.html").write_text("<p>hello</p>")
        (row / "run.json").write_text(json.dumps({"s_per_page": 4.2, "device": "mps (mlx)", "page_set": "1", "heading_count": 1}))
        (row / "invented_words.json").write_text(json.dumps({"1": ["zanzibar"]}))
        (self.tmp / "fragments" / "docling_vlm_500m" / DOC).mkdir(parents=True)
        (self.tmp / "fragments" / "docling_vlm_500m" / DOC / "p001.html").write_text("<p>hello</p>")
        (self.tmp / "review").mkdir()
        (self.tmp / "review" / "assets").mkdir()
        pages = [{"doc_slug": DOC, "page": p, "label": f"l{p}", "reason": "r", "png": "x.png"} for p in (1, 9)]
        frags = [{"doc_slug": DOC, "page": 1, "tool": "docling_vlm_500m", "path": f"fragments/docling_vlm_500m/{DOC}/p001.html",
                  "isolated": True, "note": "n"},
                 {"doc_slug": DOC, "page": 9, "tool": "docling_vlm_500m", "not_converted": True, "error": "not converted"}]
        (self.tmp / "review_pages.json").write_text(json.dumps({"pages": pages, "fragments": frags}))
        review.RESULTS.joinpath("rubric.json").write_text(json.dumps({"entries": []}))

    def tearDown(self):
        review.RESULTS, review.RUBRIC = self._old

    def test_partial_row_renders_not_converted(self):
        review.build_index1()
        page = (self.tmp / "review" / "index1.html").read_text()
        self.assertIn("not converted (page outside this row's page set)", page)
        self.assertIn("zanzibar", page)               # item 4 evidence on the converted page
        self.assertNotIn("docling_vlm_2b", page)      # a row with no output is not shown

    def test_post_writes_only_rubric(self):
        review.Handler.stage = 1
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), review.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_port}"
        try:
            self.assertEqual(urllib.request.urlopen(base + "/").status, 200)
            before = sorted(p.relative_to(self.tmp).as_posix() for p in self.tmp.rglob("*") if p.is_file())
            body = json.dumps({"stage": 1, "doc_slug": DOC, "page": 1, "tool": "docling_vlm_500m", "rule": 2,
                               "verdict": "pass", "note": ""}).encode()
            req = urllib.request.Request(base + "/answer", body, {"Content-Type": "application/json"})
            self.assertEqual(urllib.request.urlopen(req).status, 200)
            after = sorted(p.relative_to(self.tmp).as_posix() for p in self.tmp.rglob("*") if p.is_file())
            self.assertEqual(before, after)                               # no new file
            self.assertEqual(len(json.loads((self.tmp / "rubric.json").read_text())["entries"]), 1)
        finally:
            srv.shutdown()
            review.Handler.stage = 0


if __name__ == "__main__":
    unittest.main()
