"""無網路、無 DLL、無帳密的唯讀邏輯測試。"""

import ast
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import patch

from live.common import Events, Problem, Timeout, choose
from live.mdc import available, display_values, quote_values
from live.records import project, raw_table, read_account, request
from live.sdk import verified_files
from live.sor import accounts
from live.worker import operate

ROOT = Path(__file__).resolve().parents[1]
ACCOUNT = read_account("DEMO-00001-")
BALANCE = {"ACNO": b"00001", "MCODE": b"NTX", "BALN": b"0.00"}


class ReadOnlyTest(unittest.TestCase):
    def test_only_query_message(self):
        calls = []
        for file in [*(ROOT / "live").glob("*.py"), *(ROOT / "maclab").glob("*.py")]:
            tree = ast.parse(file.read_text(encoding="utf-8"))
            calls.extend(node for node in ast.walk(tree) if isinstance(node, ast.Call)
                         and isinstance(node.func, ast.Attribute)
                         and (node.func.attr.startswith("CSorClient_Send")
                              or node.func.attr.startswith("CSorFlowCtrlSender_Send")
                              or node.func.attr in {"send_order", "send_orders", "CSorClient_ChgPass"}))
        self.assertEqual([node.func.attr for node in calls], ["CSorClient_SendSorRequest"])
        self.assertEqual(ast.literal_eval(calls[0].args[1]), 0x80)

    def test_query_payload(self):
        self.assertEqual(request(ACCOUNT, "QBal", 1).split(b"\x01"),
                         [b"-----1", b"QBal", b"bkno=DEMO", b"ivac=00001", b"subac=", b"MCODE=NTX"])
        self.assertTrue(request(ACCOUNT, "QINV", 2).endswith(b"QSUM=Y"))

    def test_reject_other_tasks(self):
        for task in ("TwfNew", "FrfNew", "QBal\x01bad", "QINVF ", "QmgCommInfo", "", "0x81"):
            with self.assertRaises(Problem):
                request(ACCOUNT, task, 1)

    def test_account_format(self):
        for item in ("", "a-1234-b-c", "A-1234\x01extra", "A-1234\n", "A-*"):
            with self.assertRaises(Problem):
                read_account(item)
        self.assertNotIn("00001", ACCOUNT.masked())
        self.assertEqual(repr(ACCOUNT), "<Account redacted>")
        self.assertEqual(str(read_account("DEMO-00002-ABC")), repr(ACCOUNT))

    def test_account_market(self):
        rows = [{"MKT": b"8", "ACNO": b"DEMO-00001"},
                {"MKT": b"2", "ACNO": b"DEMO-00002", "APIOK": b"N"},
                {"MKT": b"10", "ACNO": b"DEMO-00003"}]
        self.assertEqual(accounts(rows), [read_account("DEMO-00003")])

    def test_explicit_selection(self):
        for value in ("0", "", "-1", "3"):
            with patch("builtins.input", return_value=value), self.assertRaises(Problem):
                choose(2, "")

    def test_balance_identity(self):
        self.assertEqual(project([BALANCE], "QBal", ACCOUNT), [{"MCODE": "NTX", "BALN": "0.00"}])
        for key, value in (("ACNO", b"00004"), ("BKNO", b"OTHER"), ("ERRMSG", b"denied"),
                           ("ERRCODE", b"1"), ("MCODE", b"USX"), ("BALN", b"NaN"),
                           ("TASKID", b"QINV")):
            with self.assertRaises(Problem):
                project([{**BALANCE, key: value}], "QBal", ACCOUNT)

    def test_positions(self):
        self.assertEqual(project([{"SYMB": b"SIM", "SIDE": b"B", "OQTY": b"3"}],
                                 "QINV", ACCOUNT)[0]["OQTY"], "3")
        for rows in ([], [{"OQTY": b"3"}], [{"SYMB": b"SIM", "SIDE": b"S", "DQTY": b"1"}]):
            with self.assertRaises(Problem):
                project(rows, "QINV", ACCOUNT)

    def test_raw(self):
        data = b"status\r\n\x03ACNO\x01MCODE\x01BALN\r\n00001\x01NTX\x010.00\r\n"
        self.assertEqual(raw_table(data), [BALANCE])
        for raw in (b"", b"status", data + b"bad", data.replace(b"BALN", b"MCODE")):
            with self.assertRaises(Problem):
                raw_table(raw)

    def test_incomplete_position_response_is_never_a_partial_success(self):
        from lab.mapping import task_rows
        row = {"SYMB": b"SIM", "SIDE": b"B", "OQTY": b"3", "MSG": b" "}
        self.assertEqual(project([row], "QINV", ACCOUNT)[0]["OQTY"], "3")
        raw = b"\x03SYMB\x01SIDE\x01OQTY\x01MSG\nSIM\x01B\x013\x01partial"
        for rows in ([row, dict(row, MSG=b"partial")], raw_table(raw)):
            with self.assertRaisesRegex(Problem, "UNKNOWN") as err:
                project(rows, "QINV", ACCOUNT)
            self.assertNotIn("partial", str(err.exception))
        for msg in ("partial", None, 0):
            self.assertIsNone(task_rows("QINV", ["OQTY", "MSG"], [["3", msg]]))
        self.assertEqual(task_rows("QINV", ["OQTY", "MSG"], [["3", " "]]), [{"OQTY": "3"}])

    def test_wrong_package(self):
        with TemporaryDirectory() as root:
            package = Path(root) / "api.zip"
            package.write_bytes(b"unrecognized")
            for path in (package, Path(root)):
                with self.assertRaises(Problem):
                    verified_files(path)


class QuoteTest(unittest.TestCase):
    def test_contract_filter(self):
        rows = [Obj(ExchangeAbbr=b"TAIFEX", CommRootAbbr=b"TXF", Code=code,
                    LastTradingday=end, ExpireDate=end, CreateDate=0)
                for code, end in [(b"OLD", 20210101), (b"SIM.01", 20260130),
                                  (b"*", 20260130), (b"X\tY", 20260130),
                                  (b"INVALID", 20260230), (b"BLANK", 0)]]
        reply = Obj(Commodity=rows, CommodityCount=len(rows), ErrorCode=0)
        self.assertEqual(available(reply, b"TXF", 20260102), [(20260130, b"SIM.01")])
        with self.assertRaises(Problem):
            available(reply, b"OTHER", 20260102)
        reply.ErrorCode = -9
        with self.assertRaises(Problem):
            available(reply, b"TXF", 20260102)

    def test_deal_mask(self):
        self.assertEqual(quote_values(Obj(Deal=None)), ({}, set()))
        deal = Obj(_flag=Obj(Exist=0x400, Update=0x400), TotalVolume=100)
        self.assertEqual(quote_values(Obj(Deal=[deal])), ({"TotalVolume": 100}, {"TotalVolume"}))
        self.assertNotIn("100", display_values({"TotalVolume": 100}, False))

    def test_no_credentials_on_probe(self):
        with patch("live.worker.Market") as market, patch("live.worker.Ledger") as ledger:
            with redirect_stdout(StringIO()):
                self.assertEqual(operate({}, {}, "probe", 30, "both", False, False, b"TXF", 3), 0)
            for cls in [market, ledger]:
                scope = cls.return_value.session.return_value
                scope.__enter__.return_value.login.assert_not_called()
                scope.__exit__.assert_called_once()

    def test_login_only(self):
        with patch("live.worker.Market") as market, patch("live.worker.Ledger") as ledger:
            with redirect_stdout(StringIO()):
                operate({}, {}, "both", 30, "both", True, False, b"TXF", 3)
            for cls in [market, ledger]:
                scope = cls.return_value.session.return_value
                scope.__enter__.return_value.login.assert_called_once()
                scope.__enter__.return_value.watch.assert_not_called()
                scope.__enter__.return_value.query_selected.assert_not_called()
                scope.__exit__.assert_called_once()

    def test_timeout_and_error_redaction(self):
        events = Events()
        with self.assertRaises(Timeout):
            events.wait(0, "等待測試")

        def failure():
            raise RuntimeError("sensitive-data")

        events.guarded(failure)()
        with self.assertRaises(Problem) as ctx:
            events.check()
        self.assertNotIn("sensitive-data", str(ctx.exception))
