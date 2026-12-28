"""第 20 至 23 課。合成行情、暫存日損表、隔離主機查詢用量。"""

from contextlib import nullcontext, redirect_stdout
from dataclasses import replace
from decimal import Decimal
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.fixtures import demo
from bars.model import Bar, minute
from bars.output import export
from bars.store import database
from live import usage
from live.common import Problem
from paper import __main__ as cli
from paper.compare import results
from tests.fixtures.research import sample_pair
from paper.daily import session
from tests.fixtures.research import example
from paper.engine import Model, Portfolio
from paper.risk import Managed, Rules, day_key
from tests.fixtures.research import demo_rules
from paper.stream import Forward, simulate


T = demo.BEGIN
PLAIN = Model(fast=1, slow=2, slippage=0, fee=0)


def bar(i, price, low=None, high=None, close=None, volume=4, state="CLOSED"):
    return Bar(T + i * 60, price, high or price, low or price, close or price, volume, state)


def start(rules, d=1, model=PLAIN, mode="backtest"):
    p = Managed(model, "SIM.01", mode, rules)
    p.close(bar(0, 100 - d))
    p.close(bar(1, 100))
    return p


class Protection(unittest.TestCase):
    def test_same_bar_stop_first_both_directions(self):
        for d in (1, -1):
            p = start(Rules(3, 4), d)
            p.on_bar(bar(2, 100, 94, 106))
            self.assertEqual((p.ambiguous, p.position, p.pending), (1, 0, None))
            self.assertEqual((p.trades[0]["net"], p.trades[0]["reason"]), (-150, "STOP_LOSS"))
            self.assertEqual(p.signals[-1]["result"], "HOLD")

    def test_target_and_gap_both_directions(self):
        for d in (1, -1):
            p = start(Rules(4, 3), d)
            p.on_bar(bar(2, 100, 97, 103))
            self.assertEqual((p.trades[0]["net"], p.trades[0]["reason"]), (150, "TAKE_PROFIT"))
            q = start(Rules(4), d, replace(PLAIN, slippage=1, fee=10))
            q.on_bar(bar(2, 100, 99, 101, 100 + d))
            q.on_bar(bar(3, 100 - d * 10))
            self.assertEqual(q.fills[-1]["price"], 100 - d * 11)
            self.assertEqual(q.trades[0]["net"], -620)

    def test_trail_active_next_minute_only(self):
        for d in (1, -1):
            p = start(Rules(trailing_stop=4), d)
            p.on_bar(bar(2, 100, 99 if d == 1 else 91, 109 if d == 1 else 101, 100 + d * 8))
            self.assertFalse(p.trades)
            self.assertEqual(p.levels()[:2], (100 + 5 * d, "TRAIL"))
            p.on_bar(bar(3, 100 + 8 * d, 105 if d == 1 else 90, 110 if d == 1 else 95))
            self.assertEqual((p.trades[0]["net"], p.trades[0]["reason"]), (250, "TRAIL"))

    def test_budget_size_and_caps(self):
        r = demo_rules()
        m = Model()
        self.assertEqual(r.size(m, 1_000_000, 1, 105, 0), (2, 290, 700))
        self.assertEqual(r.size(m, 1_000_000, 1, 105, -1320), (0, 290, 180))
        self.assertEqual(replace(r, max_contracts=1).size(m, 1_000_000, -1, 105, 0)[0], 1)
        self.assertEqual(replace(r, margin=600000).size(m, 1_000_000, -1, 105, 0)[0], 1)
        self.assertEqual(r.size(m, 90000, 1, 105, 0)[0], 0)
        self.assertEqual(replace(r, risk_pct=Decimal("0.01")).size(m, 1_000_000, 1, 105, 0)[0], 0)

    def test_multi_lot_tax_reversal_and_no_pyramiding(self):
        m = replace(PLAIN, product="TX", fee=30, slippage=1, tax_rate=Decimal("0.00002"))
        p = Managed(m, "SIM.01", "backtest", Rules(20, risk_pct=Decimal("2"), max_contracts=2))
        simulate(p, [bar(i, x) for i, x in enumerate((19990, 19995, 20000, 19999, 20010))])
        s = p.summary()
        self.assertEqual((s["fills"], s["contracts"], s["position"]), (3, 6, -2))
        self.assertEqual((s["taxes"], s["fees"], s["net"], s["slippage_cost"]), (480, 180, 2140, 1200))
        self.assertEqual(s["realized_net"], 2760)

    def test_invalid_inputs(self):
        for rules in (Rules(-1), Rules(take_profit=0), Rules(trailing_stop=1), Rules(margin=-1),
                      Rules(daily_loss=0), Rules(max_contracts=2), Rules(risk_pct=Decimal("0.1")),
                      Rules(5, risk_pct=Decimal("NaN")), Rules(5, risk_pct=Decimal("101"))):
            with self.assertRaises(Problem):
                rules.validate(Model())

    def test_daily_loss_intrabar_and_lock(self):
        p = start(Rules(daily_loss=125))
        p.on_bar(bar(2, 100, 95, 102, 101))
        self.assertEqual((p.locked, p.locks, p.position, p.trades[0]["reason"]), (True, 1, 0, "DAILY_LOSS"))
        self.assertEqual(p.summary()["net"], -150)
        for i in range(3, 8):
            p.on_bar(bar(i, 100 + i))
        self.assertEqual((p.pending, len(p.fills)), (None, 2))

    def test_reversal_exit_fee_trips_lock(self):
        p = start(Rules(daily_loss=140), model=replace(PLAIN, fee=20))
        p.on_bar(bar(2, 100, 99, 100, 99))
        p.on_bar(bar(3, 98))
        self.assertTrue(p.locked)
        self.assertEqual(p.position, 0)
        self.assertEqual(p.summary()["net"], -140)
        self.assertEqual([e["action"] for e in p.fills], ["ENTER", "EXIT"])

    def test_midnight_and_next_period(self):
        start15 = minute("2026-01-05 15:00")
        self.assertEqual(day_key(start15), day_key(minute("2026-01-06 00:00")))
        p = start(Rules(daily_loss=125))
        p.on_bar(bar(2, 100, 95, 102, 101))
        self.assertTrue(p.locked)
        p.roll(start15)
        self.assertFalse(p.locked)
        self.assertEqual(p.base, p.equity[-1]["equity"])

    def test_compare_numbers_and_first_reason(self):
        for mode, expected in (("backtest", (-1320, 1540, 560)), ("replay", (-1330, 1490, 600))):
            rows = example()
            a = simulate(Portfolio(Model(), demo.SYMBOL, mode), rows)
            b = simulate(Managed(Model(), demo.SYMBOL, mode, demo_rules()), rows)
            result = results(a, b)
            self.assertEqual((result["managed"]["net"], result["managed"]["max_drawdown"],
                              result["delta"]["net"]), expected)
        self.assertIn("1,540", sample_pair())
        p = simulate(Managed(Model(), demo.SYMBOL, "backtest", Rules(daily_loss=1000)), example())
        self.assertEqual((p.locked, p.summary()["net"]), (True, -1090))


class Observation(unittest.TestCase):
    def test_new_position_cannot_exit_in_same_callback(self):
        p = start(Rules(4), mode="replay")
        f = Forward(p)
        f.started = True
        batch = [(bar(2, x, volume=v, state="OPEN"), 0x12, "WRITE")
                 for x, v in ((101, 1), (100, 2), (91, 3))]
        f(None, batch, T + 122)
        self.assertEqual((p.position, len(p.fills)), (1, 1))
        f(None, [(bar(2, 90, volume=4, state="OPEN"), 0x12, "WRITE")], T + 123)
        self.assertEqual((p.position, p.trades[0]["exit_price"]), (0, 90))

    def test_no_retroactive_extremes_or_duplicate_volume(self):
        p = start(Rules(4, 5, 3), mode="replay")
        f = Forward(p)
        f.started = True
        def update(vol, price, flags=0x12):
            # 故意附帶不屬於持倉期間的高、低價。
            f(None, [(bar(2, 100, 50, 150, price, vol, "OPEN"), flags, "WRITE")], T + 125)
        update(1, 99, 0x11)
        update(2, 100)
        update(2, 80)
        self.assertEqual(p.position, 1)
        update(3, 104)
        self.assertEqual(p.levels()[0], 101)
        update(4, 99)
        self.assertEqual((p.trades[0]["reason"], p.trades[0]["exit_price"]), ("TRAIL", 99))
        update(5, 102)
        self.assertEqual(len(p.fills), 2)

    def test_close_only_breach_waits_for_another_batch(self):
        p = start(Rules(4), mode="replay")
        p.on_update(T + 120, 100, (1, 3), p.pending)
        f = Forward(p)
        f.started = True
        f(None, [(bar(2, 95), 0x14, "WRITE"), (bar(3, 94, state="OPEN"), 0x11, "WRITE"),
                 (bar(3, 93, volume=5, state="OPEN"), 0x12, "WRITE")], T + 181)
        self.assertEqual((p.position, p.summary()["waiting"]), (1, "STOP_LOSS"))
        f(None, [(bar(3, 92, volume=6, state="OPEN"), 0x12, "WRITE")], T + 182)
        self.assertEqual((p.position, p.trades[0]["exit_price"]), (0, 92))


class LiveGuard(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch("paper.daily.time.time", return_value=T + 3602))
        self.src, self.dst = self.home / "行情", self.home / "報告"

    def account(self):
        return Managed(PLAIN, demo.SYMBOL, "live", Rules(daily_loss=250))

    def test_restarts_persist_without_reset_and_reject_parallel(self):
        with session(self.account()) as _:
            with self.assertRaises(Problem):
                with session(self.account()):
                    self.fail()
        a = self.account()
        with session(a):
            a.gross = -100
            a.mark(T, 100, "CLOSE")
        b = self.account()
        with session(b):
            self.assertEqual(b.prior, -100)
            b.gross = -150
            b.mark(T, 100, "CLOSE")
            self.assertTrue(b.check_day(T, 100))
        with self.assertRaises(Problem):
            with session(self.account()):
                self.fail()

    def seed(self):
        with database(self.src, "mdc", demo.SYMBOL) as book:
            book.start("history", T, T + 59 * 60)
            book.put(demo.batches()[0][2], T + 3600)
            book.finish("HISTORY")
        return ["live", "--product", "TX", "--data", str(self.src), "--out", str(self.dst), "--compare",
                "--stop-loss", "10", "--daily-loss", "5000", "--seconds", "5"]

    def test_single_subscription_two_reports(self):
        args = self.seed() + ["--sdk", "fake"]
        script = str(Path(__file__).with_name("replay_bars.py").resolve())
        cmd = [sys.executable, "-I", "-B", "-u", "-X", "utf8", script, "follow", usage.today() + "/3"]
        with (patch("bars.link.launch", return_value=nullcontext((cmd, {}))) as launch,
              patch("bars.link.credentials", return_value=(b"demo.invalid:1", b"synthetic", b"example"))):
            self.assertEqual(cli.run(cli.options(args)), 0)
        self.assertEqual(launch.call_count, 1)
        self.assertEqual(len(list(self.dst.glob("*/*/report.html"))), 2)
        pair = json.loads(next(self.dst.glob("*/comparison.json")).read_text(encoding="utf-8"))
        self.assertEqual((pair["baseline"]["bars"], pair["managed"]["bars"]), (1, 1))
        self.assertEqual((pair["baseline"]["fills"], pair["managed"]["fills"]), (1, 1))

    def test_cap_applies_to_comparison_on_both_platforms(self):
        args = self.seed()
        usage.record(998)
        with (patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True),
              patch("live.sdk.verified_files", return_value={}), patch("live.sdk.require_windows"),
              patch("maclab.sdk.load_mdc"), patch("maclab.container.engine"),
              patch("maclab.container.session") as container, patch("bars.link.subprocess.Popen") as spawn):
            for sdk in (["--sdk", "fake"], ["--mdc-sdk", "fake", "--context", "fake"]):
                with self.assertRaisesRegex(Problem, "1,000"):
                    cli.run(cli.options(args + sdk))
            container.assert_not_called()
            spawn.assert_not_called()
        self.assertEqual(usage.record(0)[1], 998)

    def test_offline_no_live_ledger_or_usage(self):
        with patch("bars.__main__.run") as follow:
            self.seed()
            for name in ("backtest", "replay"):
                cli.run(cli.options([name, "--compare", "--data", str(self.src), "--product", "TX", "--stop-loss", "4", "--out", str(self.dst)]))
            follow.assert_not_called()
        self.assertFalse((self.home / ".sor-mdc-guide").exists())
        self.assertEqual(len(list(self.dst.glob("*/comparison.html"))), 2)
        self.assertEqual(len(list(self.dst.glob("*/managed/events.csv"))), 2)

    def test_platform_cli_with_synthetic_mdc_sqlite_and_csv(self):
        self.seed()
        with database(self.src, "mdc", demo.SYMBOL) as book:
            export(book)
        env = dict(os.environ, PYTHONUTF8="1", RISK_PY=sys.executable, RISK_OUT=str(self.dst))
        windows = sys.platform == "win32"
        shell = (shutil.which("pwsh") or shutil.which("powershell")) if windows else (
            "/bin/zsh" if sys.platform == "darwin" else "/bin/bash")
        if not shell or not Path(shell).is_file():
            self.skipTest("沒有對應平台的命令列")
        for mode, source in (("backtest", self.src), ("replay", self.src / "bars-1m.csv")):
            env.update(RISK_SRC=str(source), RISK_MODE=mode)
            if windows:
                cmd = [shell, "-NoProfile", "-NonInteractive", "-Command",
                       '$margin="100000"; $rules=@("--compare","--product","TX","--stop-loss","10",'
                       '"--take-profit","20","--trailing-stop","12","--risk-pct","0.5","--max-contracts",'
                       '"2","--margin",$margin,"--daily-loss","8000"); '
                       '& $env:RISK_PY -m paper $env:RISK_MODE --data $env:RISK_SRC @rules --out $env:RISK_OUT; '
                       'exit $LASTEXITCODE']
            else:
                cmd = [shell, "-c",
                       'MARGIN=100000; RULES=(--compare --product TX --stop-loss 10 --take-profit 20 '
                       '--trailing-stop 12 --risk-pct 0.5 --max-contracts 2 --margin "$MARGIN" --daily-loss 8000); '
                       '"$RISK_PY" -m paper "$RISK_MODE" --data "$RISK_SRC" "${RULES[@]}" --out "$RISK_OUT"']
            result = subprocess.run(cmd, cwd=Path(__file__).resolve().parents[1], capture_output=True,
                                    env=env, timeout=30)
            self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
            pair = next(self.dst.glob("*-" + mode + "-compare/comparison.json"))
            data = json.loads(pair.read_text(encoding="utf-8"))
            self.assertEqual((data["managed"]["bars"], data["baseline"]["bars"]), (59, 59))
            self.assertEqual(data["managed"]["rules"]["daily_loss"], 8000)
