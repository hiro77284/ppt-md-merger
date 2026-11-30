"""pptmerge 後に #NOREPLACE# / #NONUMBERING# の文字列が消えることのテスト。

実行: python -m unittest discover -s tests
"""

import tempfile
import unittest
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches

from md_merge.pptmerge._slide_operation import SlideOperation
from md_merge.pptmerge._slide_titles import (
    compute_chapt_section_titles,
    load_slide_all_shape_texts,
    modify_slide_shapes,
)


def _add_slide(prs, *paragraphs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(2))
    box.text_frame.text = paragraphs[0]
    for p in paragraphs[1:]:
        box.text_frame.add_paragraph().text = p
    return box


def _texts(prs):
    return [
        [p.text for shape in slide.shapes if shape.has_text_frame for p in shape.text_frame.paragraphs]
        for slide in prs.slides
    ]


class TestFlagMarkerStrip(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "merged.pptx"

    def tearDown(self):
        self._tmp.cleanup()

    def _modify(self, prs, csl_mode="strip"):
        prs.save(str(self.path))
        prs = Presentation(str(self.path))
        modify_slide_shapes(self.path, prs, csl_mode, deletecsp=False)
        return Presentation(str(self.path))

    def test_nonumbering_removed(self):
        prs = Presentation()
        _add_slide(prs, "本文", "#NONUMBERING# 残す")
        self.assertEqual(_texts(self._modify(prs)), [["本文", "残す"]])

    def test_noreplace_removed_but_other_cleanup_still_skipped(self):
        prs = Presentation()
        _add_slide(prs, "#NOREPLACE#", "#CHAPT# 章", "x #CSL# y")
        _add_slide(prs, "#CHAPT# 章", "x #CSL# y")
        out = _texts(self._modify(prs))
        # NOREPLACE スライドは #CHAPT# / #CSL# を残し、#NOREPLACE# だけ消える
        self.assertEqual(out[0], ["", "#CHAPT# 章", "x #CSL# y"])
        self.assertEqual(out[1], ["", "x "])

    def test_both_markers_inline(self):
        prs = Presentation()
        _add_slide(prs, "a #NOREPLACE# b #NONUMBERING#c")
        self.assertEqual(_texts(self._modify(prs)), [["a b c"]])

    def test_marker_split_across_runs(self):
        prs = Presentation()
        box = _add_slide(prs, "")
        para = box.text_frame.paragraphs[0]
        for t in ("前 #NONUM", "BERING# 後"):
            para.add_run().text = t
        self.assertEqual(_texts(self._modify(prs)), [["前 後"]])

    def test_table_and_group(self):
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        table = slide.shapes.add_table(1, 1, Inches(1), Inches(1), Inches(2), Inches(1)).table
        table.cell(0, 0).text = "#NONUMBERING#セル"
        group = slide.shapes.add_group_shape()
        child = group.shapes.add_textbox(Inches(1), Inches(3), Inches(2), Inches(1))
        child.text_frame.text = "#NOREPLACE# 子"
        out = self._modify(prs)
        s = out.slides[0]
        tbl = [sh for sh in s.shapes if sh.has_table][0].table
        grp = [sh for sh in s.shapes if sh.shape_type == 6][0]
        self.assertEqual(tbl.cell(0, 0).text, "セル")
        self.assertEqual(grp.shapes[0].text_frame.text, "子")

    def test_detection_happens_before_strip(self):
        """付番判定はマーカー除去前のテキストで行われる（postprocess と同じ順序）。"""
        prs = Presentation()
        _add_slide(prs, "#CHAPT#")
        _add_slide(prs, "#NONUMBERING#")
        _add_slide(prs, "")
        texts = load_slide_all_shape_texts(prs)
        ops = [
            SlideOperation(action="insertslide", value="", source="a.pptx", slidenum=i,
                           slidetitle=f"T{i}", composedslidenum=i)
            for i in (1, 2, 3)
        ]
        titles = compute_chapt_section_titles(ops, texts, None)
        out = self._modify(prs)
        self.assertEqual([n for n, _ in titles], [1, 3])
        self.assertEqual(_texts(out)[1], [""])


if __name__ == "__main__":
    unittest.main()
