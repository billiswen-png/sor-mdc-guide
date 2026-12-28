"""合成部位、逐筆核帳、行情管線與用量限制。所有檔案都在隔離的家目錄。"""

import ast
from contextlib import nullcontext, redirect_stdout
import csv
from dataclasses import replace
from decimal import Decimal
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.fixtures import demo
from bars.model import Bar, iso
from bars.output import export
from bars.store import database
from live.common import Problem
from live import usage
from paper import __main__ as cli
from paper import strategy
from tests.fixtures.research import example
from paper.data import select, dataset, check_product
from paper.engine import Model, Portfolio
from paper.report import render
from tests.fixtures.research import sample
from paper.stream import Forward, simulate

T = demo.BEGIN


def bar(i, price, volume=4, state="CLOSED"):
    return Bar(T + i * 60, price, price, price, price, volume, state)


def portfolio(mode="backtest", **kw):
    return Portfolio(Model(fast=1, slow=2, **kw), "SIM.01", mode)


class Simulation(unittest.TestCase):
    def test_targets(self):
        self.assertEqual([strategy.target(seq, 1, 2) for seq in ((9,), (9, 10), (10, 10), (10, 9))],
                         [None, 1, 0, -1])
        for kwargs in (dict(fast=5), dict(slow=61), dict(fee=-1), dict(slippage=-1),
                       dict(capital=0), dict(tax_rate=Decimal("NaN"))):
            with self.assertRaises(Problem):
                Model(**kwargs)

    def test_uses_next_open_not_same_close(self):
        rows = [bar(0, 100), bar(1, 102), replace(bar(2, 110), close=108, low=108)]
        p = simulate(portfolio(), rows)
        self.assertEqual((p.fills[0]["signal"], p.fills[0]["minute"]), (iso(T + 60), iso(T + 120)))
        self.assertEqual(p.fills[0]["price"], 111)
        s = p.summary()
        self.assertEqual((s["net"], s["floating"], s["realized_net"], s["trades"]), (-170, -150, 0, 0))
        self.assertIsNone(s["profit_factor"])
        self.assertIsNone(s["win_rate_pct"])
        self.assertEqual(s["max_drawdown"], 170)

    def test_trade_costs_and_reversal(self):
        p = portfolio(product="TX", fee=30, tax_rate=Decimal("0.00002"))
        simulate(p, [bar(i, x) for i, x in enumerate((19990, 19995, 20000, 19999, 20010))])
        s = p.summary()
        self.assertEqual([f["price"] for f in p.fills], [20001, 20009, 20009])
        self.assertEqual([f["action"] for f in p.fills], ["ENTER", "EXIT", "ENTER"])
        self.assertEqual((s["gross"], s["fees"], s["taxes"], s["slippage_cost"]), (1600, 90, 240, 600))
        self.assertEqual((s["realized_net"], s["floating"], s["net"], s["win_rate_pct"]), (1380, -200, 1070, 100))
        self.assertEqual((s["position"], s["pending"]), (-1, True))
        self.assertEqual(Model(product="MTX", tax_rate=Decimal("0.00002")).tax(20500), 21)

    def test_short_exit_and_long_only(self):
        rows = [bar(i, x) for i, x in enumerate((109, 108, 107, 107, 101))]
        p = simulate(portfolio(), rows)
        self.assertEqual([f["price"] for f in p.fills], [106, 102])
        self.assertEqual(p.summary()["net"], 160)
        # 賣出時只有一次手續費 20 與滑價 50，買回時權益已創新高。
        self.assertEqual(p.summary()["max_drawdown"], 70)
        self.assertFalse(simulate(portfolio(long_only=True), rows).fills)

    def test_next_close_consistency(self):
        for mode, net, first in (("backtest", -1880, 10), ("replay", -1930, -90)):
            p = simulate(Portfolio(Model(), demo.SYMBOL, mode), example())
            s = p.summary()
            self.assertEqual((p.seen, p.skipped, s["trades"], s["fills"]), (60, 1, 9, 19))
            self.assertEqual((s["net"], p.trades[0]["net"]), (net, first))
            self.assertEqual(s["equity"], s["capital"] + s["gross"] + s["floating"] - s["fees"] - s["taxes"])
            self.assertEqual(s["net"], s["realized_net"] + s["floating"] - 20)
        self.assertIn("998,120", sample())
        self.assertIn('href="mark.svg"', sample())
        self.assertNotIn('href=', render(p))
        self.assertIn("下一根正式收盤價", render(p))
        self.assertTrue(all(f["event"] == "NEXT_CLOSE" for f in p.fills))
        self.assertNotIn("人工安排更新", render(p))

    def test_input_quality_and_range(self):
        a, b, c = [bar(i, 100) for i in range(3)]
        for rows in ([a, c], [a, a], [b, a], [a, replace(b, state="CONFLICT")],
                     [a, replace(b, state="STALE"), c], [a, replace(b, volume=0)],
                     [a, replace(b, high=float("nan"))], [a, replace(b, close=102)]):
            with self.assertRaises(Problem):
                select(rows)
        self.assertEqual(select([a, b, c], "2026-01-05 09:01", "2026-01-05 09:03"), ([b, c], 0))
        with self.assertRaises(Problem):
            select([a, b, c], "2026-01-05 09:01", "2026-01-05 09:04")
        with self.assertRaises(Problem):
            simulate(portfolio(), [a, b])
        with self.assertRaises(Problem):
            check_product("mdc", "MXF.TEST", "TX")

    def test_no_future_prices_in_signals(self):
        rows = example()
        m = Model()
        p = simulate(Portfolio(m, demo.SYMBOL, "backtest"), rows[:30])
        q = simulate(Portfolio(m, demo.SYMBOL, "backtest"), rows)
        self.assertEqual([s["target"] for s in p.signals], [s["target"] for s in q.signals[:len(p.signals)]])
        self.assertEqual(p.fills, q.fills[:len(p.fills)])

    def test_no_order_interface(self):
        for path in (Path(__file__).resolve().parents[1] / "paper").glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom):
                    self.assertNotIn(node.module, {"live.sor", "live.worker", "live.records", "maclab.worker"})
                if isinstance(node, ast.Attribute):
                    self.assertFalse(node.attr.lower().startswith(("csor", "mdca_", "place_order", "send_order")))


class Callbacks(unittest.TestCase):
    def setUp(self):
        self.p = portfolio("live")
        self.feed = Forward(self.p)
        self.enterContext(redirect_stdout(StringIO()))
        self.feed(None, [(bar(0, 100), 0x14, "WRITE")], T + 61)
        self.next = bar(2, 104, 1, "OPEN")

    def test_later_callback_and_higher_volume_only(self):
        self.feed(None, [(bar(1, 103), 0x14, "WRITE"), (self.next, 0x11, "WRITE"),
                         (replace(self.next, volume=2), 0x12, "WRITE")], T + 121)
        for vol, flags, action in [(2, 0x12, "WRITE"), (3, 0x12, "REPEAT"), (4, 0x21, "WRITE")]:
            self.feed(None, [(replace(self.next, volume=vol), flags, action)], T + 124)
        self.assertFalse(self.p.fills)
        event = (bar(2, 108, 6, "OPEN"), 0x12, "WRITE")
        self.feed(None, [event, event], T + 125)
        self.feed(None, [event], T + 126)
        self.assertEqual([f["price"] for f in self.p.fills], [109])
        self.assertEqual((self.p.fills[0]["volume_before"], self.p.fills[0]["volume_now"]), (2, 6))

    def test_no_chase_and_no_history_execution(self):
        self.feed(None, [(bar(1, 103), 0x14, "WRITE")], T + 120)
        self.feed(None, [(self.next, 0x12, "WRITE")], T + 121)
        self.feed(None, [(bar(2, 104), 0x14, "WRITE")], T + 182)
        self.feed(None, [(bar(3, 111), 0x25, "WRITE")], T + 241)
        self.assertEqual(self.p.summary()["expired"], 1)
        self.assertFalse(self.p.fills)

    def test_late_gap_or_conflicting_close(self):
        for changes, when in [([], 131), ([(bar(1, 101), 0x14, "CONFLICT")], 121),
                              ([(bar(2, 104), 0x14, "WRITE")], 181),
                              ([(bar(1, 103), 0x14, "WRITE")], 140)]:
            with self.assertRaises(Problem):
                self.feed(None, changes, T + when)


class Pipeline(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=home))
        self.output = self.enterContext(redirect_stdout(StringIO()))
        self.src, self.dst = home / "行情", home / "報告"
        self.live = ["live", "--product", "TX", "--data", str(self.src), "--out", str(self.dst)]

    def seed(self):
        with database(self.src, "mdc", demo.SYMBOL) as book:
            book.start("history", T, T + 59 * 60)
            book.put(demo.batches()[0][2], T + 3600)
            book.finish("HISTORY")

    def read(self):
        return json.loads(next(self.dst.glob("*/summary.json")).read_text(encoding="utf-8"))

    def test_csv_db_and_new_reports(self):
        with database(self.src, "mdc", demo.SYMBOL) as book:
            list(demo.simulate(book))
            export(book)
        other = self.src / "bars-1m.csv"
        with patch("bars.__main__.connected") as connect, patch("live.usage.record") as record:
            for path in (self.src, other):
                self.assertEqual(cli.run(cli.options(["backtest", "--data", str(path), "--product", "MTX", "--tax-rate", "0",
                                                      "--out", str(self.dst)])), 0)
            connect.assert_not_called()
            record.assert_not_called()
        results = list(self.dst.glob("*/summary.json"))
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].read_bytes(), results[1].read_bytes())
        self.assertEqual(self.read()["net"], -1880)
        with next(self.dst.glob("*/fills.csv")).open(encoding="utf-8-sig", newline="") as f:
            self.assertEqual(len(list(csv.DictReader(f))), 19)
        with self.assertRaises(Problem):
            dataset(self.src / "bars-5m.csv", "DEMO")
        with self.assertRaises(Problem):
            dataset(other, "TX", live=True)

    def test_real_process_fake_feed_warms_then_fills(self):
        self.seed()
        runner = str(Path(__file__).with_name("replay_bars.py").resolve())
        cmd = [sys.executable, "-I", "-B", "-u", "-X", "utf8", runner, "follow", usage.today() + "/3"]
        with (patch("bars.link.launch", return_value=nullcontext((cmd, {}))) as launch,
              patch("bars.link.credentials", return_value=(b"demo.invalid:1", b"synthetic", b"example")),
              patch("bars.__main__.time.time", return_value=T + 3602)):
            self.assertEqual(cli.run(cli.options(self.live + ["--sdk", "fake", "--seconds", "5"])), 0)
        self.assertEqual(launch.call_args.args[0].mode, "follow")
        s = self.read()
        self.assertEqual((s["warmup"], s["bars"], s["signals"], s["fills"]), (4, 1, 1, 1))
        with next(self.dst.glob("*/fills.csv")).open(encoding="utf-8-sig", newline="") as f:
            row = next(csv.DictReader(f))
            self.assertEqual((row["event"], row["volume_before"], row["volume_now"]), ("UPDATE", "2", "3"))
        self.assertIn("已要求解除歷史訂閱", self.output.getvalue())
        self.assertNotIn("synthetic", next(self.dst.glob("*/report.html")).read_text(encoding="utf-8"))

    def test_partial_saved_on_error(self):
        self.seed()

        def interrupted(opts, observer):
            observer(None, [(bar(0, 100), 0x14, "WRITE")], T + 60)
            raise Problem("中斷")

        with patch("bars.__main__.run", side_effect=interrupted), self.assertRaises(Problem):
            cli.run(cli.options(self.live + ["--sdk", "fake"]))
        self.assertEqual(self.read()["status"], "PARTIAL")

    def test_cap_stops_both_platforms_before_launch(self):
        self.seed()
        usage.record(998)
        with (patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True),
              patch("live.sdk.verified_files", return_value={}), patch("live.sdk.require_windows"),
              patch("maclab.sdk.load_mdc"), patch("maclab.container.engine"),
              patch("maclab.container.session") as session, patch("bars.link.subprocess.Popen") as spawn):
            for sdk in (["--sdk", "fake"], ["--mdc-sdk", "fake", "--context", "fake"]):
                with self.assertRaisesRegex(Problem, "1,000"):
                    cli.run(cli.options(self.live + sdk))
            session.assert_not_called()
            spawn.assert_not_called()
        self.assertEqual(usage.record(0)[1], 998)
