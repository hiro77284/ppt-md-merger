"""組み込み定数 ``__TIMESTAMP__``（処理開始日時のファイル名向け表記）のテスト。

実行: python -m unittest discover -s tests
"""

import logging
import re
import tempfile
import unittest
from pathlib import Path

from md_merge.merge._recipe import _get_yaml_constants, load_yaml, setup_recipe_file_logging


class TestTimestampConstant(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        root = logging.getLogger()
        for h in list(root.handlers):
            if isinstance(h, logging.FileHandler) and Path(h.baseFilename).is_relative_to(self.dir):
                root.removeHandler(h)
                h.close()
        self._tmp.cleanup()

    def test_format_is_filename_safe(self):
        ts = _get_yaml_constants()["__TIMESTAMP__"]
        self.assertRegex(ts, r"^\d{8}_\d{6}$")
        # 同じ実行中の __DATE__ と日付が一致する
        self.assertEqual(ts[:8], _get_yaml_constants()["__DATE__"].replace("-", ""))

    def test_log_filename_gets_start_timestamp(self):
        p = self.dir / "recipe.yaml"
        p.write_text("log:\n  level: debug\n  filename: log___TIMESTAMP__.txt\n", encoding="utf-8")
        recipe = load_yaml(p, normalize=False)
        name = recipe["log"]["filename"]
        self.assertTrue(re.fullmatch(r"log_\d{8}_\d{6}\.txt", name), name)
        setup_recipe_file_logging(recipe, p, None)
        self.assertTrue((self.dir / name).exists())

    def test_same_value_within_process(self):
        p = self.dir / "recipe.yaml"
        p.write_text("a: __TIMESTAMP__\n", encoding="utf-8")
        self.assertEqual(load_yaml(p, normalize=False)["a"], load_yaml(p, normalize=False)["a"])


if __name__ == "__main__":
    unittest.main()
