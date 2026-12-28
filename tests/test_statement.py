"""Isolated, deterministic reader and matching tests. No broker, service or user files."""
import csv
from contextlib import redirect_stdout
from datetime import date
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.sax.saxutils import escape
from zipfile import ZipFile

from live.common import Problem
from reconcile.__main__ import run, options
from reconcile.book import snapshot
from reconcile.reader import letter
from reconcile.statement import day, normal_row
from reconcile.worker import token
from tests.test_reconcile import record


NAMES = "成交日期 平倉成交日 交易所 商品代碼 商品類別 合約月份 幣別 買賣別 平倉口數 成交價 平倉成交價 平倉損益 手續費 交易稅 淨損益".split()
KEYS = "TRDDT OSTRDDT EXH COMNO COMTYPE COMYM CURRENCY BS OSQTY TRDPRC OSTRDPRC OSPRTLOS FEE TAX NETRTLOS".split()


def source(**edits):
    return record(**dict({"TRDDT": "2026-01-30", "OSTRDDT": "2026-02-03", "TRDPRC": "100",
                          "OSTRDPRC": "101.5", "ORDDT": "2026-02-03"}, **edits))


def fields(**edits):
    item = source(**edits)
    return [item[k] for k in KEYS]


def csv_bytes(rows, encoding="utf-8-sig", names=None):
    buffer = StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerows([["metadata"], names or NAMES, *rows])
    return buffer.getvalue().encode(encoding)


def xml_parts(values, epoch=1900, formula=False, extra=False):
    # Minimal OOXML parser fixture, held in memory only. Not an Excel deliverable.
    stream = BytesIO()
    with ZipFile(stream, "w") as z:
        sheet2 = '<sheet name="B" r:id="s2"/>' if extra else ""
        z.writestr("xl/workbook.xml", f'<workbook xmlns="x" xmlns:r="r"><workbookPr date1904="{int(epoch==1904)}"/>'
                   f'<sheets><sheet name="A" r:id="s1"/>{sheet2}</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="s1" '
                   'Type="t/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/sharedStrings.xml", '<sst xmlns="x">' + ''.join(
            f"<si><t>{text}</t></si>" for text in NAMES) + "</sst>")
        header = "".join(f'<c r="{letter(i+1)}3" t="s"><v>{i}</v></c>' for i in range(len(NAMES)))
        row = ""
        for i, val in enumerate(values):
            tag = letter(i+1) + '5'
            if KEYS[i] in ("EXH", "COMNO", "BS", "CURRENCY"):
                row += f'<c r="{tag}" t="inlineStr"><is><t>{escape(val)}</t></is></c>'
            else:
                if i < 2:
                    origin = date(1904, 1, 1) if epoch == 1904 else date(1899, 12, 30)
                    val = str((date.fromisoformat(val) - origin).days)
                f = "<f>1+1</f>" if formula and KEYS[i] == "FEE" else ""
                row += f'<c r="{tag}">{f}<v>{val}</v></c>'
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="x"><sheetData>'
                   f'<row r="3">{header}</row><row r="5">{row}</row></sheetData></worksheet>')
    return stream.getvalue()


class Statement(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.object(Path, "home", return_value=self.root))
        self.log = self.enterContext(redirect_stdout(StringIO()))
        self.out = self.root / "snapshot"
        self.bank = self.root / "bank.csv"
        self.bank.write_bytes(csv_bytes([fields()]))
        self.connection = self.enterContext(patch('reconcile.link.connected'))
        self.addCleanup(self.connection.assert_not_called)

    def prepare(self, *items, path=None, span=("2026-01-01", "2026-02-28"), owner=None):
        with snapshot(path or self.out, [list(span)]) as book:
            book.bind(owner or token(book.key, b"account", [b"AB", b"ZA00087", b""]))
            book.save(list(span), "PARSED" if items else "ZERO_ROWS", list(items))

    def command(self, *extra, confirm=True, basis="close", pre=False):
        cmd = ["preflight" if pre else "audit", "--basis", basis, "--start-date", "2026-02-01",
               "--end-date", "2026-02-28", "--out", str(self.out)]
        if not pre:
            cmd += ["--confirm-account", "--statement", str(self.bank)]
            if confirm:
                cmd += ["--confirm-coverage"]
        return run(options(cmd+list(extra)))

    def rows(self, name):
        path, = (self.out / "audits").glob("*/"+name+".csv")
        with path.open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def test_close_window_and_cache(self):
        self.prepare(source())
        self.assertEqual(self.command(), 0)
        self.assertEqual(self.command(), 0)
        row, = self.rows("cross-month")
        self.assertEqual((row["STATUS"], row["S_LOC"], row["Q_LOC"]), ("MATCH", "S1:3", "Q1:1:1"))
        self.assertEqual(row["DIFF_FEE"], "0")
        self.assertFalse(self.rows("exceptions"))
        self.assertFalse(self.rows("outside"))
        self.assertIn("ROWS_MATCH", self.log.getvalue())
        self.assertEqual(self.command(basis="trade"), 3)
        self.assertEqual(self.command(confirm=False), 3)

    def test_solo_never_matches(self):
        self.prepare(source())
        self.assertEqual(self.command(pre=True), 0)
        self.assertIn("PRECHECK_ONLY", self.log.getvalue())
        self.assertEqual(self.rows("currencies")[0]["S_ROWS"], "")
        self.assertEqual(self.rows("lines")[0]["STATUS"], "PRECHECK")

    def test_differences_never_used_as_match_keys(self):
        self.prepare(source())
        self.bank.write_bytes(csv_bytes([fields(FEE="0.99", TAX="0.10", NETRTLOS="13.41")], "cp950"))
        self.assertEqual(self.command(), 3)
        row, = self.rows("lines")
        self.assertEqual((row["STATUS"], row["DIFF_FEE"], row["DIFF_TAX"], row["DIFF_NETRTLOS"]),
                         ("AMOUNT_DIFF", "1.01", "-0.1", "-0.91"))
        self.assertEqual(self.rows("products")[0]["DIFF_FEE"], "1.01")

    def test_duplicate_and_split_never_auto_choose(self):
        self.prepare(source())
        self.bank.write_bytes(csv_bytes([fields(), fields(), fields(OSQTY="2")]))
        self.assertEqual(self.command(), 3)
        self.assertEqual(len(self.rows("duplicates")), 2)
        self.assertEqual(len(self.rows("exceptions")), 4)
        self.assertEqual({"AMBIGUOUS"}, {r["STATUS"] for r in self.rows("lines")})
        self.assertEqual({"G1"}, {r["GROUP"] for r in self.rows("lines")})

    def test_prices_can_disambiguate(self):
        self.prepare(source(), source(TRDPRC="103", REF="e"*64))
        self.bank.write_bytes(csv_bytes([fields(TRDPRC="103"), fields()]))
        self.assertEqual(self.command(), 0)
        self.assertEqual({(x["Q_LOC"], x["S_LOC"]) for x in self.rows("lines")},
                         {("Q1:1:1", "S1:4"), ("Q1:1:2", "S1:3")})

    def test_missing_unknown_and_net_formula(self):
        self.prepare(source())
        self.bank.write_bytes(csv_bytes([fields(TAX="—")]))
        self.assertEqual(self.command(), 3)
        row, = self.rows("lines")
        self.assertIn("MISSING_AMOUNT", row["S_FLAGS"])
        self.assertEqual(self.rows("products")[0]["S_TAX"], "")
        self.assertEqual(row["DIFF_TAX"], "")
        self.bank.write_bytes(csv_bytes([fields(NETRTLOS="999")]))
        self.assertEqual(self.command(), 3)

    def test_date_candidate_crosses_edge_without_polluting_totals(self):
        self.prepare(source())
        self.bank.write_bytes(csv_bytes([fields(OSTRDDT="2026/01/31")]))
        self.assertEqual(self.command(), 3)
        row, = self.rows("outside")
        self.assertEqual((row["STATUS"],row["S_IN_SCOPE"],row["DIFFERENT"]), ("DATE_CANDIDATE","N","OSTRDDT"))
        self.assertEqual(self.rows("currencies")[0]["S_NETRTLOS"], "")

    def test_gaps_and_currency(self):
        self.prepare(source())
        self.bank.write_bytes(csv_bytes([fields(CURRENCY="JPY"), fields(COMNO="OTHER", TRDDT="2025-12-01")]))
        self.assertEqual(self.command(), 3)
        self.assertEqual({r["STATUS"] for r in self.rows("lines")},
                         {"ONLY_QHOIF", "ONLY_STATEMENT", "OUT_OF_COVERAGE"})
        self.assertEqual(len(self.rows("currencies")), 2)

    def test_many_sources_reject_overlap_and_mixing(self):
        self.prepare(source(), span=("2026-01-01", "2026-01-31"))
        self.prepare(source(TRDDT="2026-02-01", COMNO="ZZ"), path=self.root/"b",
                     span=("2026-02-01", "2026-02-28"))
        other = self.root / "b.csv"
        other.write_bytes(csv_bytes([fields(TRDDT="2026-02-01", COMNO="ZZ")]))
        self.assertEqual(self.command("--also",str(self.root/"b"),"--statement",str(other)),0)
        self.assertEqual(len(self.rows("lines")),2)
        with self.assertRaises(Problem):
            self.command("--statement", str(self.bank))
        for name, owner in (("c", None), ("d", "a"*64)):
            self.prepare(path=self.root/name, owner=owner)
            with self.assertRaises(Problem):
                self.command("--also", str(self.root/name))

    def test_excel_both_epochs_formula_and_multiple_sheets(self):
        self.prepare(source())
        self.bank = self.bank.with_suffix(".xlsx")
        for epoch in (1900, 1904):
            self.bank.write_bytes(xml_parts(fields(), epoch, extra=True))
            with self.assertRaises(Problem):
                self.command()
            self.assertEqual(self.command("--sheet","A"), 0)
        self.bank.write_bytes(xml_parts(fields(), formula=True))
        self.assertEqual(self.command(), 3)
        self.assertTrue(any("S1:5,FEE" in file.read_text() for file in (self.out/"audits").glob("*/invalid.csv")))

    def test_incorrect_header_or_derived_file(self):
        self.prepare(source())
        for header in (["PART","LINE","FLAGS",*NAMES], [*NAMES,"TAX"], NAMES[:-1]):
            self.bank.write_bytes(csv_bytes([fields()], names=header))
            with self.assertRaises(Problem):
                self.command()

    def test_header_bounds_and_width(self):
        self.prepare(source())
        self.bank.write_bytes(csv_bytes([fields(), NAMES, fields()]))
        with self.assertRaises(Problem):
            self.command()
        self.assertEqual(self.command("--header-row", "2", "--last-row", "3"), 0)
        self.bank.write_bytes(csv_bytes([fields()[:-1]]))
        self.assertEqual(self.command(), 3)
        self.assertTrue(any("S1:3,WIDTH" in p.read_text() for p in (self.out / "audits").glob("*/invalid.csv")))

    def test_future_disagrees_with_option_terms(self):
        self.assertIn("CALLPUT", normal_row(source(CALLPUT="P"))[1])
        self.assertIn("STKPRC", normal_row(source(STKPRC="100"))[1])
        self.assertFalse(normal_row(source(STKPRC="0.0000"))[1])

    def test_numbers_months_and_options(self):
        r, bad = normal_row(source(TRDDT="民國115年1月30日", OSTRDDT="1150203", COMYM="2026/03",
                                   OSPRTLOS="(1,234.50)", COMTYPE="選擇權",CALLPUT="買權",STKPRC="100.00"))
        self.assertFalse(bad)
        self.assertEqual((r["TRDDT"],r["OSTRDDT"],r["COMYM"],r["OSPRTLOS"],r["CALLPUT"]),
                         ("2026-01-30","2026-02-03","202603","-1234.5","C"))
        for k,v in [("OSQTY","0"),("FEE","=2"),("TAX","1,23"),("COMNO","=cmd"),
                    ("TRDDT","2026-02-29"),("FEE","NaN")]:
            self.assertIn(k,normal_row(source(**{k:v}))[1])
        self.assertIn("CALLPUT",normal_row(source(COMTYPE="1"))[1])
        with self.assertRaises(ValueError):
            day("60",1900,True)

    def test_mapping_and_privacy(self):
        self.prepare(source())
        names = NAMES[:-1]+["核定金額","期貨商代號","帳號"]
        mapping = self.root/"mapping.json"
        mapping.write_text(json.dumps(dict(columns={"NETRTLOS":"O"}, negate=["FEE"],
                                             values={"COMNO":{"名稱":"TEST"}})),encoding="utf-8")
        def update(ac):
            self.bank.write_bytes(csv_bytes([fields(FEE="-2",COMNO="名稱")+["AB",ac]], names=names))
        update("00086")
        with self.assertRaises(Problem):
            self.command("--mapping",str(mapping))
        update("ZA00087")
        self.assertEqual(self.command("--mapping",str(mapping)),0)
        for p in (self.out/"audits").glob("*/*"):
            self.assertNotIn("ZA00087",p.read_text(encoding="utf-8-sig"))
        self.assertNotIn("ZA00087",self.log.getvalue())

    def test_inspect_no_details(self):
        self.assertEqual(run(options(["inspect","--statement",str(self.bank)])),0)
        self.assertIn("O=NETRTLOS",self.log.getvalue())
        self.assertNotIn("12.50",self.log.getvalue())
        self.assertEqual(run(options(["inspect","--statement",str(self.bank),"--last-row","3"])),0)
