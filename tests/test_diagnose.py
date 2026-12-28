"""零列、警告、筆數與身分的獨立合成測試。"""

from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

from live.diagnose import GUIDE, assess
from tests.fixtures.diagnose import examples, main
from live.foreign import FOREIGN, Filters
from tests.fixtures.foreign import ACCOUNT, OPTIONS, sample


ZERO = b"big5\n\x02records\x04RowCount=0\n"


def check(raw=ZERO, attributes=b"RowCount=0", **kwargs):
    args = dict(tables=1, columns=0, records=[])
    args.update(kwargs)
    return assess("QINVF", ACCOUNT, Filters(), attributes=attributes, raw=raw, **args)


def table(row):
    return (b"UTF-8\r\n\x02records\x04RowCount=1\r\n\x03"
            + b"\x01".join(k.lower().encode() + b"\x04type=text" for k in row)
            + b"\r\n" + b"\x01".join(row.values()) + b"\r\n")


class DiagnoseTest(unittest.TestCase):
    def test_offline_only(self):
        with (patch("socket.socket.connect", side_effect=AssertionError),
              patch("live.usage.record", side_effect=AssertionError),
              patch("builtins.input", side_effect=AssertionError), redirect_stdout(StringIO()) as out):
            main()
        cases = list(examples())
        self.assertEqual([c.code for c in cases], list(GUIDE))
        self.assertTrue(all(c.values is None for c in cases[:-1]))
        self.assertNotRegex(out.getvalue() + repr(cases), r"DEMO|00001|TEST|USD|202603|未授權|Invalid date")
        self.assertIn("RAW.header=no", cases[0].summary())
        self.assertIn("RAW.header=yes", cases[-1].summary())
        self.assertIn("RAW.rows=present", cases[-1].summary())
        self.assertIn("DATE_REVIEW", out.getvalue())
        self.assertEqual([c.code for c in cases if c.review_dates], ["PARSED"])

    def test_explicit_zero_requires_both_sources(self):
        self.assertEqual(check().code, "ZERO_ROWS")
        self.assertEqual(check(ZERO, b"\x01RowCount=0").code, "ZERO_ROWS")
        self.assertEqual(check(ZERO.rstrip() + b"\x04MSG=Invalid date").code, "INPUT_HINT")
        self.assertEqual(check(b"UTF8\r\n\x02RECORDS\x01rowcount=000\r\n", b"\x01ROWCOUNT=0").code, "ZERO_ROWS")
        for item in (check(attributes=b""), check(None), check(b"big5\n\x02records\n"),
                     check(tables=0, records=None, attributes=b"")):
            self.assertEqual(item.code, "EMPTY_TABLE")
            self.assertIsNone(item.values)
        self.assertIn("RAW.header=NA", check(None).summary())
        self.assertEqual(check(ZERO + b"\x03ACNO\x01BKNO\n", columns=2, names=("BKNO", "ACNO")).code, "ZERO_ROWS")

    def test_schema_and_table_count(self):
        for item in (check(tables=2), check(tables=0), check(columns=1), check(records=None),
                     check(raw=ZERO + b"\x02records\n"), check(raw=ZERO + b"\x03BKNO\n"),
                     check(raw=ZERO.replace(b"records", b"Accs")), check(raw=b"x" * 2_000_001),
                     check(raw=ZERO + b"\x03ERRMSG\n", columns=1),
                     check(raw=ZERO + b"\x03BKNO\x01bkno\n", columns=2),
                     check(raw=ZERO + b"\x03BKNO\x01ACNO\n", columns=2, names=("SYMB", "ACNO"))):
            self.assertEqual(item.code, "SCHEMA_MISMATCH")
        for props in (b"RowCount=-1", b"RowCount=1.0", b"rowcount=10001", b"DATA=private", b"RowCount",
                      b"RowCount=0\x01ROWCOUNT=0", b"ROWCOUNT=0\x00", b"x" * 8193):
            self.assertEqual(check(attributes=props).code, "SCHEMA_MISMATCH")

    def test_explicit_hints_and_codes(self):
        for encoding in ("cp950", "utf-8"):
            for msg, expected in (("權限不足", "ACCESS_HINT"), ("參數錯誤", "INPUT_HINT"),
                                  ("超過上限", "SERVICE_MESSAGE"), ("Access denied", "ACCESS_HINT"),
                                  ("Invalid parameter", "INPUT_HINT")):
                text = (msg + " PRIVATE").encode(encoding)
                props = b"RowCount=0\x01ErrCode=003\x01ErrMsg=" + text
                for result in (check(attributes=props), check(b"big5\n\x02records\x01" + props), check(text)):
                    self.assertEqual(result.code, expected)
                    self.assertNotIn("PRIVATE", result.summary() + repr(result))
        self.assertEqual(check(attributes=b"RowCount=0\x01ErrCode=17").code, "SERVICE_MESSAGE")
        self.assertEqual(check(attributes=b"RowCount=0\x01ErrCode=0000").code, "ZERO_ROWS")

    def test_disagreement_never_takes_raw_rows(self):
        row = sample("QINVF")
        for outcome in (check(attributes=b"RowCount=1"), check(raw=table(row)),
                        check(records=[row], columns=len(row)),
                        check(raw=table(row), records=[row], columns=len(row))):
            self.assertEqual(outcome.code, "COUNT_MISMATCH")
            self.assertIsNone(outcome.values)

    def test_positive_control_and_mismatched_account(self):
        for task in FOREIGN:
            for change, code in (({}, "PARSED"), ({"ACNO": b"00002"}, "ROW_REJECTED"),
                                 ({"MSG": b"invalid date"}, "INPUT_HINT"), ({"ERRORCODE": b"19"}, "SERVICE_MESSAGE")):
                row = {**sample(task), **change}
                value = assess(task, ACCOUNT, OPTIONS.get(task, Filters()), tables=1, attributes=b"RowCount=1",
                               names=tuple(reversed(row)), columns=len(row), records=[row], raw=table(row))
                self.assertEqual(value.code, code)
                self.assertEqual(bool(value.values), code == "PARSED")
                self.assertNotRegex(repr(value), "DEMO|00001|00002|TEST|USD|1234.56")

    def test_history_compares_dates_in_both_representations(self):
        row = sample("QHOIF")
        def run(sdk, wire, day="2026-01-02"):
            return assess("QHOIF", ACCOUNT, Filters(start=day, end=day), tables=1, attributes=b"RowCount=1",
                          columns=len(sdk), records=[sdk], raw=table(wire), names=tuple(sdk))
        self.assertEqual(run(row, row).scope, ("in", "out", "out"))
        self.assertEqual(run(row, row, "2026-01-05").scope, ("out", "in", "in"))
        self.assertEqual(run(row, row, "2026-01-03").code, "DATE_MISMATCH")
        self.assertIsNone(run(row, row, "2026-01-03").values)
        for key in ("TRDDT", "OSTRDDT", "ORDDT"):
            changed = {**row, key: b"2026/01/04"}
            self.assertEqual(run(row, changed).code, "DATE_MISMATCH")
        row.pop("ORDDT")
        self.assertEqual(run(row, row).scope, ("in", "out", "NA"))
        self.assertNotIn("2026-", run(row, row).summary())

    def test_history_does_not_filter_by_data_date(self):
        one = dict(sample("QHOIF"), ORDDT=b"2026/02/01")
        two = dict(one, OSTRDDT=b"2026/01/01")
        raw = table(one).replace(b"RowCount=1", b"RowCount=2") + b"\x01".join(two.values()) + b"\n"
        outcome = assess("QHOIF", ACCOUNT, OPTIONS["QHOIF"], tables=1, attributes=b"RowCount=2",
                         columns=len(one), records=[one, two], raw=raw)
        self.assertEqual(outcome.code, "PARSED")
        self.assertEqual(len(outcome.values), 2)
        self.assertEqual(outcome.date_summary(), "TRDDT=in OSTRDDT=mixed ORDDT=out")
        wire_only = assess("QHOIF", ACCOUNT, OPTIONS["QHOIF"], tables=0, attributes=b"",
                           columns=0, records=None, raw=raw)
        self.assertEqual(wire_only.values, outcome.values)
        self.assertEqual(wire_only.scope, outcome.scope)
