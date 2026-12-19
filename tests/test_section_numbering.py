"""pptmerge section モード（節だけの 1 階層の連番）のテスト。

実行: python -m unittest discover -s tests
"""

import unittest

from md_merge.pptmerge._config import ConfigError, validate_config
from md_merge.pptmerge._slide_operation import SlideOperation
from md_merge.pptmerge._slide_titles import (
    compute_numbered_titles,
    compute_section_only_titles,
    pptxnumbering_mode,
)
from md_merge.validate import validate_recipe

_CFG = {"indexer": {"pptxnumbering": "section"}}


def _ops(items):
    ops = []
    texts = []
    for item in items:
        if item[0] == "slide":
            body = item[1]
            keys = item[2] if len(item) > 2 else None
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
    return ops, texts


def _run(*items, config=_CFG):
    ops, texts = _ops(items)
    return [(n, title) for n, title in compute_section_only_titles(ops, texts, config)]


def _titles(*items, config=_CFG):
    return [t for _n, t in _run(*items, config=config)]


class TestSectionOnly(unittest.TestCase):
    def test_starts_at_section_marker(self):
        # 表紙（マーカー前）は付番しない。#SECTION# を 1 として 1 階層で連番。
        self.assertEqual(
            _run(("slide", ""), ("slide", "#SECTION#"), ("slide", ""), ("slide", "")),
            [(2, "1) T2"), (3, "2) T3"), (4, "3) T4")],
        )

    def test_no_marker_no_numbering(self):
        self.assertEqual(_titles(("slide", ""), ("slide", "")), [])

    def test_chapter_and_subsection_ignored(self):
        self.assertEqual(
            _titles(("slide", "#SECTION#"), ("slide", "#CHAPTER#"), ("slide", "#CHAPT#"),
                    ("slide", "#SUBSECTION#"), ("chapter", "5"), ("subsection", "3"), ("slide", "")),
            ["1) T1", "2) T2", "3) T3", "4) T4", "5) T5"],
        )

    def test_chapter_marker_before_start_not_numbered(self):
        self.assertEqual(_titles(("slide", "#CHAPTER#"), ("slide", "#SECTION#")), ["1) T2"])

    def test_second_section_marker_restarts(self):
        self.assertEqual(
            _titles(("slide", "#SECTION#"), ("slide", ""), ("slide", "#SECTION#"), ("slide", "")),
            ["1) T1", "2) T2", "1) T3", "2) T4"],
        )

    def test_stay_and_nonumbering(self):
        self.assertEqual(
            _titles(("slide", "#SECTION#"), ("slide", "#STAY#"), ("slide", "#NONUMBERING#"), ("slide", "")),
            ["1) T1", "1) T2", "3) T4"],
        )

    def test_freeze(self):
        self.assertEqual(
            _titles(("slide", "#SECTION#"), ("beginstay", ""), ("slide", ""), ("endstay", ""), ("slide", "")),
            ["1) T1", "1) T2", "2) T3"],
        )

    def test_section_operation_starts_counting(self):
        # chapter_section と同じく - section: N はカウンタを N にし、次のスライドが N+1
        self.assertEqual(
            _titles(("slide", ""), ("section", "0"), ("slide", ""), ("slide", ""), ("section", "10"), ("slide", "")),
            ["1) T2", "2) T3", "11) T4"],
        )

    def test_item_section_key(self):
        self.assertEqual(
            _titles(("slide", ""), ("slide", "", {"section": "1"}), ("slide", "#SECTION#", {"section": "+"}),
                    ("slide", "", {"chapter": "+"})),
            ["1) T2", "2) T3", "3) T4"],
        )

    def test_item_flags(self):
        self.assertEqual(
            _titles(("slide", "#SECTION#"), ("slide", "", {"stay": True}), ("slide", "", {"nonumbering": True}),
                    ("slide", "")),
            ["1) T1", "1) T2", "3) T4"],
        )

    def test_separator(self):
        cfg = {"indexer": {"pptxnumbering": "section", "separator": ". "}}
        self.assertEqual(_titles(("slide", "#SECTION#"), config=cfg), ["1. T1"])

    def test_custom_section_marker(self):
        cfg = {"indexer": {"pptxnumbering": "section", "section_marker": "#S#"}}
        self.assertEqual(_titles(("slide", "#SECTION#"), ("slide", "#S#"), config=cfg), ["1) T2"])


class TestDispatchAndConfig(unittest.TestCase):
    def test_dispatch(self):
        ops, texts = _ops([("slide", "#CHAPTER#"), ("slide", "#SECTION#")])
        self.assertEqual([t for _n, t in compute_numbered_titles(ops, texts, _CFG)], ["1) T2"])
        cs = {"indexer": {"pptxnumbering": "chapter_section"}}
        self.assertEqual([t for _n, t in compute_numbered_titles(ops, texts, cs)], ["1) T1", "1.1) T2"])

    def test_mode(self):
        self.assertEqual(pptxnumbering_mode(None), "no")
        self.assertEqual(pptxnumbering_mode({"indexer": {"pptxnumbering": False}}), "no")
        self.assertEqual(pptxnumbering_mode({"indexer": {"pptxnumbering": "chapt_section"}}), "chapter_section")
        self.assertEqual(pptxnumbering_mode(_CFG), "section")

    def test_config_accepts_section(self):
        validate_config({"output": {"pptxfilename": "o.pptx"}, "indexer": {"pptxnumbering": "section"},
                         "procedure": []})
        with self.assertRaises(ConfigError):
            validate_config({"output": {"pptxfilename": "o.pptx"}, "indexer": {"pptxnumbering": "sections"},
                             "procedure": []})

    def test_validate_warns_chapter_key(self):
        base = {"output": {"pptxfilename": "o.pptx"}, "indexer": {"pptxnumbering": "section"}}
        w = validate_recipe({**base, "procedure": [
            {"operation": "insertpptx", "pptxfilename": "a.pptx", "chapter": "+", "section": "1"}]})
        self.assertTrue(any("section では無視されます" in m and "chapter" in m for m in w))
        w = validate_recipe({**base, "procedure": [
            {"operation": "insertpptx", "pptxfilename": "a.pptx", "section": "1", "stay": False}]})
        self.assertFalse([m for m in w if "procedure[0]" in m])


if __name__ == "__main__":
    unittest.main()
