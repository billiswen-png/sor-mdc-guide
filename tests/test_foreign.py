"""國外七項查詢只用合成資料，沒有真實連線。"""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import shlex
import sys
import tempfile
import unittest
from unittest.mock import patch

from live import __main__ as win, usage
from live.common import Problem
from live.foreign import CURRENCIES, FOREIGN, REQUIRED, Filters
from tests.fixtures.foreign import ACCOUNT, DATES, OPTIONS, main, sample
from live.records import project, raw_table, read_account, request
from live.sor import accounts
from maclab import __main__ as mac, container
from reference.catalog import find

ROOT = Path(__file__).resolve().parents[1]


def parse(platform, args):
    with redirect_stderr(StringIO()):
        if platform == "live":
            with patch.object(sys, "argv", ["live", *args]):
                return win.options()
        return mac.options(args)


class ForeignTest(unittest.TestCase):
    def test_roles(self):
        def row(market, flag=b"Y"):
            return dict(MKT=market, ACNO=b"DEMO-00001-", APIOK=flag)
        for level in (0, 1, 2, 4, 8, 10, 12, 16, 24, 32, 255):
            rows = [row(str(level).encode())] * 2
            self.assertEqual(accounts(rows, True), [ACCOUNT] if level & 8 else [])
            self.assertEqual(accounts(rows), [ACCOUNT] if level & 2 else [])
        for flag in (b"N", b"0", b"false", b"NO"):
            self.assertFalse(accounts([row(b"10", flag)], True))
        self.assertFalse(accounts([row(b"-1"), row(b"0x08")], True))

    def test_exact_requests(self):
        expected = {
            "QBalF": ["bkno=DEMO", "ivac=00001", "CURRENCY=USD"],
            "QINVF": ["bkno=DEMO", "ivac=00001"],
            "QOpnPosF": ["bkno=DEMO", "ivac=00001"],
            "QYINVF": ["Bkno=DEMO", "Ivac=00001"],
            "QYOpnPosF": ["Bkno=DEMO", "Ivac=00001"],
            "QOIF": ["Bkno=DEMO", "Ivac=00001"],
            "QHOIF": ["Bkno=DEMO", "Ivac=00001", "SDATE=2026/01/02", "EDATE=2026/01/05"],
        }
        self.assertEqual(FOREIGN.keys(), expected.keys())
        for task, args in expected.items():
            filters = OPTIONS.get(task, Filters())
            self.assertEqual(request(ACCOUNT, task, 1, filters).decode().split("\x01"), ["-----1", task, *args])
            sub = read_account("DEMO-00001-29")
            sub_key = "subac" if args[0][0] == "b" else "Subac"
            self.assertEqual(request(sub, task, 1, filters).decode().split("\x01")[4], sub_key + "=0000029")
            self.assertEqual(find(task)[0].page, "foreign")
        for bad in ("ABC", "12345678"):
            with self.assertRaises(Problem):
                request(read_account("DEMO-00001-" + bad), "QOIF", 1)

    def test_dates_currency_and_no_injection(self):
        for currency in CURRENCIES:
            self.assertTrue(request(ACCOUNT, "QBalF", 1, Filters(currency)).endswith(currency.encode()))
        for task, filters in [
            ("QBalF", Filters()), ("QBalF", Filters("USD\x01other")), ("QBalF", Filters("TWD")),
            ("QINVF", Filters("USD")), ("QINV", DATES), ("QHOIF", Filters(end="2026-01-01")),
            ("QHOIF", Filters(start="2026-02-29", end="2026-03-01")),
            ("QHOIF", Filters(start="2026-03-02", end="2026-03-01")),
            ("QHOIF", Filters(start="2026/01/02", end="2026-01-03")),
            ("QHOIF", Filters(start="2026-01-01", end="2026-01-01\n")),
        ]:
            with self.assertRaises(Problem):
                request(ACCOUNT, task, 1, filters)
        same = Filters(start="2024-02-29", end="2024-02-29")
        self.assertTrue(request(ACCOUNT, "QHOIF", 1, same).endswith(b"EDATE=2024/02/29"))

    def test_rows_must_match_scope_and_task(self):
        for task in FOREIGN:
            filters = OPTIONS.get(task, Filters())
            row = sample(task)
            result, = project([dict(row, ORDNO=b"private", AENO=b"private")], task, ACCOUNT, filters)
            self.assertTrue(set(REQUIRED[task].split()) <= result.keys())
            self.assertFalse(result.keys() & {"ORDNO", "AENO", "ACNO", "BKNO", "TASKID"})
            for key, val in (("BKNO", b""), ("ACNO", b"00002"), ("TASKID", b"foreign"),
                             ("MSG", b"limit"), ("ERRORCODE", b"9"), ("SUBAC", b"1234567")):
                with self.assertRaises(Problem):
                    project([row, {**row, key: val}], task, ACCOUNT, filters)
            for key in REQUIRED[task].split():
                with self.assertRaises(Problem):
                    project([row, {**row, key: b""}], task, ACCOUNT, filters)
        sub = read_account("DEMO-00001-29")
        with self.assertRaises(Problem):
            project([sample("QINVF")], "QINVF", sub)
        self.assertTrue(project([dict(sample("QINVF"), SUBAC=b"0000029")], "QINVF", sub))

    def test_raw_values_and_faults(self):
        row = sample("QBalF")
        all_rows = [row, dict(row, CURRENCY=b"JPY", DBALN=b"-10.000")]
        raw = b"\x03" + b"\x01".join(k.encode() for k in row) + b"\n"
        raw += b"\n".join(b"\x01".join(v.values()) for v in all_rows)
        records = raw_table(raw)
        self.assertEqual([x["DBALN"] for x in project(records, "QBalF", ACCOUNT, Filters("ALL"))],
                         ["1234.56", "-10.000"])
        with self.assertRaises(Problem):
            project(records, "QBalF", ACCOUNT, Filters("USD"))
        for task, key, value in (
            ("QBalF", "DBALN", b"nan"), ("QINVF", "BCOPTQTY", b"-1"), ("QOpnPosF", "BS", b"1"),
            ("QYINVF", "COMYM", b"202613"), ("QYOpnPosF", "TTIME", b"256100"),
            ("QOIF", "OSTRDDT", b"2026/02/29"), ("QHOIF", "COMNO", b"ABC\nleak"),
            ("QHOIF", "TAX", b"inf"), ("QOIF", "COMTYPE", b"1"),
        ):
            with self.assertRaises(Problem):
                project([{**sample(task), key: value}], task, ACCOUNT, OPTIONS.get(task, Filters()))
        option = dict(sample("QINVF"), COMTYPE=b"1", STKPRC=b"42.50", CALLPUT=b"C")
        self.assertEqual(project([option], "QINVF", ACCOUNT)[0]["STKPRC"], "42.50")

    def test_optional_date_and_raw_time_are_not_guessed(self):
        row = dict(sample("QYINVF"), PDATE=b"00000000")
        self.assertEqual(project([row], "QYINVF", ACCOUNT)[0]["PDATE"], "UNKNOWN")
        detail = dict(sample("QYOpnPosF"), COMTYPE=b"F", TTIME=b"03124567")
        item, = project([detail], "QYOpnPosF", ACCOUNT)
        self.assertNotIn("TTIME", item)
        self.assertEqual((item["TTIME_RAW"], item["COMTYPE"]), ("03124567", "F"))
        for key, value in (("TDATE", b"00000000"), ("TTIME", b"12345abc"), ("COMTYPE", b"?")):
            with self.assertRaises(Problem):
                project([{**detail, key: value}], "QYOpnPosF", ACCOUNT)

    def test_demo_has_no_dependencies(self):
        with (patch("socket.socket.connect", side_effect=AssertionError),
              patch("builtins.input", side_effect=AssertionError),
              patch("live.usage.record", side_effect=AssertionError),
              redirect_stdout(StringIO()) as output):
            main()
        self.assertIn("UNKNOWN", output.getvalue())
        for task in FOREIGN:
            self.assertIn(task, output.getvalue())
        self.assertNotIn("DEMO-00001", output.getvalue())

    def test_options_both_platforms(self):
        for module, flag in (("live", "--sdk"), ("maclab", "--sor-sdk")):
            for task in FOREIGN:
                base = ["sor", flag, "file", "--task", task]
                opt = parse(module, base + ["--login-only"])
                self.assertEqual(usage.planned(opt.mode, opt.task, opt.login_only), 1)
                args = {"QBalF": "--currency USD", "QHOIF": "--start-date 2026-01-02 --end-date 2026-01-05"}
                opt = parse(module, base + args.get(task, "").split())
                self.assertEqual(opt.filters, OPTIONS.get(task, Filters()))
                self.assertEqual(usage.planned(opt.mode, opt.task), 2)
                self.assertFalse(opt.show_values)
            for part in ("QBalF", "QHOIF", "QOIF --currency USD", "QINV --end-date 2026-01-05",
                         "QINVF --currency ALL", "FrfNew", "QmgCommInfo", "QHOIF --start-date 2026-01-03"):
                with self.assertRaises(SystemExit):
                    parse(module, ["sor", flag, "file", "--task", *part.split()])
            with self.assertRaises(SystemExit):
                parse(module, ["both", flag, "file", "--task", "QINVF"])
        with self.assertRaises(Problem):
            usage.planned("both", "QINVF")

    def test_daily_boundaries(self):
        with (tempfile.TemporaryDirectory() as root, patch.object(Path, "home", return_value=Path(root)),
              redirect_stdout(StringIO()), patch("sys.stdin.isatty", return_value=True),
              patch("sys.stdout.isatty", return_value=True)):
            usage.record(998)
            ticket = usage.reserve("sor", "QHOIF")
            allowance = usage.Allowance(ticket)
            allowance.take()
            allowance.take()
            with self.assertRaises(Problem):
                allowance.take()
            with self.assertRaises(Problem):
                usage.reserve("sor", "QBalF")
            self.assertEqual(usage.record(0)[1], 1000)

    def test_launcher_passes_only_validated_filters(self):
        args = parse("live", "sor --sdk sdk --task QHOIF --start-date 2026-01-02 --end-date 2026-01-05 --diagnose".split())
        with (patch.object(win, "options", return_value=args), patch.object(win, "verified_files", return_value={}),
              patch.object(win, "require_windows"), patch.object(win, "reserve", return_value="ticket"),
              patch("subprocess.run") as spawn, redirect_stdout(StringIO())):
            spawn.return_value.returncode = 0
            self.assertEqual(win.main(), 0)
        self.assertEqual(spawn.call_args.args[0][-4:], ["ticket", *DATES.argv()])
        self.assertIn("diagnose", spawn.call_args.args[0])
        args = parse("maclab", "sor --sor-sdk sdk --task QBalF --currency USD --diagnose".split())
        with (patch.object(container, "engine", return_value=["local"]),
              patch.object(container, "reserve", return_value="ticket"),
              patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True),
              patch.object(container, "session"), patch.object(container, "call", return_value=0) as call):
            self.assertEqual(container.run(args, {}), 0)
        self.assertEqual(call.call_args.args[0][-4:], ["ticket", "USD", "", ""])
        self.assertIn("live/foreign.py", container.SOURCES)
        self.assertIn("live/diagnose.py", container.SOURCES)
        self.assertIn("diagnose", call.call_args.args[0])

    def test_diagnose_commands(self):
        lesson = (ROOT / "docs/diagnose.md").read_text(encoding="utf-8")
        for prefix, module, flag in (("& $py -m live sor ", "live", "--sdk"),
                                     ("python3 -m maclab sor ", "maclab", "--sor-sdk")):
            names = []
            for line in lesson.replace("$FIRST", "2026-01-02").replace("$LAST", "2026-01-05").splitlines():
                if not line.startswith(prefix):
                    continue
                opt = parse(module, ["sor", *shlex.split(line[len(prefix):])])
                self.assertTrue(opt.diagnose)
                self.assertFalse(opt.show_values or opt.login_only)
                self.assertEqual(usage.planned(opt.mode, opt.task), 2)
                names.append(opt.task)
            self.assertCountEqual(names, ["QINVF", "QOpnPosF", "QOIF", "QHOIF"])
            for args in ("QBal", "QINV", "both", "QINVF --login-only", "QOIF --show-values", "QHOIF"):
                with self.assertRaises(SystemExit):
                    parse(module, ["sor", flag, "sdk", "--diagnose", "--task", *args.split()])

    def test_published_commands(self):
        lesson = (ROOT / "docs/foreign.md").read_text(encoding="utf-8")
        for prefix, module in (("& $py -m live sor ", "live"), ("python3 -m maclab sor ", "maclab")):
            names = []
            for line in lesson.replace("$FIRST", "2026-01-02").replace("$LAST", "2026-01-05").splitlines():
                if not line.startswith(prefix):
                    continue
                opt = parse(module, ["sor", *shlex.split(line[len(prefix):])])
                if not opt.login_only:
                    self.assertEqual(usage.planned(opt.mode, opt.task), 2)
                    names.append(opt.task)
            self.assertCountEqual(names, FOREIGN)
