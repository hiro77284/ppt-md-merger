"""tools/notecom_autopilot.py の --edit（既存記事の更新）まわりの純粋関数のテスト。

playwright / pyperclip / Pillow が無い環境でも読めるよう、ダミーモジュールを差し込んでから読み込む。
ブラウザ操作そのもの（本文の全削除など）は実機での確認が必要。
"""

import importlib.util
import sys
import types
import unittest
from pathlib import Path

_TOOL = Path(__file__).resolve().parents[1] / "tools" / "notecom_autopilot.py"


def _load_tool():
    stubs = {}
    for name in ("PIL", "pyperclip", "playwright", "playwright.sync_api"):
        if name not in sys.modules:
            stubs[name] = types.ModuleType(name)
    if "PIL" in stubs:
        stubs["PIL"].Image = object
    if "playwright.sync_api" in stubs:
        stubs["playwright.sync_api"].sync_playwright = None
    saved = {k: sys.modules.get(k) for k in stubs}
    sys.modules.update(stubs)
    try:
        spec = importlib.util.spec_from_file_location("notecom_autopilot_under_test", _TOOL)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


na = _load_tool()


class ParseNoteKeyTest(unittest.TestCase):
    def test_bare_key(self):
        self.assertEqual(na.parse_note_key("n1234abcd5678"), "n1234abcd5678")
        self.assertEqual(na.parse_note_key("  n1234abcd5678 \n"), "n1234abcd5678")

    def test_article_url(self):
        self.assertEqual(na.parse_note_key("https://note.com/someone/n/n1234abcd5678"), "n1234abcd5678")
        self.assertEqual(na.parse_note_key("https://note.com/someone/n/n1234abcd5678?magazine_key=m1"), "n1234abcd5678")
        self.assertEqual(na.parse_note_key("https://note.com/someone/n/n1234abcd5678#toc"), "n1234abcd5678")

    def test_username_starting_with_n(self):
        # ユーザー名 nakamura123 を記事キーと取り違えない
        self.assertEqual(na.parse_note_key("https://note.com/nakamura123/n/n1234abcd5678"), "n1234abcd5678")

    def test_custom_domain(self):
        self.assertEqual(na.parse_note_key("https://blog.example.jp/n/n1234abcd5678"), "n1234abcd5678")

    def test_editor_url(self):
        self.assertEqual(na.parse_note_key("https://editor.note.com/notes/n1234abcd5678/edit/"), "n1234abcd5678")
        self.assertEqual(na.parse_note_key("https://note.com/notes/n1234abcd5678/edit"), "n1234abcd5678")

    def test_invalid(self):
        for bad in ("", "https://note.com/someone", "https://note.com/someone/n/", "1234abcd", "nabc"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                na.parse_note_key(bad)

    def test_edit_url(self):
        self.assertEqual(na.note_edit_url("n1234abcd5678"), "https://editor.note.com/notes/n1234abcd5678/edit/")


class ArgParserTest(unittest.TestCase):
    def test_edit_option_default_none(self):
        args = na.build_arg_parser().parse_args(["a.yaml"])
        self.assertIsNone(args.edit)

    def test_edit_option(self):
        args = na.build_arg_parser().parse_args(["a.yaml", "--edit", "n1234abcd5678"])
        self.assertEqual(args.edit, "n1234abcd5678")


if __name__ == "__main__":
    unittest.main()
