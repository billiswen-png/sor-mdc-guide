"""Test-only input never ships in the classroom download."""
from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
from pathlib import Path
import csv
import tempfile
import unittest
from unittest.mock import patch

from bars.native import closed_window, stamp
from live.common import Problem
from live.records import project
from live.usage import TAIPEI
from reconcile.__main__ import options, run
from reconcile.book import snapshot, windows
from reconcile.report import build, export, STATEMENT, as_csv
from tests.fixtures.foreign import ACCOUNT, OPTIONS, sample


def record(**updates):
    row, = project([sample("QHOIF")], "QHOIF", ACCOUNT, OPTIONS["QHOIF"])
    return dict(row, **{"REF": "b"*64, **updates})


def table(files, key):
    return list(csv.DictReader(StringIO(files[key + ".csv"].decode("utf-8-sig"))))


class Audit(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.enterContext(patch.object(Path, "home", return_value=root))
        self.output = self.enterContext(redirect_stdout(StringIO()))
        self.path = root / "primary"
        self.other = root / "other"
        self.file = root / "statement.csv"
        self.span = ["2026-01-02", "2026-01-05"]
        self.windows = windows(*self.span, 2)
        self.args = ["--start-date", self.span[0], "--end-date", self.span[1], "--days", "2"]

    def book(self, *rows):
        b = self.enterContext(snapshot(self.path, self.windows))
        b.bind("a"*64)
        b.save(b.remaining[0], "PARSED" if rows else "ZERO_ROWS", list(rows))
        b.save(b.remaining[0], "ZERO_ROWS", [])
        return b

    def test_plan(self):
        self.assertEqual(windows("2024-02-28", "2024-03-01", 2),
                         [["2024-02-28", "2024-02-29"], ["2024-03-01", "2024-03-01"]])
        for args in [(*self.span, 0), (*self.span, 32), (*self.span[::-1], 5),
                     ("2024-01-01", "2025-01-01", 1), ("2023-02-29", "2023-03-01", 7)]:
            with self.assertRaises(Problem):
                windows(*args)
        with patch("reconcile.__main__.record", return_value=("2026-01-07", 998)) as count:
            with self.assertRaises(Problem):
                run(options(["plan", *self.args]))
            count.assert_called_once_with(0)

    def test_currency_and_close(self):
        book = self.book(record(), record(REF="c"*64, CURRENCY="JPY"),
                         record(REF="d"*64, COMNO="TX", TAX="0.01", NETRTLOS="12.49"))
        files, status, dates = build(book)
        self.assertTrue(dates)
        self.assertEqual(status, "ARITHMETIC_OK")
        self.assertIn("CLOSE_OUTSIDE", table(files, "details")[0]["FLAGS"])
        self.assertNotIn(b"bbbbbbbb", files["details.csv"])
        self.assertEqual(len(table(files, "products")), 3)
        jpy, usd = table(files, "currencies")
        self.assertEqual([jpy["NETRTLOS"], usd["NETRTLOS"], usd["FEE"]], ["12.50", "24.99", "4.00"])
        self.assertEqual(export(book), 0)
        self.assertEqual(export(book), 0)
        self.assertEqual(len(list((self.path/"exports").iterdir())), 1)
        next((self.path/"exports").glob("*/products.csv")).write_bytes(b"changed")
        with self.assertRaises(Problem):
            export(book)

    def test_duplicate_preserves_multiplicity(self):
        files, result, _ = build(self.book(record(), record(ORDDT="2026-01-03")))
        self.assertEqual((len(table(files, "details")), result), (2, "REVIEW"))
        for key in ("products", "currencies"):
            self.assertIn("CHECK_REPEAT", table(files, key)[0]["FLAGS"])
            self.assertEqual(table(files, key)[0]["NETRTLOS"], "")

    def test_missing_is_not_zero(self):
        r = record()
        del r["TAX"]
        files, status, _ = build(self.book(r))
        self.assertEqual(status, "REVIEW")
        self.assertEqual(table(files, "products")[0]["TAX"], "")
        self.assertEqual(table(files, "details")[0]["CALC_NET"], "")

    def test_no_records(self):
        book = self.book()
        self.assertEqual(export(book), 3)
        self.assertIn("NO_RECORDS", self.output.getvalue())

    def test_mismatch(self):
        files, status, _ = build(self.book(record(NETRTLOS="13.00")))
        self.assertEqual(status, "REVIEW")
        self.assertEqual(table(files, "details")[0]["NET_DIFF"], "0.50")

    def test_statement(self):
        b = self.book(record())
        row = dict(START=self.span[0], END=self.span[1], EXH="SIM", COMNO="TEST",
                   COMTYPE="0", CURRENCY="USD", OSQTY="1", OSPRTLOS="14.50",
                   FEE="2.00", TAX="0", NETRTLOS="12.50")
        for invalid in [[], [row, row], [dict(row, TAX="")], [dict(row, START=self.span[1])]]:
            self.file.write_bytes(as_csv(STATEMENT, invalid))
            with self.assertRaises(Problem):
                build(b, self.file)
        self.file.write_bytes(as_csv(STATEMENT, [row]))
        self.assertEqual(build(b, self.file)[1], "TOTALS_MATCH")
        self.file.write_bytes(as_csv(STATEMENT, [dict(row, FEE="1.90")]))
        files, status, _ = build(b, self.file)
        self.assertEqual(status, "REVIEW")
        self.assertEqual(table(files, "comparison")[0]["DIFF_FEE"], "0.10")
        self.file.write_bytes(as_csv(STATEMENT, [dict(row, CURRENCY="JPY")]))
        self.assertEqual({r["STATUS"] for r in table(build(b, self.file)[0], "comparison")},
                         {"ONLY_STATEMENT", "ONLY_SOR"})

    def test_interruption_and_cache(self):
        with snapshot(self.path, self.windows) as b:
            b.bind("a"*64)
            for row in (record(TRDDT="2026-01-05"), record(EXH="=X"), record(BKNO="X")):
                with self.assertRaises(Problem):
                    b.save(b.remaining[0], "PARSED", [row])
            b.save(b.remaining[0], "PARSED", [record()])
            with self.assertRaises(Problem):
                build(b)
        args = options(["download", *self.args, "--out", str(self.path), "--sdk", "unused"])
        with patch("reconcile.link.connected") as launch:
            with self.assertRaises(Problem):
                run(args)
            with snapshot(self.path) as b:
                self.assertEqual(b.remaining, self.windows[1:])
                with self.assertRaises(Problem):
                    b.bind("f"*64)
                b.save(b.remaining[0], "ZERO_ROWS", [])
            self.assertEqual(run(args), 0)
            launch.assert_not_called()
        with snapshot(self.path) as b:
            with b.db:
                b.db.execute("UPDATE segments SET status='ZERO_ROWS' WHERE n=0")
        with self.assertRaises(Problem), snapshot(self.path):
            pass

    def test_comparison(self):
        with snapshot(self.path, self.windows) as b:
            b.bind("a"*64)
            b.save(self.windows[0], "PARSED", [record()])
            b.save(self.windows[1], "ZERO_ROWS", [])
        for n, owner, result in [(1, "a", 0), (2, "a", 3), (1, "b", None)]:
            path = self.other / f"{owner}{n}"
            with snapshot(path, [self.span]) as b:
                b.bind(owner*64)
                b.save(self.span, "PARSED", [record()]*n)
            args = options(["compare", "--out", str(self.path), "--other", str(path)])
            if result is None:
                with self.assertRaises(Problem):
                    run(args)
            else:
                self.assertEqual(run(args), result)

    def test_midnight(self):
        end = int(datetime(2026, 1, 6, tzinfo=TAIPEI).timestamp())
        rows = [[*stamp(end-60), 0x21], [*stamp(end), 0x25],
                [*stamp(end), 0x21], [*stamp(end+60), 0x25]]
        self.assertEqual(closed_window(rows, end, end+60), rows[:2])
        self.assertEqual(closed_window(rows, end, end), rows[:2]+rows[3:])
