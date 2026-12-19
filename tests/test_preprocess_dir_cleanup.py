"""--preprocess の出力先 (output.preprocessdir) と後片付け (--keep-preprocessed) のテスト。

実行: python -m unittest discover -s tests
"""

import argparse
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from md_merge import _pipeline
from md_merge import _preprocess as pp
from md_merge._output import EXIT_FAILURE, EXIT_OK


class TestPreprocessDir(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.yaml = self.tmp / "r.yaml"

    def test_default_is_outputdir(self):
        recipe = {"output": {"outputdir": "build"}}
        self.assertEqual(pp.preprocess_dir(recipe, self.yaml, None), (self.tmp / "build").resolve())

    def test_no_outputdir_is_recipe_dir(self):
        self.assertEqual(pp.preprocess_dir({}, self.yaml, None), self.tmp)

    def test_relative_preprocessdir_is_base_relative(self):
        recipe = {"output": {"outputdir": "build", "preprocessdir": "work/pre"}}
        self.assertEqual(pp.preprocess_dir(recipe, self.yaml, None), (self.tmp / "work/pre").resolve())

    def test_relative_preprocessdir_uses_workdir(self):
        wd = self.tmp / "wd"
        recipe = {"output": {"preprocessdir": "pre"}}
        self.assertEqual(pp.preprocess_dir(recipe, self.yaml, wd), (wd / "pre").resolve())

    def test_absolute_preprocessdir(self):
        d = self.tmp / "abs"
        recipe = {"output": {"outputdir": "build", "preprocessdir": str(d)}}
        self.assertEqual(pp.preprocess_dir(recipe, self.yaml, None), d)

    def test_validate_accepts_key(self):
        from md_merge.validate import _OUTPUT_KEYS
        self.assertIn("preprocessdir", _OUTPUT_KEYS)


class TestCleanup(unittest.TestCase):
    def _setup(self, **kw):
        tmp = Path(tempfile.mkdtemp())
        pre = tmp / "work" / "pre"
        missing = pp._missing_dirs(pre)  # deepest first: pre, work
        pre.mkdir(parents=True)
        pptx = pre / "deck_preprocessed.pptx"
        log = pre / "deck_preprocessed_merge.log"
        pptx.write_text("x")
        log.write_text("x")
        args = argparse.Namespace(**kw)
        args.cropsrc_pptx_override = {str(tmp / "deck.pptx"): str(pptx)}
        pp._track(args, pp._CLEANUP_FILES_ATTR, [pptx, log])
        pp._track(args, pp._CLEANUP_DIRS_ATTR, missing)
        return tmp, pre, pptx, log, args

    def test_missing_dirs_order(self):
        tmp = Path(tempfile.mkdtemp())
        self.assertEqual(pp._missing_dirs(tmp / "a" / "b"), [tmp / "a" / "b", tmp / "a"])
        self.assertEqual(pp._missing_dirs(tmp), [])

    def test_deleted_even_with_keep_work(self):
        tmp, pre, pptx, log, args = self._setup(keep_work=True)
        pp.cleanup_preprocessed(args)
        self.assertFalse(pptx.exists())
        self.assertFalse(log.exists())
        # 前処理が作った空ディレクトリも消える
        self.assertFalse((tmp / "work").exists())

    def test_keep_preprocessed(self):
        tmp, pre, pptx, log, args = self._setup(keep_preprocessed=True)
        pp.cleanup_preprocessed(args)
        self.assertTrue(pptx.exists())
        self.assertTrue(log.exists())

    def test_nonempty_dir_kept(self):
        tmp, pre, pptx, log, args = self._setup()
        (pre / "other.txt").write_text("x")
        pp.cleanup_preprocessed(args)
        self.assertFalse(pptx.exists())
        self.assertTrue(pre.exists())

    def test_noop_without_preprocess(self):
        pp.cleanup_preprocessed(argparse.Namespace())  # must not raise


class TestPipelineCleanupOnFailure(unittest.TestCase):
    def test_failed_step_still_cleans_up(self):
        tmp = Path(tempfile.mkdtemp())
        yaml_path = tmp / "r.yaml"
        yaml_path.write_text("version: 4\n", encoding="utf-8")
        pptx = tmp / "deck_preprocessed.pptx"

        def fake_preprocess(a):
            pptx.write_text("x")
            a.cropsrc_pptx_override = {str(tmp / "deck.pptx"): str(pptx)}
            return EXIT_OK

        args = argparse.Namespace(
            input=str(yaml_path), log_level="error", preprocess=True, keep_work=True,
            dry_run=False, no_check=True, json=False,
        )
        steps = [("pptpdfexport", lambda a: EXIT_FAILURE)]
        with mock.patch.object(_pipeline, "apply_preprocess", side_effect=fake_preprocess), \
             mock.patch("builtins.print"):
            code = _pipeline.run_pipeline(args, command="ppt_to_pdf", steps=steps, work_file_keys=())
        self.assertEqual(code, EXIT_FAILURE)
        self.assertFalse(pptx.exists())


class TestPptBuildDefersCleanup(unittest.TestCase):
    def test_pptx_step_sets_and_restores_flag(self):
        import md_merge.ppt_build as pb
        seen = {}

        def fake_pptmerge(a):
            seen["deferred"] = getattr(a, "preprocess_cleanup_deferred", False)
            return EXIT_OK

        args = argparse.Namespace(condition_command="ppt_to_pdf", no_check=False)
        with mock.patch.object(pb, "run_pptmerge", side_effect=fake_pptmerge):
            pb.run_pptx_step(args)
        self.assertTrue(seen["deferred"])
        self.assertFalse(args.preprocess_cleanup_deferred)


if __name__ == "__main__":
    unittest.main()
