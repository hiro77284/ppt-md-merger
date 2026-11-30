"""fragment.dirs 省略時の警告のテスト。

- 省略時のフォールバック先がレシピ YAML のディレクトリ（= 慣例の ['.'] と同じ）なら警告しない。
- workdir が YAML のディレクトリと異なり、フォールバック先が変わるときだけ警告する。
- 先頭が '.' でない場合の警告は従来どおり。

実行: python -m unittest discover -s tests
"""

import logging
import tempfile
import unittest
from pathlib import Path

from md_merge.merge._recipe import resolve_input_dirs


class TestFragmentDirsWarning(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.d = Path(self._td.name).resolve()
        self.yaml = self.d / "r.yaml"

    def tearDown(self):
        self._td.cleanup()

    def _warnings(self, recipe, workdir):
        logger = logging.getLogger()
        with self.assertLogs(logger, level="DEBUG") as cm:
            logging.debug("sentinel")
            dirs = resolve_input_dirs(recipe, self.yaml, workdir)
        return dirs, [r.getMessage() for r in cm.records if r.levelno >= logging.WARNING]

    def test_omitted_no_workdir_is_silent(self):
        dirs, warns = self._warnings({}, None)
        self.assertEqual(dirs, [self.d])
        self.assertEqual(warns, [])

    def test_omitted_workdir_same_as_yaml_dir_is_silent(self):
        dirs, warns = self._warnings({}, self.d)
        self.assertEqual(dirs, [self.d])
        self.assertEqual(warns, [])

    def test_omitted_workdir_differs_warns(self):
        wd = self.d / "work"
        wd.mkdir()
        dirs, warns = self._warnings({}, wd)
        self.assertEqual(dirs, [wd])
        self.assertEqual(len(warns), 1)
        self.assertIn("fragment.dirs が指定されていない", warns[0])
        self.assertIn("fragment.dirs: ['.']", warns[0])

    def test_specified_dot_is_silent(self):
        dirs, warns = self._warnings({"fragment": {"dirs": ["."]}}, None)
        self.assertEqual(dirs, [self.d])
        self.assertEqual(warns, [])

    def test_first_not_dot_still_warns(self):
        _, warns = self._warnings({"fragment": {"dirs": ["mds"]}}, None)
        self.assertEqual(len(warns), 1)
        self.assertIn("先頭に '.' がありません", warns[0])


if __name__ == "__main__":
    unittest.main()
