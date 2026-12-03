"""Tests for vlm_lib. Run in the VLM env: results/envs/docling_vlm/bin/python -I -m unittest test_vlm_lib"""
import unittest

import vlm_lib


class PageSet(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(vlm_lib.parse_page_set("1-3,7,10-11"), [1, 2, 3, 7, 10, 11])
        self.assertEqual(vlm_lib.parse_page_set("3,4,188"), [3, 4, 188])

    def test_bad(self):
        for bad in ("", "0", "5-2", "a"):
            with self.assertRaises(ValueError):
                vlm_lib.parse_page_set(bad)

    def test_runs(self):
        self.assertEqual(vlm_lib.contiguous_runs([3, 4, 5, 9, 10, 188]), [(3, 5), (9, 10), (188, 188)])


class RunJson(unittest.TestCase):
    def _run(self, **kw):
        per_page = [{"page": 3, "seconds": 1.5, "errors": [], "truncated": False, "stop_reason": "end_of_sequence"}]
        base = dict(tool="docling_vlm_500m", doc_slug="d", pages=[3], preset="granite_docling_v2_500m",
                    repo_id="ibm-granite/granite-docling-v2-500m", engine="mlx", device="mps (mlx)", scale=2.0,
                    max_new_tokens=8192, batch_size=1, doclang_tasks=None, force_backend_text=False,
                    do_char_normalization=True, versions={"docling": "2.155.0"}, model_load_s=3.0,
                    convert_s=2.0, per_page=per_page, peak_memory_mb=900, started="s", finished="f")
        base.update(kw)
        return vlm_lib.build_run_json(**base)

    def test_every_field_present_and_one_based_pages(self):
        run = self._run()
        for f in vlm_lib.RUN_FIELDS:
            self.assertIn(f, run)
            self.assertIsNotNone(run[f] if f != "doclang_tasks" else 0)
        self.assertEqual(run["per_page"][0]["page"], 3)
        for f in vlm_lib.PER_PAGE_FIELDS:
            self.assertIn(f, run["per_page"][0])

    def test_images_field_only_when_fallback_ran(self):
        self.assertNotIn("images", self._run())
        self.assertEqual(self._run(images="cropped-from-source")["images"], "cropped-from-source")

    def test_missing_per_page_field_fails(self):
        with self.assertRaises(ValueError):
            self._run(per_page=[{"page": 1}])


class Truncation(unittest.TestCase):
    def test_flags(self):
        self.assertFalse(vlm_lib.is_truncated("<doclang>x</doclang>", "end_of_sequence"))
        self.assertTrue(vlm_lib.is_truncated("<doclang>x", None))
        self.assertTrue(vlm_lib.is_truncated(None))


class Headings(unittest.TestCase):
    def test_title_and_two_section_levels(self):
        from docling_core.types.doc import DoclingDocument
        d = DoclingDocument(name="t")
        d.add_title("Chapter One")
        d.add_heading("Section A", level=1)
        d.add_heading("Sub A1", level=2)
        h = vlm_lib.headings_from_doc(d)
        self.assertEqual([(x["kind"], x["level"], x["text"]) for x in h],
                         [("TitleItem", 0, "Chapter One"), ("SectionHeaderItem", 1, "Section A"),
                          ("SectionHeaderItem", 2, "Sub A1")])


class Invented(unittest.TestCase):
    LAYER = "Cycle network plan for the Greater Dublin Area. Safe routes for all riders and walkers every day."

    def test_exactly_the_inserted_word(self):
        out = "<p>Cycle network plan for the Greater Dublin Area.</p><p>Safe routes for all riders and walkers every day. Zanzibar</p>"
        self.assertEqual(vlm_lib.invented_words(out, self.LAYER), ["zanzibar"])

    def test_clean_page_has_none(self):
        self.assertEqual(vlm_lib.invented_words("<p>Safe routes for all riders</p>", self.LAYER), [])

    def test_born_digital(self):
        self.assertTrue(vlm_lib.is_born_digital("word " * 25))
        self.assertFalse(vlm_lib.is_born_digital("scan"))


if __name__ == "__main__":
    unittest.main()
