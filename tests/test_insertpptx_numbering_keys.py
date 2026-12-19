"""insertpptx 項目の chapter / section / subsection / nonumbering / stay キーのテスト。

実行: python -m unittest discover -s tests
"""

import unittest

from md_merge._procedure import (
    check_procedure_notation,
    insertpptx_numbering_errors,
    normalize_recipe,
)
from md_merge.pptmerge._config import ConfigError, validate_config
from md_merge.pptmerge._slide_operation import SlideOperation
from md_merge.pptmerge._slide_titles import compute_chapt_section_titles
from md_merge.validate import validate_recipe


def _run(*items):
    """items: ("slide", 本文, 項目キー dict | None) または (operation 名, value)。"""
    ops = []
    texts = []
    for item in items:
        if item[0] == "slide":
            _kind, body, keys = item
            texts.append(body)
            n = len(texts)
            ops.append(SlideOperation(
                action="insertslide", value="", source="a.pptx", slidenum=n,
                slidetitle=f"T{n}", composedslidenum=n, numbering=keys,
            ))
        else:
            ops.append(SlideOperation(
                action=item[0], value=item[1], source="", slidenum=0, slidetitle="", composedslidenum=0,
            ))
    return [title for _n, title in compute_chapt_section_titles(ops, texts, None)]


def _s(body="", **keys):
    return ("slide", body, keys or None)


class TestTitles(unittest.TestCase):
    def test_chapter_plus_like_marker(self):
        # 依頼例: chapter: "+" / section: "0" の項目は #CHAPT# スライドと同じ
        self.assertEqual(
            _run(_s(chapter="+", section="0"), _s(), _s(), _s(chapter="+", section="0"), _s()),
            ["1) T1", "1.1) T2", "1.2) T3", "2) T4", "2.1) T5"],
        )

    def test_applied_to_every_slide_of_item(self):
        # 複数スライドの項目では各スライドに同じ指定を適用する
        self.assertEqual(_run(_s(chapter="+"), _s(chapter="+"), _s()), ["1) T1", "2) T2", "2.1) T3"])

    def test_values(self):
        self.assertEqual(_run(_s(chapter=3), _s(), _s(chapter="+2"), _s(chapter="-")), ["3) T1", "3.1) T2", "5) T3", "4) T4"])
        self.assertEqual(_run(_s(chapter=None)), ["1) T1"])  # 値の省略は +1

    def test_section_and_subsection(self):
        self.assertEqual(
            _run(_s(chapter="+"), _s(section="+"), _s(section=5), _s(subsection="+"), _s(subsection="+"), _s()),
            ["1) T1", "1.1) T2", "1.5) T3", "1.5.1) T4", "1.5.2) T5", "1.6) T6"],
        )

    def test_highest_level_decides_format(self):
        self.assertEqual(_run(_s(chapter=2, section=3), _s()), ["2) T1", "2.4) T2"])
        self.assertEqual(_run(_s(section=2, subsection=4), _s(subsection="+")), ["0.2) T1", "0.2.5) T2"])

    def test_keys_override_slide_markers(self):
        self.assertEqual(
            _run(_s("#CHAPT#"), _s("#CHAPT#", section="+"), _s("#SUBSECTION#", section=1)),
            ["1) T1", "1.1) T2", "1.1) T3"],
        )

    def test_nonumbering(self):
        self.assertEqual(_run(_s(chapter="+", nonumbering=True), _s()), ["1.1) T2"])
        # false はスライドの #NONUMBERING# を打ち消さない
        self.assertEqual(_run(_s("#NONUMBERING#", nonumbering=False), _s()), ["0.2) T2"])

    def test_stay(self):
        self.assertEqual(_run(_s("#CHAPT#"), _s(), _s(stay=True), _s(stay=True), _s()),
                         ["1) T1", "1.1) T2", "1.1) T3", "1.1) T4", "1.2) T5"])
        # stay: true とスライドの #CHAPT# はマーカー同士と同じ（カウンタは進まない）
        self.assertEqual(_run(_s("#CHAPT#"), _s("#CHAPT#", stay=True)), ["1) T1", "1) T2"])

    def test_freeze_blocks_item_keys(self):
        self.assertEqual(
            _run(_s(chapter="+"), ("beginstay", ""), _s(chapter="+"), ("endstay", ""), _s(chapter="+")),
            ["1) T1", "1) T2", "2) T3"],
        )

    def test_with_chapter_operation(self):
        self.assertEqual(_run(("chapter", "3"), _s(chapter="+"), _s()), ["4) T1", "4.1) T2"])


class TestNotation(unittest.TestCase):
    def test_v2_keys_belong_to_insertpptx(self):
        r = normalize_recipe({"version": 4, "procedure": [
            {"insertpptx": "a.pptx", "slides": 1, "chapter": "+", "section": "0",
             "subsection": 1, "nonumbering": False, "stay": False},
        ]})
        self.assertEqual(r["procedure"], [{
            "operation": "insertpptx", "pptxfilename": "a.pptx", "slides": 1, "chapter": "+",
            "section": "0", "subsection": 1, "nonumbering": False, "stay": False,
        }])

    def test_v2_empty_value_is_kept(self):
        r = normalize_recipe({"version": 4, "procedure": [{"insertpptx": "a.pptx", "chapter": None}]})
        self.assertEqual(r["procedure"], [{"operation": "insertpptx", "pptxfilename": "a.pptx", "chapter": None}])

    def test_v2_ambiguous_ops_are_still_errors(self):
        self.assertTrue(check_procedure_notation({"version": 4, "procedure": [{"section": 2, "chapter": 1}]}))

    def test_v1(self):
        for item in (
            {"operation": "insertpptx", "pptxfilename": "a.pptx", "chapter": "+"},
            {"pptxfilename": "a.pptx", "section": 1, "stay": False},
        ):
            with self.subTest(item=item):
                self.assertEqual(check_procedure_notation({"procedure": [item]}), [])


class TestValueCheck(unittest.TestCase):
    def test_valid(self):
        for v in (None, 0, 3, "3", "+", "+2", "-", "-1", " + "):
            with self.subTest(v=v):
                self.assertEqual(insertpptx_numbering_errors({"chapter": v}), [])

    def test_invalid(self):
        for item in (
            {"chapter": "x"}, {"section": True}, {"subsection": 1.5}, {"chapter": "++"},
            {"nonumbering": "yes"}, {"stay": 1},
            {"stay": True, "chapter": "+"},
        ):
            with self.subTest(item=item):
                self.assertTrue(insertpptx_numbering_errors(item))

    def test_pptmerge_config_error(self):
        cfg = {"output": {"pptxfilename": "o.pptx"},
               "procedure": [{"operation": "insertpptx", "pptxfilename": "a.pptx", "chapter": "x"}]}
        with self.assertRaises(ConfigError):
            validate_config(cfg)

    def test_validate_warnings(self):
        base = {"output": {"pptxfilename": "o.pptx"}}
        w = validate_recipe({**base, "indexer": {"pptxnumbering": "chapt_section"},
                             "procedure": [{"operation": "insertpptx", "pptxfilename": "a.pptx", "chapter": "x"}]})
        self.assertTrue(any("chapter の値が不正" in m for m in w))
        w = validate_recipe({**base, "procedure": [{"operation": "insertpptx", "pptxfilename": "a.pptx", "chapter": "+"}]})
        self.assertTrue(any("chapter_section / section のときだけ" in m for m in w))
        w = validate_recipe({**base, "indexer": {"pptxnumbering": "chapt_section"},
                             "procedure": [{"operation": "insertpptx", "pptxfilename": "a.pptx", "chapter": "+"}]})
        self.assertFalse([m for m in w if "procedure[0]" in m])


if __name__ == "__main__":
    unittest.main()
