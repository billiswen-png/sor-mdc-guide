"""在隔離的家目錄測試每日上限，沒有任何網路連線或授權檔案。"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from bars.native import History
from bars.link import launch
from live import __main__ as live_cli
from live import usage
from live.common import Problem
from maclab import abi, container


class DailyUsage(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.day = self.enterContext(patch.object(usage, "today", return_value="2026-01-01"))
        self.enterContext(redirect_stdout(StringIO()))

    def test_plan_sizes(self):
        self.assertEqual(usage.LIMIT, 1000)
        for mode, expected in [("mdc", 4), ("sor", 3), ("both", 7), ("history", 3), ("follow", 3)]:
            self.assertEqual(usage.planned(mode), expected)
        for mode in ("mdc", "sor", "both"):
            self.assertEqual(usage.planned(mode, login_only=True), 2 if mode == "both" else 1)
        self.assertEqual(usage.planned("both", "QINV"), 6)
        self.assertEqual(usage.planned("sor", "QBal"), 2)
        with self.assertRaises(Problem):
            usage.planned("unknown")

    def test_offline(self):
        for mode in ("check", "probe", "prepare", "doctor"):
            self.assertEqual(usage.reserve(mode), "-")
        self.assertFalse(list(self.home.iterdir()))
        with self.assertRaises(Problem):
            usage.Allowance("-").take()

    def test_exact_cap_across_modes(self):
        with (patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True)):
            usage.record(990)
            self.assertEqual(usage.reserve("both"), "2026-01-01/7")
            with self.assertRaises(Problem):
                usage.reserve("mdc")
            self.assertEqual(usage.record(0)[1], 997)
            usage.reserve("follow")
            with self.assertRaises(Problem):
                usage.reserve("sor", login_only=True)
        self.assertEqual(usage.record(0)[1], 1000)

    def test_parallel_launch(self):
        usage.record(994)
        def book(_):
            try:
                usage.record(3)
                return True
            except Problem:
                return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(book, range(16))), 2)
        self.assertEqual(usage.record(0)[1], 1000)

    def test_day_rollover_and_shared_grant(self):
        mdc, sor = {}, {}
        usage.record(1000)
        usage.assign("2026-01-01/2", mdc, sor)
        mdc["allowance"].take()
        sor["allowance"].take()
        with self.assertRaises(Problem):
            mdc["allowance"].take()
        permit = usage.Allowance("2026-01-01/3")
        self.day.return_value = "2026-01-02"
        with self.assertRaises(Problem):
            permit.take()
        self.assertEqual(usage.record(0)[1], 0)
        self.day.return_value = "2026-01-01"
        self.assertEqual(usage.record(0)[1], 1000)

    def test_failed_counter_blocks(self):
        (self.home / ".sor-mdc-guide").write_text("unavailable", encoding="utf-8")
        with self.assertRaises(Problem):
            usage.record(1)

    def test_extra_messages_can_only_increase(self):
        self.assertEqual(usage.main(["--add-external", "200"]), 0)
        self.assertEqual(usage.main(["--add-external", "-1"]), 2)
        self.assertEqual(usage.record(0)[1], 200)
        self.assertEqual(usage.main(["--add-external", "950"]), 0)
        self.assertEqual(usage.record(0)[1], 1000)

    def test_absent_permit_stops_before_api(self):
        api = Mock()
        market = History(abi.market_api(api), b"TXF")
        with self.assertRaises(Problem):
            market.catalog_for((b"demo.invalid", b"demo", b"demo"))
        api.mdca_connection_start.assert_not_called()

    def test_all_launchers_stop_before_network(self):
        usage.record(999)
        for stream in ("sys.stdin.isatty", "sys.stdout.isatty"):
            self.enterContext(patch(stream, return_value=True))
        args = SimpleNamespace(mode="both", sdk=Path("test"), mdc_sdk=None,
                               task="both", root="TXF", seconds=30, context="test",
                               login_only=False, show_values=False, gap=3)
        with (patch.object(live_cli, "options", return_value=args),
              patch.object(live_cli, "verified_files", return_value={}),
              patch.object(live_cli, "require_windows"),
              patch("subprocess.run") as spawn):
            self.assertEqual(live_cli.main(), 2)
            spawn.assert_not_called()
        with (patch.object(container, "engine", return_value=["test"]),
              patch.object(container, "packet", return_value=b""),
              patch.object(container, "session") as start):
            with self.assertRaises(Problem):
                container.run(args, {})
            args.mode = "history"
            with (patch("live.sdk.verified_files", return_value={}),
                  patch("live.sdk.require_windows"), self.assertRaises(Problem), launch(args)):
                self.fail("Windows 不得啟動歷史查詢")
            args.sdk, args.mdc_sdk, args.mode = None, Path("test"), "follow"
            with (patch("maclab.sdk.load_mdc", return_value={}),
                  self.assertRaises(Problem), launch(args)):
                self.fail("Mac 不得啟動即時歷史")
            start.assert_not_called()
        self.assertEqual(usage.record(0)[1], 999)
