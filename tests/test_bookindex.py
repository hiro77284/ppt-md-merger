"""巻末索引（bookindex。docs/design_book_index.md）のテスト。

実行: python -m unittest tests.test_bookindex
"""

import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

import yaml

from md_merge._bookindex import (
    GROUP_OTHER,
    GROUP_SYMBOL,
    BookIndexError,
    collect,
    expand_printindex,
    group_of,
    iter_marks,
    strip_marks,
    typst_index_block,
    yomi_keys,
    DEFAULTS,
)
from md_merge._procedure import normalize_recipe
from md_merge._render import build_resolved_map, render_content
from md_merge.validate import validate_recipe

_SRC = Path(__file__).resolve().parents[1] / "src"
_FILTER = _SRC / "md_merge" / "filters" / "bookindex.lua"


def _run(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONPATH=str(_SRC))
    return subprocess.run(
        [sys.executable, "-m", "md_merge", *args],
        cwd=cwd, env=env, capture_output=True, text=True,
        encoding="utf-8", stdin=subprocess.DEVNULL,
    )


def _keys(result: dict) -> list[str]:
    return [t["key"] for t in result["terms"]]


class TestMarks(unittest.TestCase):
    def test_span_and_leaf_forms(self):
        line = "[構文木]{.index}と[ASTの]{.index key=構文木 yomi=こうぶんぎ}、{{idx:字句解析:じくかいせき}}{{idx:API}}"
        self.assertEqual(list(iter_marks(line)), [
            ("構文木", None), ("構文木", "こうぶんぎ"), ("字句解析", "じくかいせき"), ("API", None),
        ])

    def test_other_spans_and_inline_code_are_ignored(self):
        self.assertEqual(list(iter_marks("[語]{.term} `[x]{.index}` `{{idx:y}}`")), [])

    def test_combined_classes_and_quoted_key(self):
        line = '[語]{.term .index} [b]{.index key="Abstract  Syntax Tree"}'
        self.assertEqual(list(iter_marks(line)), [("語", None), ("Abstract Syntax Tree", None)])

    def test_emphasis_in_span_is_stripped_from_key(self):
        self.assertEqual(list(iter_marks("[**強調**語]{.index}")), [("強調語", None)])

    def test_strip_marks(self):
        self.assertEqual(strip_marks("[構文木]{.index}の作り方{{idx:木:き}}"), "構文木の作り方")
        self.assertEqual(strip_marks("[語]{.term .index}"), "[語]{.term}")
        self.assertEqual(strip_marks("[語]{.term}"), "[語]{.term}")


class TestSort(unittest.TestCase):
    def test_yomi_keys_normalize(self):
        self.assertEqual(yomi_keys("ゲーム"), ("けむ", "げむ"))
        self.assertEqual(yomi_keys("きゃっしゅ"), ("きやつしゆ", "きやつしゆ"))
        self.assertEqual(yomi_keys("パス")[0], "はす")

    def test_groups(self):
        self.assertEqual(group_of("AST", None), "A")
        self.assertEqual(group_of("api", None), "A")
        self.assertEqual(group_of("構文木", "こうぶんぎ"), "か")
        self.assertEqual(group_of("ゲーム", None), "か")
        self.assertEqual(group_of("1次元", "いちじげん"), "あ")
        self.assertEqual(group_of("#include", None), GROUP_SYMBOL)
        self.assertEqual(group_of("2進数", None), GROUP_OTHER)
        self.assertEqual(group_of("100", None), GROUP_SYMBOL)
        self.assertEqual(group_of("漢字", None), GROUP_OTHER)

    def test_order_symbols_alpha_kana_other(self):
        md = "[漢字]{.index} [わ]{.index} [b]{.index} [A]{.index} [あ]{.index} [#x]{.index} [ばし]{.index} [はし]{.index} [ぱし]{.index}"
        self.assertEqual(_keys(collect(md)), ["#x", "A", "b", "あ", "はし", "ばし", "ぱし", "わ", "漢字"])

    def test_long_vowel_ignored(self):
        self.assertEqual(yomi_keys("ケース")[0], yomi_keys("けす")[0])


class TestCollect(unittest.TestCase):
    MD = textwrap.dedent("""\
        <!-- source: ch1.md -->
        [前置き]{.index}
        {{#id:chapter:doc:intro}}
        # 序論
        [構文木]{.index}と[構文木]{.index}
        {{#id:image:doc:fig1}}
        [構文木]{.index}
        {{#id:section:doc:tree}}
        ## 節
        ```
        [構文木]{.index}
        ```
        {{idx:構文木}}
        <!-- source: ch2.md -->
        {{#id:chapter:doc:apply}}
        # 応用
        [構文木]{.index yomi=こうぶんぎ}
        {{printindex}}
        """)

    def test_occurrences_by_id_block(self):
        r = collect(self.MD, {"構文木": "こうぶんぎ", "前置き": "まえおき"})
        self.assertTrue(r["printindex"])
        terms = {t["key"]: t for t in r["terms"]}
        self.assertEqual(terms["前置き"]["occurrences"], [{"id": None, "source": "ch1.md", "count": 1}])
        self.assertEqual(terms["構文木"]["occurrences"], [
            # image の id はブロックを区切らない
            {"id": "chapter:doc:intro", "source": "ch1.md", "count": 3},
            # コードフェンス内は数えない
            {"id": "section:doc:tree", "source": "ch1.md", "count": 1},
            {"id": "chapter:doc:apply", "source": "ch2.md", "count": 1},
        ])
        self.assertEqual(terms["構文木"]["yomi"], "こうぶんぎ")
        self.assertEqual(terms["構文木"]["group"], "か")

    def test_missing_yomi_warns_or_errors(self):
        with self.assertLogs(level="WARNING") as cm:
            r = collect("[構文木]{.index}")
        self.assertIn("構文木", "\n".join(cm.output))
        self.assertEqual(r["terms"][0]["group"], GROUP_OTHER)
        with self.assertRaises(BookIndexError):
            collect("[構文木]{.index}", missing_yomi="error")

    def test_conflicting_yomi_warns_and_uses_first(self):
        with self.assertLogs(level="WARNING") as cm:
            r = collect("[木]{.index yomi=き}\n[木]{.index yomi=もく}")
        self.assertIn("食い違う", "\n".join(cm.output))
        self.assertEqual(r["terms"][0]["yomi"], "き")

    def test_inline_yomi_overrides_dictionary(self):
        r = collect("[木]{.index yomi=もく}", {"木": "き"})
        self.assertEqual(r["terms"][0]["yomi"], "もく")


class TestPrintindex(unittest.TestCase):
    def test_expand_outside_fences_only(self):
        text = "a\n{{printindex}}\n```\n{{printindex}}\n```\n"
        out, n = expand_printindex(text, "X")
        self.assertEqual(n, 1)
        self.assertEqual(out, "a\nX\n```\n{{printindex}}\n```\n")

    def test_typst_block(self):
        terms = [{"key": 'a"b', "group": "A"}, {"key": "木", "group": "か"}]
        block = typst_index_block(terms, dict(DEFAULTS))
        self.assertIn('(head: "A", keys: ("a\\"b", )),', block)
        self.assertIn('(head: "か", keys: ("木", )),', block)
        self.assertIn("columns: 2,", block)
        no_heads = typst_index_block(terms, {**DEFAULTS, "group-heads": False})
        self.assertIn("(head: none, keys:", no_heads)


class TestRecipe(unittest.TestCase):
    def test_insertindex_procedure(self):
        r = normalize_recipe({"version": 4, "procedure": ["insertindex"]})
        self.assertEqual(r["procedure"], [{"operation": "insertindex"}])
        self.assertEqual([w for w in validate_recipe(r) if "procedure" in w], [])

    def test_validate_bookindex_keys(self):
        ok = validate_recipe({"version": 4, "bookindex": {"terms": "t.yaml", "columns": 3, "html": "sections"},
                              "output": {"bookindexfilename": "x.yaml"}})
        self.assertEqual([w for w in ok if "bookindex" in w], [])
        bad = validate_recipe({"version": 4, "bookindex": {"columns": 0, "html": "x", "nope": 1}})
        text = "\n".join(bad)
        self.assertIn("bookindex.columns", text)
        self.assertIn("bookindex.html", text)
        self.assertIn("'nope'", text)


class TestRenderRefs(unittest.TestCase):
    def test_title_ref_does_not_copy_marks(self):
        md = "{{#id:section:doc:tree}}\n## [構文木]{.index}の作り方\n\n{{title:section:doc:tree}}\n"
        entries = [{"full_id": "section:doc:tree", "identifier_type": "section", "title": "[構文木]{.index}の作り方",
                    "rawtitle": "[構文木]{.index}の作り方", "label": "1) [構文木]{.index}の作り方", "number": "1"}]
        out = render_content(md, build_resolved_map({"entries": entries}))
        self.assertIn("## 1) [構文木]{.index}の作り方", out)
        self.assertIn("\n構文木の作り方\n", out)


@unittest.skipUnless(shutil.which("pandoc"), "pandoc がありません")
class TestLuaFilter(unittest.TestCase):
    def _pandoc(self, md: str, fmt: str) -> str:
        filters = ["-L", str(_FILTER), "-L", str(_FILTER.parent / "semantic-spans.lua")]
        res = subprocess.run(["pandoc", *filters, "-t", fmt], input=md, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(res.returncode, 0, res.stderr)
        return res.stdout

    def test_typst_marks(self):
        out = self._pandoc("[構文木]{.term .index}と{{idx:字句解析:じくかいせき}}、{{idx:Abstract Syntax Tree}}\n", "typst")
        self.assertIn('#metadata("構文木")<sem-index>#semterm[構文木];と', out)
        self.assertIn('#metadata("字句解析")<sem-index>', out)
        self.assertIn('#metadata("Abstract Syntax Tree")<sem-index>', out)
        self.assertNotIn("{{idx", out)

    def test_typst_heading_marks_move_after_heading(self):
        out = self._pandoc("# [構文木]{.index}の話{{idx:木}}\n\n本文\n", "typst")
        head = next(l for l in out.splitlines() if l.startswith("= "))
        self.assertEqual(head, "= 構文木の話")
        self.assertIn('#metadata("構文木")<sem-index>\n#metadata("木")<sem-index>', out)

    def test_html_marks_removed(self):
        out = self._pandoc("[構文木]{.index yomi=こうぶんぎ}と[語]{.term .index}{{idx:x}}\n\n{{printindex}}\n", "html")
        self.assertIn('<p>構文木と<span class="term">語</span></p>', out)
        self.assertNotIn("index", out)
        self.assertNotIn("{{", out)


class TestEndToEnd(unittest.TestCase):
    def _project(self, root: Path) -> Path:
        (root / "ch1.md").write_text(textwrap.dedent("""\
            {{#id:chapter:doc:intro}}
            # 序論

            [構文木]{.term .index}と[AST]{.index}。

            {{#id:section:doc:tree}}
            ## [構文木]{.index}の作り方

            本文。
            """), encoding="utf-8")
        (root / "ch2.md").write_text(textwrap.dedent("""\
            {{#id:chapter:doc:apply}}
            # 応用

            {{pagebreak}}

            [構文木]{.index}の応用。{{idx:字句解析}}
            """), encoding="utf-8")
        (root / "index.md").write_text("{{#id:chapter:BACK:index}} {{nonum}}\n# 索引\n", encoding="utf-8")
        (root / "terms.yaml").write_text("kind: bookindex_terms\nterms:\n  構文木: こうぶんぎ\n  字句解析: じくかいせき\n",
                                         encoding="utf-8")
        recipe = root / "book_recipe.yaml"
        recipe.write_text(textwrap.dedent("""\
            version: 4
            output:
              targetbasefilename: book
              force: true
            indexer:
              pptxnumbering: idresolve
            bookindex:
              terms: terms.yaml
              html: sections
            procedure:
              - insertmd: ch1.md
              - insertmd: ch2.md
              - insertpagebreak
              - insertmd: index.md
              - insertindex
            """), encoding="utf-8")
        return recipe

    def test_collect_writes_yaml(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            recipe = self._project(root)
            for cmd in ("merge", "idcollect", "bookindexcollect"):
                res = _run(cmd, str(recipe), cwd=root)
                self.assertEqual(res.returncode, 0, res.stderr)
            data = yaml.safe_load((root / "book_bookindex.yaml").read_text(encoding="utf-8"))
            self.assertEqual(data["kind"], "bookindex")
            self.assertEqual([t["key"] for t in data["terms"]], ["AST", "構文木", "字句解析"])
            tree = data["terms"][1]
            self.assertEqual([o["id"] for o in tree["occurrences"]],
                             ["chapter:doc:intro", "section:doc:tree", "chapter:doc:apply"])
            self.assertIn("{{printindex}}", (root / "work_book_merged.md").read_text(encoding="utf-8"))

    def test_no_marks_writes_nothing_and_removes_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.md").write_text("# a\n", encoding="utf-8")
            recipe = root / "r_recipe.yaml"
            recipe.write_text("version: 4\noutput:\n  targetbasefilename: r\nprocedure:\n  - insertmd: a.md\n",
                              encoding="utf-8")
            (root / "r_bookindex.yaml").write_text("kind: bookindex\nterms: []\n", encoding="utf-8")
            self.assertEqual(_run("merge", str(recipe), cwd=root).returncode, 0)
            res = _run("bookindexcollect", str(recipe), cwd=root)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertFalse((root / "r_bookindex.yaml").exists())

    @unittest.skipUnless(shutil.which("pandoc"), "pandoc がありません")
    def test_html_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            recipe = self._project(root)
            for cmd in ("merge", "idcollect", "bookindexcollect", "idresolve", "render"):
                res = _run(cmd, str(recipe), cwd=root)
                self.assertEqual(res.returncode, 0, res.stderr)
            res = _run("pandoc", str(recipe), "--html", cwd=root)
            self.assertEqual(res.returncode, 0, res.stderr)
            html = (root / "book.html").read_text(encoding="utf-8")
            self.assertIn("<li>構文木 — 1, 1.1, 2</li>", html)
            self.assertNotIn("{{idx", html)
            self.assertNotIn("{{printindex", html)
            self.assertNotIn("{.index", html)

    @unittest.skipUnless(shutil.which("pandoc") and shutil.which("typst"), "pandoc / typst がありません")
    def test_pdf_index_page(self):
        import pymupdf

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            recipe = self._project(root)
            for cmd in ("merge", "idcollect", "bookindexcollect", "idresolve", "render", "pandoc"):
                res = _run(cmd, str(recipe), cwd=root)
                self.assertEqual(res.returncode, 0, res.stderr)
            doc = pymupdf.open(root / "book.pdf")
            last = doc[-1].get_text()
            self.assertIn("索引", last)
            lines = [" ".join(l.replace(".", " ").split()) for l in last.splitlines()]
            # 目次（1 ページ目）は数えず、本文の 2 ページ目と 4 ページ目
            self.assertIn("構文木 2, 4", lines)
            self.assertIn("AST 2", lines)
            self.assertIn("字句解析 4", lines)
            for page in doc:
                self.assertNotIn("{{", page.get_text())


if __name__ == "__main__":
    unittest.main()
