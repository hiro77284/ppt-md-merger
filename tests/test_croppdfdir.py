"""source.croppdfdir（cropsrc.pdf 省略時のスライド PDF 出力先）のテスト。

実行: python -m unittest tests.test_croppdfdir
"""

import argparse
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from md_merge._cropsrc import auto_cropsrc_pdf_path, cropsrc_pdf_paths  # noqa: E402
from md_merge._output import EXIT_OK  # noqa: E402
from md_merge._source_keys import SourceKeyError, normalize_source_keys, source_key_errors  # noqa: E402
from md_merge.merge._recipe import load_yaml  # noqa: E402
from md_merge.ppt_to_pdf import check_pdf_collision  # noqa: E402


def _write(root: Path, source_extra: str = "", pdf: str = "", outdir: str = "build") -> Path:
    recipe = root / "doc.yaml"
    recipe.write_text(textwrap.dedent(f"""\
        version: 4
        output:
          outputdir: {outdir}
          targetbasefilename: doc
        source:
        {source_extra}
          cropsrc:
            - pptx: src/slides.pptx
              pdf: {pdf}
            - pptx: src/other.pptx
        procedure:
          - insertmd: a.md
        """), encoding="utf-8")
    return recipe


class TestCroppdfdir(unittest.TestCase):
    def test_croppdfdir_relative_same_name_as_pptx(self):
        with tempfile.TemporaryDirectory() as d:
            recipe = _write(Path(d), "  croppdfdir: build/slidepdf")
            paths = cropsrc_pdf_paths(load_yaml(recipe), recipe, None)
            base = Path(d).resolve() / "build" / "slidepdf"
            self.assertEqual(paths, [base / "slides_slides.pdf", base / "other_slides.pdf"])

    def test_croppdfdir_absolute(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as out:
            recipe = _write(Path(d), f"  croppdfdir: {out}")
            paths = cropsrc_pdf_paths(load_yaml(recipe), recipe, None)
            self.assertEqual(paths[0], Path(out) / "slides_slides.pdf")

    def test_explicit_pdf_wins_over_croppdfdir(self):
        with tempfile.TemporaryDirectory() as d:
            recipe = _write(Path(d), "  croppdfdir: pdfs", pdf="x/explicit.pdf")
            paths = cropsrc_pdf_paths(load_yaml(recipe), recipe, None)
            self.assertEqual(paths[0], Path(d).resolve() / "x" / "explicit.pdf")
            self.assertEqual(paths[1], Path(d).resolve() / "pdfs" / "other_slides.pdf")

    def test_no_croppdfdir_keeps_outputdir_slides_name(self):
        with tempfile.TemporaryDirectory() as d:
            recipe = _write(Path(d))
            paths = cropsrc_pdf_paths(load_yaml(recipe), recipe, None)
            self.assertEqual(paths[0], Path(d).resolve() / "build" / "slides_slides.pdf")

    def test_auto_path_helper(self):
        with tempfile.TemporaryDirectory() as d:
            recipe = Path(d) / "doc.yaml"
            p = auto_cropsrc_pdf_path("src/a.pptx", {"outputdir": "build"}, recipe, None, "pdfs")
            self.assertEqual(p, Path(d).resolve() / "pdfs" / "a_slides.pdf")

    def test_croppdfdir_same_as_outputdir_no_collision(self):
        # _slides が付くので croppdfdir == outputdir・stem == targetbasefilename でも衝突しない
        with tempfile.TemporaryDirectory() as d:
            recipe = Path(d) / "doc.yaml"
            recipe.write_text(textwrap.dedent("""\
                version: 4
                output:
                  outputdir: build
                  targetbasefilename: doc
                source:
                  croppdfdir: build
                  cropsrc:
                    pptx: src/doc.pptx
                procedure:
                  - insertmd: a.md
                """), encoding="utf-8")
            code = check_pdf_collision(argparse.Namespace(input=str(recipe), workdir=None))
            self.assertEqual(code, EXIT_OK)

    def test_non_string_is_error(self):
        recipe = {"source": {"croppdfdir": ["a", "b"], "cropsrc": {"pptx": "a.pptx"}}}
        self.assertTrue(any("croppdfdir" in e for e in source_key_errors(recipe)))
        with self.assertRaises(SourceKeyError):
            normalize_source_keys(recipe)


if __name__ == "__main__":
    unittest.main()
