"""只用合成資料。驗證兩種查詢、跨日邊界、資料品質、重跑與檔案重建。"""

import ast
from contextlib import nullcontext, redirect_stdout
import csv
import ctypes as c
from io import StringIO
from pathlib import Path
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import Mock, patch

from tests.fixtures import demo
from bars.__main__ import download, options, run, window
from bars.model import Bar, aggregate, decode, minute, iso
from tests.fixtures.native import replay
from bars.native import History, request, stamp
from bars.store import database
from live.common import Problem
from live.usage import Allowance, today
from maclab import abi

T = demo.BEGIN


def wire(at=T, vol=4, status=0x25, close=101):
    return [*stamp(at + 60), 100, 105, 99, close, vol, status]


class Types(unittest.TestCase):
    def setUp(self):
        self.api = Mock()
        self.module = abi.market_api(self.api)
        self.module["allowance"] = Allowance(today()+"/3")

    def test_declarations(self):
        self.assertEqual(replay(self.module), (104, 100))
        self.api.mdca_connection_start.assert_not_called()
        self.api.mdca_history_request.assert_not_called()

    def test_both_modes(self):
        a = request(abi.HistoryRequest, b"SIM.01", T, T + 3600)
        self.assertEqual((a.DataType, a.DockMode, a.DockValue, a.TimeZone, a.Order, a.Top),
                         (4, 0, 1, 0, 0, 0))
        self.assertEqual((a.Realtime, a.StartTime, a.EndTime), (0, 90000000, 100000001))
        b = request(abi.HistoryRequest, b"SIM.01", T, None)
        self.assertEqual((b.Realtime, b.EndDate, b.EndTime), (1, 0, 0))

    def test_ignore_stale_and_reject_wrong_type(self):
        m = History(self.module, b"TXF")
        m.symbol, m.handle = b"SIM.01", 5
        m.active = request(m.argument, m.symbol, T, None)
        wrong = request(m.argument, m.symbol, T, None)
        wrong.RequestId += 1
        result = m.reply(Count=1, RespDataType=1)
        m.listener.history_response(5, c.byref(wrong), c.byref(result))
        m.listener.history_response(7, c.byref(m.active), c.byref(result))
        m.check()
        self.assertTrue(m.events.empty())
        m.listener.history_response(5, c.byref(m.active), c.byref(result))
        with self.assertRaises(Problem):
            m.check()

    def test_realtime_unsubscribes_even_on_consumer_error(self):
        m = History(self.module, b"TXF")
        m.handle = 5
        self.api.mdca_history_request.return_value = 0
        self.api.mdca_history_unsubscribe.return_value = 0
        m.events.put(("bars", [wire()]))
        def consumer(event, payload):
            if event == "rows":
                raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            m.stream(b"SIM.01", T, None, 10, consumer, Event())
        self.api.mdca_history_unsubscribe.assert_called_once_with(5, 101)
        self.assertIsNone(m.active)

    def test_rejection_never_subscribes(self):
        m = History(self.module, b"TXF")
        self.api.mdca_history_request.return_value = -4
        with self.assertRaises(Problem):
            m.stream(b"SIM.01", T, None, 5, Mock(), Event())
        self.api.mdca_history_unsubscribe.assert_not_called()

    def test_no_order_or_sor_calls(self):
        for file in (Path(__file__).resolve().parents[1]/"bars").glob("*.py"):
            for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Attribute):
                    self.assertFalse(node.attr.lower().startswith(("csor", "send_order", "mdca_quotation_")))


class Model(unittest.TestCase):
    def test_midnight(self):
        at = minute("2026-01-05 23:59")
        item = wire(at)
        self.assertEqual(item[:2], [20260106, 0])
        bar = decode(item, at, at + 60, at + 60)
        self.assertEqual(iso(bar.start), "2026-01-05T23:59+08:00")

    def test_clock_and_field_guards(self):
        for index, value in [(0, 20260230), (1, 90500001), (2, 999), (3, float("nan")),
                             (5, 98), (6, -1), (7, 0), (7, 0x34), (7, 0x21)]:
            item = wire()
            item[index] = value
            with self.subTest(index=index, value=value), self.assertRaises(Problem):
                decode(item, T, T + 60, T + 120)
        self.assertIsNone(decode(wire(T - 60), T, T + 60, T + 120))
        for item in [wire(T + 60), wire(T - 120)]:
            with self.assertRaises(Problem):
                decode(item, T, T + 60, T + 120)
        with self.assertRaises(Problem):
            decode(wire(), T, None, T + 10)

    def test_partial_and_closed(self):
        rows = [decode(wire(T + n * 60), T, None, T + 600) for n in range(5)]
        self.assertEqual(list(aggregate(rows, 5)), [Bar(T, 100, 105, 99, 101, 20, "CLOSED", 5)])
        for missing in range(5):
            bar = list(aggregate(rows[:missing] + rows[missing+1:], 5))[0]
            self.assertEqual((bar.state, bar.count, bar.volume), ("PARTIAL", 4, 16))

    def test_resume_limits(self):
        a = options(["follow", "--mdc-sdk", "x"])
        self.assertEqual(window(a, T + 7200, T), (T, None))
        with self.assertRaises(Problem):
            window(a, T + 86580, T)
        b = options(["history", "--sdk", "x", "--from", "2026-01-05 09:00",
                     "--to", "2026-01-05 10:00"])
        self.assertEqual(window(b, T + 3600), (T, T + 3600))
        with self.assertRaises(Problem):
            window(b, T + 1)


class Storage(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "行情 練習"
        self.book = self.enterContext(database(self.root, "mdc", "SIM.01"))
        self.book.start("follow", T, None)

    def test_cumulative_duplicate_stale_and_conflict(self):
        b = self.book
        b.put([wire(vol=3, status=0x21), wire(vol=7, status=0x12),
               wire(vol=7, status=0x12), wire(vol=2, status=0x12)], T + 33)
        self.assertEqual((b.rows()[0].volume, b.duplicates), (7, 1))
        b.put([wire(vol=9, status=0x14), wire(vol=2, status=0x11)], T + 61)
        self.assertEqual((b.rows()[0].volume, b.rows()[0].state), (9, "CLOSED"))
        b.put([wire(vol=10)], T + 61)
        self.assertEqual((b.rows()[0].state, b.conflicts), ("CONFLICT", 1))
        self.assertEqual(list(aggregate(b.rows(), 5))[0].state, "CONFLICT")

    def test_rollback_and_out_of_order(self):
        with self.assertRaises(Problem):
            self.book.put([wire(), wire(vol=-1)], T + 130)
        self.assertEqual(self.book.rows(), [])
        self.book.put([wire(T + 60), wire()], T + 130)
        self.assertEqual([b.start for b in self.book.rows()], [T, T + 60])

    def test_empty_and_source_guard(self):
        self.book.put([wire()], T + 61)
        self.book.put([], T + 61)
        self.assertEqual(len(self.book.rows()), 1)
        for key in [("demo", "SIM.01"), ("mdc", "OTHER")]:
            with self.assertRaises(Problem), database(self.root, *key):
                pass

    def test_demo_and_export(self):
        target = self.root.parent / "示意"
        with redirect_stdout(StringIO()):
            with database(target, "mdc", demo.SYMBOL) as book:
                list(demo.simulate(book))
            for _ in range(2):
                run(options(["export", "--out", str(target)]))
        with (target / "bars-1m.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 61)
        self.assertEqual(rows[-1]["state"], "STALE")
        self.assertEqual(rows[-2]["volume"], "9")
        self.assertEqual(demo.frames()[-1]["series"]["5"][0][1:6], [100, 106, 99, 105, 30])
        self.assertNotIn("__BARS_DATA__", (target / "chart.html").read_text(encoding="utf-8"))

    def test_download_and_abort(self):
        pipe = Mock()
        pipe.read.side_effect = [("rows", [wire(status=0x12)]), KeyboardInterrupt]
        args = options(["follow", "--sdk", "example"])
        with (patch("bars.__main__.time.time", return_value=T + 40), redirect_stdout(StringIO()),
              self.assertRaises(KeyboardInterrupt)):
            download(pipe, self.book, args)
        self.assertEqual(self.book.rows()[0].state, "STALE")
        self.assertEqual(self.book.db.execute("SELECT result FROM requests ORDER BY id DESC").fetchone()[0],
                         "STOPPED")

    def test_inspect_is_read_only(self):
        self.book.start("history", T, T + 180)
        self.book.put([wire(), wire(T + 120)], T + 200)
        self.book.finish("INCOMPLETE")
        path = self.root / "mdc.sqlite3"
        before = path.read_bytes()
        with redirect_stdout(StringIO()) as report:
            self.assertEqual(run(options(["inspect", "--out", str(self.root)])), 0)
        self.assertIn("前五個待查時間 2026-01-05T09:01+08:00", report.getvalue())
        self.assertIn("CLOSED 2", report.getvalue())
        self.assertEqual(before, path.read_bytes())

    def test_history_to_realtime_pipe(self):
        dst = self.root.parent / "test-pipe"
        runner = str(Path(__file__).resolve().with_name("replay_bars.py"))
        fake = (b"demo.invalid:1", b"synthetic", b"example")
        output = StringIO()
        for args in (["history", "--from", "2026-01-05 09:00", "--to", "2026-01-05 09:59"],
                     ["follow", "--seconds", "5"]):
            cmd = [sys.executable, "-I", "-B", "-u", "-X", "utf8", runner, args[0], today()+"/3"]
            with (patch("bars.link.launch", return_value=nullcontext((cmd, {}))),
                  patch("bars.link.credentials", return_value=fake),
                  patch("bars.link.choose", return_value=0),
                  patch("bars.__main__.time.time", return_value=T + 3602), redirect_stdout(output)):
                self.assertEqual(run(options([*args, "--sdk", "fake", "--out", str(dst)])), 0)
        with database(dst, "mdc", "SIM.01") as book:
            self.assertEqual([r[0] for r in book.db.execute("SELECT result FROM requests ORDER BY id")],
                             ["HISTORY", "REALTIME"])
            rows = book.rows()
            self.assertEqual((len(rows), rows[-2].volume, rows[-1].state), (61, 9, "STALE"))
        self.assertIn("已要求解除歷史訂閱", output.getvalue())
        self.assertNotIn("synthetic", output.getvalue())
        self.assertNotIn("synthetic", (dst / "chart.html").read_text(encoding="utf-8"))

    def test_unsafe_target_stops_before_login(self):
        with patch("bars.__main__.connected") as connect:
            for target in (self.root, self.root.parent):
                with self.assertRaises(Problem):
                    run(options(["history", "--sdk", "example", "--symbol", "OTHER", "--out", str(target)]))
            connect.assert_not_called()

    def test_history_missing(self):
        pipe = Mock()
        pipe.read.side_effect = [("rows", [wire()]), ("done", None)]
        args = options(["history", "--sdk", "example", "--minutes", "2"])
        with patch("bars.__main__.time.time", return_value=T + 120), redirect_stdout(StringIO()):
            self.assertEqual(download(pipe, self.book, args), 3)
        self.assertEqual(self.book.missing(), 1)
