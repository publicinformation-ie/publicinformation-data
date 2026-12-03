"""Command-building tests for run.py (system python, no conversion runs)."""
import tempfile
import unittest
from pathlib import Path

import run


class Capture:
    def __init__(self):
        self.cmds = []

    def __call__(self, cmd, log_path, env=None, cwd=None):
        self.cmds.append((cmd, dict(env or {})))
        return 0, 0.1, 0, ""


class Commands(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "logs").mkdir()
        self._old = (run.RESULTS, run.run_child, run.pdf_pages)
        run.RESULTS = self.tmp
        run.MODELS_DIR = self.tmp / "docling_models"
        self.cap = Capture()
        run.run_child = self.cap
        run.pdf_pages = lambda pdf: 96

    def tearDown(self):
        run.RESULTS, run.run_child, run.pdf_pages = self._old

    def test_vlm_command_carries_page_set(self):
        run.run_tool("docling_vlm_500m", "doc", Path("doc.pdf"), self.tmp / "o", False, page_set="1-5")
        cmd, env = self.cap.cmds[0]
        self.assertIn("worker_docling_vlm.py", cmd[1])
        self.assertEqual(cmd[cmd.index("--page-set") + 1], "1-5")
        self.assertEqual(cmd[cmd.index("--preset") + 1], "granite_docling_v2_500m")
        self.assertEqual(cmd[cmd.index("--engine") + 1], "mlx")
        self.assertNotIn("--backend-text", cmd)
        self.assertTrue(env["DOCLING_ARTIFACTS_PATH"].endswith("docling_models"))

    def test_bt_and_2b_rows(self):
        run.run_tool("docling_vlm_500m_bt", "doc", Path("doc.pdf"), self.tmp / "o2", False, page_set="3,4")
        run.run_tool("docling_vlm_2b", "doc", Path("doc.pdf"), self.tmp / "o3", False)
        bt, two = self.cap.cmds[0][0], self.cap.cmds[1][0]
        self.assertIn("--backend-text", bt)
        self.assertEqual(two[two.index("--preset") + 1], "granite_docling_v2_2b")
        self.assertNotIn("--page-set", two)

    def test_existing_rows_unchanged(self):
        run.run_tool("docling", "doc", Path("doc.pdf"), self.tmp / "o4", True)
        cmd = self.cap.cmds[0][0]
        self.assertEqual([Path(c).name for c in cmd[:2]], ["python", "worker_docling.py"])
        self.assertEqual(cmd[-2:], ["--pages", str(run.SMOKE_PAGES)])
        self.assertNotIn("--page-set", cmd)

    def test_bare_run_skips_vlm_rows(self):
        self.assertTrue(set(run.VLM_ROWS).isdisjoint(run.TOOLS1_BASE))
        self.assertTrue(set(run.VLM_ROWS) <= set(run.TOOLS1))


if __name__ == "__main__":
    unittest.main()
