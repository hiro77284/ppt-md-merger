"""{{alias:名前}} 別名と {{...:@名前}} 参照のテスト。

実行: python -m unittest discover -s tests
"""

import tempfile
import unittest
from pathlib import Path

import yaml
from pptx import Presentation

from md_merge._idref import lookup_ref
from md_merge._inventory import extract_entries
from md_merge._procedure import normalize_recipe
from md_merge._render import build_resolved_map, render_content
from md_merge._resolve import expand_title_label_refs, resolve_entries
from md_merge.pptmerge._merger import _resolve_ref_in_text
from md_merge.pptmerge._slide_titles import postprocess_idresolve
from md_merge.validate._lint import Source, lint

BASE = Path("/tmp")

MD = (
    "{{#id:chapter:doc:intro}}\n# はじめに\n\n"
    "{{#id:section:guide:install}} {{alias:install}}\n## 導入\n\n"
    "詳しくは {{label:@install}}（{{num:@install}} 節、{{title:@install}}）を参照。\n"
)


def _resolve(md: str) -> dict:
    entries = extract_entries(md, BASE / "merged.md", BASE)
    resolve_entries(entries, ".", ") ")
    expand_title_label_refs(entries, ") ")
    return {"entries": entries}


class InventoryAliasTest(unittest.TestCase):
    def test_alias_recorded(self):
        entries = extract_entries(MD, BASE / "merged.md", BASE)
        self.assertNotIn("alias", entries[0])
        self.assertEqual(entries[1]["alias"], "install")

    def test_japanese_alias(self):
        md = "{{#id:section:p:s}} {{alias:導入手順}}\n## 導入\n"
        entries = extract_entries(md, BASE / "merged.md", BASE)
        self.assertEqual(entries[0]["alias"], "導入手順")

    def test_invalid_alias_warned_and_ignored(self):
        md = "{{#id:section:p:s}} {{alias:a b}}\n## 導入\n"
        with self.assertLogs(level="WARNING") as cm:
            entries = extract_entries(md, BASE / "merged.md", BASE)
        self.assertNotIn("alias", entries[0])
        self.assertIn("Invalid {{alias:a b}}", "\n".join(cm.output))

    def test_duplicate_alias_warned(self):
        md = (
            "{{#id:section:p:a}} {{alias:x}}\n## A\n"
            "{{#id:section:p:b}} {{alias:x}}\n## B\n"
        )
        with self.assertLogs(level="WARNING") as cm:
            extract_entries(md, BASE / "merged.md", BASE)
        out = "\n".join(cm.output)
        self.assertIn("Duplicate alias {{alias:x}} appears 2 times", out)
        self.assertIn("section:p:a line 1", out)


class RenderAliasTest(unittest.TestCase):
    def test_refs_and_marker_removed(self):
        data = _resolve(MD)
        out = render_content(MD, build_resolved_map(data))
        self.assertIn("<!-- #id:section:guide:install -->\n", out)
        self.assertNotIn("{{alias:", out)
        self.assertIn("## 1.1) 導入", out)
        self.assertIn("詳しくは 1.1) 導入（1.1 節、導入）を参照。", out)

    def test_unknown_alias_left_with_warning(self):
        data = _resolve(MD)
        with self.assertLogs(level="WARNING") as cm:
            out = render_content("{{label:@nothing}}\n", build_resolved_map(data))
        self.assertEqual(out, "{{label:@nothing}}\n")
        self.assertIn("@nothing", "\n".join(cm.output))

    def test_alias_in_heading_title_ref(self):
        md = MD + "\n{{#id:section:guide:next}}\n## {{num:@install}} の続き\n"
        data = _resolve(md)
        self.assertEqual(data["entries"][2]["title"], "1.1 の続き")

    def test_full_id_ref_still_works(self):
        data = _resolve(MD)
        rmap = build_resolved_map(data)
        self.assertIs(lookup_ref(rmap, "section:guide:install"), lookup_ref(rmap, "@install"))


class PptxNoteAliasTest(unittest.TestCase):
    def test_note_refs(self):
        rmap = build_resolved_map(_resolve(MD))
        self.assertEqual(_resolve_ref_in_text("{{label:@install}} / {{num:@install}}", rmap), "1.1) 導入 / 1.1")

    def test_titlelabel_alias(self):
        data = _resolve(MD)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            resolved = d / "r.yaml"
            resolved.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
            prs = Presentation()
            slide = prs.slides.add_slide(prs.slide_layouts[0])
            slide.shapes.title.text = "元のタイトル"
            slide.notes_slide.notes_text_frame.text = "{{titlelabel:@install}}"
            pptx = d / "a.pptx"
            prs.save(pptx)
            postprocess_idresolve(pptx, resolved, d / "log.txt")
            self.assertEqual(Presentation(pptx).slides[0].shapes.title.text, "1.1) 導入")


class LintAliasTest(unittest.TestCase):
    def _lint(self, text: str):
        recipe = {"version": 4, "procedure": []}
        return lint(recipe, normalize_recipe(recipe), BASE / "r.yaml", None,
                    sources=[Source("a.md", text)])

    def test_alias_without_id(self):
        res = self._lint("{{alias:x}}\n## 見出し\n")
        self.assertTrue(any("同じ行に書かないと効きません" in w for w in res.warnings))

    def test_bad_alias_name(self):
        res = self._lint("{{#id:section:p:s}} {{alias:a:b}}\n## 見出し\n")
        self.assertTrue(any("別名に使えません" in w for w in res.warnings))

    def test_ok(self):
        res = self._lint("{{#id:section:p:s}} {{alias:inst}}\n## 見出し\n")
        self.assertFalse([w for w in res.warnings if "alias" in w])


if __name__ == "__main__":
    unittest.main()
