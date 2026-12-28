"""用合成 K 線驗證選參時序、邊界成本與輸出，完全不需要 SDK。"""

from contextlib import redirect_stdout
import csv
from dataclasses import replace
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
from bars.model import iso
from bars.output import export
from bars.store import database
from live.common import Problem
from study import __main__ as cli
from study import research
from study.design import Plan, experiment, grid, prepare, windows
from tests.fixtures.research import DEMO, synthetic
from study.files import final, train
from study.research import ARMS, evaluate, fit, search, verify

SIM = demo.SYMBOL
SMALL = Plan(train=20, test=10, gap=1, holdout=8, min_trades=1, fast="2,3", slow="5,6", stop_loss="4,8")


def flat(rows):
    return [replace(b, open=100, high=100, low=100, close=100) for b in rows]


class Design(unittest.TestCase):
    def test_time_alignment_disjoint_and_gap(self):
        for n in [240, 243, 299, 300, 305, 601]:
            folds, last = windows(n, DEMO)
            self.assertGreaterEqual(len(folds), 2)
            self.assertLess(folds[0][0], 30)
            for a, b, c, d in folds:
                self.assertEqual([b-a, c-b, d-c], [120, 5, 30])
            for before, after in zip(folds, folds[1:]):
                self.assertEqual(before[3], after[2])
            self.assertEqual(folds[-1][3], n-55)
            self.assertEqual(last, (n-175, n-55, n-50, n))
        self.assertEqual(windows(300, DEMO)[0][0], (0, 120, 125, 155))
        self.assertEqual(len(windows(230, replace(DEMO, gap=0))[0]), 2)
        for n, plan in [(239, DEMO), (300, Plan(test=0)), (300, Plan(gap=-1))]:
            with self.assertRaises(Problem):
                windows(n, plan)
        with self.assertRaisesRegex(Problem, "暖機"):
            experiment(synthetic(), Plan(holdout=11))

    def test_grid_order_dedup_constraints(self):
        base, trials = grid(DEMO)
        self.assertEqual((base.key, len(trials)), ("BASE", 32))
        self.assertEqual(grid(replace(DEMO, fast="4,2,2", trailing_stop="5,off"))[1], trials)
        self.assertEqual(len(grid(Plan(fast="2,5", slow="5"))[1]), 1)
        sized = replace(DEMO, risk_pct="0.07", margin=100000, max_contracts=3, daily_loss="off,1500")
        self.assertEqual(len(grid(sized)[1]), 64)
        for bad in [Plan(fast="10"), Plan(slow="61"), Plan(min_trades=0), Plan(risk_pct="0.5"),
                    Plan(stop_loss="off,1"), Plan(fast="0"), Plan(daily_loss="1,,2"),
                    replace(DEMO, daily_loss=",".join(map(str, range(1, 18))))]:
            with self.subTest(plan=bad), self.assertRaises(Problem):
                grid(bad)

    def test_day_window_uses_whole_observed_intervals(self):
        dates = [0, 1, 2, 3, 4, 7, 8, 9]
        bars = [replace(b, start=b.start + day*86400) for day in dates for b in synthetic()[:30]]
        plan = Plan(day_window="08:45-09:05", train=3, gap=1, test=1, holdout=1, min_trades=1)
        groups, skipped = prepare(bars, plan)
        self.assertEqual((len(groups), skipped), (8, 80))
        result, detail = fit(SIM, bars, plan)
        self.assertEqual((len(result["folds"]), len(result["intervals"])), (2, 8))
        self.assertEqual(result["refit"]["bounds"], [3, 6, 7, 8])
        self.assertTrue(detail["trades"])
        for trade in detail["trades"]:
            self.assertEqual(trade["entry"][:10], trade["exit"][:10])
        for bad in [bars[1:], bars[:6] + bars[7:], bars + bars[:1], bars[:1] + bars]:
            with self.assertRaises(Problem):
                prepare(bad, plan)
        for bad in [replace(plan, since="2026-01-05 08:45"), replace(plan, day_window="20:00-05:00")]:
            with self.assertRaises(Problem):
                prepare(bars, bad)

    def test_common_warmup_and_costed_terminal_exit(self):
        bars = synthetic()[:12]
        groups = [[replace(b, open=100+i, close=101+i, low=100+i, high=101+i)] for i, b in enumerate(bars)]
        for trial in [grid(DEMO)[0], grid(DEMO)[1][-1]]:
            stats, marks, trades = evaluate(SIM, groups, trial, 9, False, DEMO.capital)
            self.assertEqual((stats["natural"], stats["forced"], stats["fees"], stats["slippage_cost"]),
                             (0, 1, 40, 100))
            self.assertEqual(marks[0][0], iso(bars[9].start))
            self.assertEqual((trades[0]["entry"], trades[0]["exit"], trades[0]["reason"], stats["net"]),
                             (iso(bars[10].start), iso(bars[11].start), "WINDOW_END", -90))
            self.assertEqual(evaluate(SIM, groups[:-1], trial, 9, False, DEMO.capital)[2], [])

    def test_eligibility_deterministic_ties_and_cash(self):
        groups = [[b] for b in synthetic()[:20]]
        trials = grid(SMALL)[1]
        with patch.object(research, "evaluate", side_effect=lambda symbol, rows, trial, *args: (
                dict(candidate=trial.key, net=10, max_drawdown=20, contracts=4, natural=1), [], [])):
            best, rank = search(SIM, groups, SMALL, trials[::-1], 5)
            self.assertEqual((best["candidate"], rank[0]["score"]), ("P001", -10))
            self.assertEqual(search(SIM, groups, replace(SMALL, objective="net"), trials, 5)[0]["runner_up"], 10)
        result, _ = fit(SIM, flat(synthetic()[:60]), SMALL)
        self.assertEqual(result["initial"], "CASH")
        self.assertEqual(result["totals"]["rolling"]["idle"], 3)
        self.assertEqual(result["folds"][0]["test"]["base"]["state"], "NO_TRADE")
        self.assertEqual(result["totals"]["rolling"]["net"], 0)
        self.assertIsNone(result["totals"]["rolling"]["win_rate_pct"])


class Chronology(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = synthetic()
        cls.report, cls.detail = fit(SIM, cls.rows, DEMO)

    def test_mutating_gap_and_oos_does_not_select_a_different_leader(self):
        original = self.report["folds"][0]
        gap = self.rows[:120] + flat(self.rows[120:125]) + self.rows[125:]
        self.assertEqual(fit(SIM, gap, DEMO)[0]["folds"][0], original)
        future = self.rows[:125] + flat(self.rows[125:])
        changed, detail = fit(SIM, future, DEMO)
        self.assertEqual(changed["folds"][0]["pick"], original["pick"])
        self.assertEqual(detail["grid"][:32], self.detail["grid"][:32])
        self.assertNotEqual(changed["folds"][0]["test"], original["test"])

    def test_holdout_never_scored_by_fit_and_verify_never_searches(self):
        old = evaluate

        def guard(symbol, groups, *rest):
            self.assertLess(groups[-1][-1].start, self.rows[245].start)
            return old(symbol, groups, *rest)
        changed = self.rows[:245] + flat(self.rows[245:])
        with patch.object(research, "evaluate", guard):
            self.assertEqual(fit(SIM, changed, DEMO), (self.report, self.detail))
        with patch.object(research, "search", side_effect=AssertionError):
            scores, detail = verify(SIM, self.rows, DEMO, self.report)
            self.assertEqual([scores[k]["net"] for k in ARMS], [2700, 1330, 1410])
            self.assertEqual(verify(SIM, changed, DEMO, self.report)[0]["rolling"]["net"], 0)
            self.assertTrue(all(e["minute"] >= iso(self.rows[250].start) for e in detail["marks"]))

    def test_costed_returns_stitched_drawdown_and_totals(self):
        r = self.report
        nearby = r["folds"][0]["pick"]["neighbors"]
        self.assertEqual({p["axis"]: p["score"] for p in nearby}, dict(
            fast=5750, slow=5360, stop_loss=5190, take_profit=3180, trailing_stop=4310))
        self.assertEqual((r["trials"], r["initial"], r["changes"]), (160, "P007", 3))
        self.assertEqual(r["refit"]["pick"]["candidate"], "P013")
        self.assertEqual([x["pick"]["candidate"] for x in r["folds"]], ["P007", "P015", "P031", "P029"])
        self.assertEqual([r["totals"][a]["net"] for a in ARMS], [-1380, -1890, -4130])
        self.assertEqual([r["totals"][a]["max_drawdown"] for a in ARMS], [2130, 3080, 4370])
        for arm in ARMS:
            totals = r["totals"][arm]
            self.assertEqual(totals["bars"], 120)
            trades = [t for t in self.detail["trades"] if t["arm"] == arm]
            self.assertEqual(sum(t["net"] for t in trades), totals["net"])
            curve = [0] + [m["cumulative_net"] for m in self.detail["marks"] if m["arm"] == arm]
            self.assertEqual(max(max(curve[:i+1])-x for i, x in enumerate(curve)), totals["max_drawdown"])
            self.assertEqual(curve[-1], totals["net"])


class FilesAndCommands(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.enterContext(redirect_stdout(StringIO()))
        self.src, self.run_dir = self.home / "行情 K 線", self.home / "實驗 A"
        with database(self.src, "mdc", "TXF.TEST") as book:
            list(demo.simulate(book))
            export(book)
        self.csv = self.src / "bars-1m.csv"
        self.plan = replace(SMALL, product="TX")

    def test_plan_demo_and_verify_offline(self):
        with (patch("live.usage.record", side_effect=AssertionError),
              patch("bars.__main__.connected", side_effect=AssertionError),
              patch("socket.socket.connect", side_effect=AssertionError)):
            cmd = ["--data", str(self.src), "--product", "TX", "--train", "20", "--test", "10",
                   "--gap", "1", "--holdout", "8", "--fast", "2,3", "--slow", "5,6", "--min-trades", "1"]
            with patch.object(research, "search", side_effect=AssertionError):
                self.assertEqual(cli.run(cli.options(["plan", *cmd])), 0)
            self.assertEqual(cli.run(cli.options(["fit", *cmd, "--out", str(self.run_dir)])), 0)
            self.assertEqual(cli.run(cli.options(["verify", "--data", str(self.src), "--run", str(self.run_dir)])), 0)
        self.assertFalse((self.home / ".sor-mdc-guide").exists())
        self.assertIn("最終段未評分", (self.run_dir / "report.html").read_text(encoding="utf-8"))
        self.assertIn("已開啟最終段", (self.run_dir / "final/report.html").read_text(encoding="utf-8"))
        with (self.run_dir / "grid.csv").open(encoding="utf-8-sig", newline="") as f:
            self.assertEqual(len(list(csv.DictReader(f))), 16)
        with self.assertRaises(Problem):
            train(DEMO, None, self.run_dir)
        with self.assertRaises(Problem):
            final(self.run_dir, None)

    def test_snapshot_checks_and_swappable_sqlite_csv(self):
        r = train(self.plan, self.src, self.run_dir)
        self.assertEqual((r["units"], r["excluded"]), (60, 1))
        self.assertNotIn("test", r["refit"])
        path = self.run_dir / "study.json"
        raw = path.read_bytes()
        path.write_bytes(raw + b" ")
        with self.assertRaisesRegex(Problem, "紀錄"):
            final(self.run_dir, self.csv)
        path.write_bytes(raw)
        with patch("study.files.code_stamp", return_value="changed"), self.assertRaisesRegex(Problem, "策略"):
            final(self.run_dir, self.csv)
        with self.assertRaisesRegex(Problem, "來源"):
            final(self.run_dir, None)
        with self.csv.open(encoding="utf-8-sig", newline="") as f:
            records = list(csv.reader(f))
        records[-2][-3] = "101"
        with self.csv.open("w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerows(records)
        with self.assertRaisesRegex(Problem, "已變動"):
            final(self.run_dir, self.csv)
        self.assertFalse((self.run_dir / "final").exists())
        self.assertEqual(final(self.run_dir, self.src / "mdc.sqlite3")["base"]["bars"], 8)

    def platform_command(self, powershell, unix):
        windows = sys.platform == "win32"
        shell = (shutil.which("pwsh") or shutil.which("powershell")) if windows else (
            "/bin/zsh" if sys.platform == "darwin" else "/bin/bash")
        if not shell or not Path(shell).is_file():
            self.skipTest("沒有對應平台的命令列")
        env = dict(os.environ, PYTHONUTF8="1", STUDY_PY=sys.executable, STUDY_OUT=str(self.run_dir),
                   STUDY_SRC=str(self.src), STUDY_CSV=str(self.csv))
        if windows:
            cmd = [shell, "-NoProfile", "-NonInteractive", "-Command",
                   '$cfg=@(' + powershell + '); '
                   '& $env:STUDY_PY -m study plan --data $env:STUDY_SRC @cfg; '
                   'if ($LASTEXITCODE) { exit $LASTEXITCODE }; '
                   '& $env:STUDY_PY -m study fit --data $env:STUDY_SRC @cfg --out $env:STUDY_OUT; '
                   'if ($LASTEXITCODE) { exit $LASTEXITCODE }; '
                   '& $env:STUDY_PY -m study verify --data $env:STUDY_CSV --run $env:STUDY_OUT; exit $LASTEXITCODE']
        else:
            cmd = [shell, "-c",
                   'set -e; CFG=(' + unix + '); '
                   '"$STUDY_PY" -m study plan --data "$STUDY_SRC" "${CFG[@]}"; '
                   '"$STUDY_PY" -m study fit --data "$STUDY_SRC" "${CFG[@]}" --out "$STUDY_OUT"; '
                   '"$STUDY_PY" -m study verify --data "$STUDY_CSV" --run "$STUDY_OUT"']
        result = subprocess.run(cmd, cwd=Path(__file__).resolve().parents[1], capture_output=True,
                                env=env, timeout=30)
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        self.assertTrue((self.run_dir / "final/scores.csv").is_file())
        return json.loads((self.run_dir / "study.json").read_bytes())

    def test_platform_study_fit_verify_shell(self):
        result = self.platform_command(
            '"--product","TX","--train","20","--gap","1","--test","10","--holdout","8",'
            '"--min-trades","1","--fast","2,3","--slow","5,6","--stop-loss","4,8"',
            '--product TX --train 20 --gap 1 --test 10 --holdout 8 '
            '--min-trades 1 --fast 2,3 --slow 5,6 --stop-loss 4,8')
        self.assertEqual(result["trials"], 32)

    def test_platform_multi_session_sqlite_csv(self):
        self.src = self.home / "多日資料"
        self.csv = self.src / "bars-1m.csv"
        with database(self.src, "mdc", "TXF.TEST") as book, book.db:
            book.db.executemany("INSERT INTO minutes VALUES(?,?,?,?,?,?,?)",
                                ((b.start + d*86400, *b.ohlcv(), b.state)
                                 for d in range(18) for b in synthetic()[15:75]))
            export(book)
        result = self.platform_command(
            '"--product","TX","--day-window","09:00-10:00","--train","10","--gap","1","--test","2",'
            '"--holdout","2","--fast","2,4","--slow","6,10","--stop-loss","4,8","--take-profit","6,12",'
            '"--trailing-stop","off,5","--daily-loss","off,1500"',
            '--product TX --day-window 09:00-10:00 --train 10 --gap 1 --test 2 --holdout 2 '
            '--fast 2,4 --slow 6,10 --stop-loss 4,8 --take-profit 6,12 '
            '--trailing-stop off,5 --daily-loss off,1500')
        self.assertEqual((result["trials"], result["units"], result["totals"]["rolling"]["bars"]), (192, 18, 240))
