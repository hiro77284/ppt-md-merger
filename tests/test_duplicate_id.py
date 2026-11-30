"""FULL_ID の重複警告と image 採番のテスト。

実行: python -m unittest discover -s tests
"""

import unittest
from pathlib import Path

from md_merge._inventory import extract_entries, find_duplicate_full_ids
from md_merge._resolve import resolve_entries

BASE = Path("/tmp")


class DuplicateFullIdTest(unittest.TestCase):
    def test_warns_with_locations(self):
        md = (
            "<!-- source: a.md -->\n{{#id:section:guide:install}}\n## 導入\n\n"
            "<!-- source: b.md -->\n{{#id:section:guide:install}}\n## 導入（写し）\n"
        )
        with self.assertLogs(level="WARNING") as cm:
            entries = extract_entries(md, BASE / "merged.md", BASE)
        self.assertEqual(len(entries), 2)  # 登録自体はこれまでどおり両方
        out = "\n".join(cm.output)
        self.assertIn("Duplicate ID {{#id:section:guide:install}} appears 2 times", out)
        self.assertIn("line 2 (a.md)", out)
        self.assertIn("line 6 (b.md)", out)

    def test_same_local_different_type_is_not_duplicate(self):
        md = "{{#id:chapter:p:x}}\n# 章\n{{#id:section:p:x}}\n## 節\n"
        with self.assertNoLogs(level="WARNING"):
            entries = extract_entries(md, BASE / "merged.md", BASE)
        self.assertEqual(find_duplicate_full_ids(entries), {})

    def test_multiple_markers_on_one_line(self):
        md = "{{#id:section:p:x}} {{#id:section:p:x}}\n## 節\n"
        with self.assertLogs(level="WARNING") as cm:
            extract_entries(md, BASE / "merged.md", BASE)
        self.assertIn("appears 2 times", "\n".join(cm.output))


class ImageNumberingTest(unittest.TestCase):
    def test_image_is_numbered_globally(self):
        entries = [
            {"identifier_type": "chapter", "title": "章"},
            {"identifier_type": "image", "title": "図A"},
            {"identifier_type": "chapter", "title": "章2"},
            {"identifier_type": "image", "title": "図B"},
        ]
        resolve_entries(entries, ".", ") ")
        self.assertEqual([e["number"] for e in entries], ["1", "1", "2", "2"])
        self.assertEqual(entries[3]["label"], "2) 図B")

    def test_figure_is_no_longer_numbered(self):
        entries = [{"identifier_type": "figure", "title": "図"}]
        resolve_entries(entries, ".", ") ")
        self.assertEqual(entries[0]["number"], "")


if __name__ == "__main__":
    unittest.main()
