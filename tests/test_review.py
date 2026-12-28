"""合成課程的報告、成本及離線可重現性。"""

from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tests.fixtures import review


class Report(unittest.TestCase):
    def test_counts(self):
        full = review.review()
        self.assertEqual(full["closed"], {1: 60, 5: 12, 15: 4})
        self.assertEqual((full["count"], full["pending"], full["coverage"]), (61, 1, "COMPLETE"))
        short = review.review(True)
        self.assertEqual(short["closed"], {1: 59, 5: 11, 15: 3})
        self.assertEqual(short["coverage"], "PARTIAL")
        self.assertEqual(short["missing"], ["2026-01-05T09:03+08:00"])

    def test_fictional_costs(self):
        self.assertEqual([review.net(*values) for _, *values in review.COSTS], [-40, -20, -160, -110])
        self.assertEqual(review.report().split("## 成本")[1], review.report(True).split("## 成本")[1])

    def test_offline_non_overwrite(self):
        with (TemporaryDirectory() as folder, patch("socket.socket") as network,
              patch("live.usage.record") as quota, redirect_stdout(StringIO()), redirect_stderr(StringIO())):
            path = Path(folder) / "模擬案例.md"
            self.assertEqual(review.main(["--omit", "--save", str(path)]), 0)
            with self.assertRaises(SystemExit):
                review.main(["--save", str(path)])
            self.assertEqual(path.read_text(encoding="utf-8"), review.report(True))
            network.assert_not_called()
            quota.assert_not_called()
