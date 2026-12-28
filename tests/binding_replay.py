"""用通過指紋核對的官方 ctypes 宣告走過合成回呼。禁用 DLL 載入和真實登入。"""

from contextlib import redirect_stdout
import ctypes as ct
from io import StringIO
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from live.sdk import verified_files
from live.worker import operate
from live.common import Problem
from live.foreign import FOREIGN, Filters
from tests.fixtures.foreign import OPTIONS, sample
from live.usage import Allowance, assign, today
from tests.fixtures.native import replay
from bars.native import History


def declarations(files, name):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / name
        path.write_bytes(files[name])
        with patch.object(ct.cdll, "LoadLibrary", return_value=Mock()):
            return runpy.run_path(str(path))


def fake_market(m):
    m["allowance"] = Allowance(today()+"/4")
    api = m["mdc_api"]
    api.mdca_file_version.return_value = b"0.9.14.8"
    api.mdca_log_flag.return_value = 0
    api.mdca_connection_create.return_value = 11
    api.mdca_quotation_unsubscribe.return_value = 0

    def listener():
        return api.mdca_connection_create.call_args.args[0]._obj

    def start(handle, *args):
        for state in (3, 5, 20):
            listener().connection_state(handle, state, None)
        return 0

    def catalog(handle, rid, exchange, root, code):
        item = m["MdcsCommodity"](ExchangeAbbr=exchange, CommRootAbbr=root,
                                  Code=b"SIM.01", LastTradingday=20990101)
        response = m["MdcsCommodityResponse"](CommodityCount=1, Commodity=ct.pointer(item))
        listener().commodity_response(handle, rid, ct.byref(response))
        return 0

    def quote(exchange, symbol, total):
        deal = m["MdcsQuoteDeal"](Date=20260101, Time=90000, LastPrice=45.125,
                                  Volume=2, TotalVolume=total)
        deal._flag.Exist = 0x607
        deal._flag.Update = 0x400
        return m["MdcsQuotation"](Exchange=exchange, Commodity=symbol, Deal=ct.pointer(deal))

    def snapshot(handle, rid, exchange, symbol):
        q = quote(exchange, symbol, 100)
        response = m["MdcsQuotationResponse"](QuotationCount=1, Quotation=ct.pointer(q))
        listener().quotation_response(handle, rid, ct.byref(response))
        return 0

    def subscribe(handle, exchange, symbol, flag):
        for flags, total in ((0x10001, 100), (0x10002, 102)):
            q = quote(exchange, symbol, total)
            listener().quotation_change(handle, ct.byref(q), flags)
        return 0

    api.mdca_connection_start.side_effect = start
    api.mdca_commodity_request.side_effect = catalog
    api.mdca_quotation_request.side_effect = snapshot
    api.mdca_quotation_subscribe.side_effect = subscribe
    return api


def fake_sor(s):
    s["allowance"] = Allowance(today()+"/3")
    api = s["sor_api"]
    api.CSorClient_Create.return_value = s["CSorClient"](1)
    api.CSorClient_State.return_value = 3
    api.CSorClient_SgnResult.return_value = s["CSorTaskResult"](1)
    api.CSorTaskResult_NameTable.side_effect = lambda ref, name: s["CSorTable"](1 if name == b"Accs" else 2)
    api.CSorTable_Fields.return_value = s["CSorFields"](1)
    api.CSorFields_Count.return_value = 2
    api.CSorTable_RecordsCount.side_effect = lambda ref: 1 if ref._obj.Impl_ == 1 else 0
    api.CSorFields_IndexField.side_effect = lambda ref, index: s["CSorField"](index + 1)
    api.CSorField_Properties.side_effect = lambda ref: s["CSorProperties"](ref._obj.Impl_)
    api.CSorTaskResult_TableCount.return_value = 1
    api.CSorTable_Properties.return_value = s["CSorProperties"](90)
    api.CSorProperties_ToString.return_value = b""
    api.CSorProperties_Name.side_effect = lambda ref: (
        b"records" if ref._obj.Impl_ == 90 else (b"mkt", b"acno")[ref._obj.Impl_ - 1])
    api.CSorTable_RecordIndexField.side_effect = lambda ref, i, j: (b"2", b"DEMO-00001")[j]

    def handler():
        return api.CSorClient_Create.call_args.args[0]._obj

    def connect(client, *args):
        handler().OnSorConnectEvent(client, None, None)
        handler().OnSorApReadyEvent(client, None)
        return True

    def query(client, code, buf, size):
        key, task, *_ = buf.raw[:size].split(b"\x01")
        reply = s["CSorTaskResult"](2)
        api.CSorTaskResult_WorkID.return_value = b"expired"
        handler().OnSorTaskResultEvent(client, None, ct.byref(reply))
        api.CSorTaskResult_WorkID.return_value = key[5:]
        if task.decode("ascii") in FOREIGN:
            record = sample(task.decode("ascii"))
            header = b"\x01".join(k.encode("ascii") for k in record)
            raw = b"\x03" + header + b"\n" + b"\x01".join(record.values()) + b"\n"
        else:
            raw = {
                b"QBal": b"\x03ACNO\x01MCODE\x01BALN\n00001\x01NTX\x011234.56\n",
                b"QINV": b"\x03SYMB\x01SIDE\x01OQTY\nTEST\x01B\x013\n",
            }[task]
        api.CSorTaskResult_OrigResult.return_value = s.get("raw_override", raw)
        handler().OnSorTaskResultEvent(client, None, ct.byref(reply))
        return True

    api.CSorClient_Connect.side_effect = connect
    api.CSorClient_SendSorRequest.side_effect = query
    return api


class BindingReplay(unittest.TestCase):
    def setUp(self):
        files = verified_files(self.package)
        self.m = declarations(files, "PyMdcApiC.py")
        self.s = declarations(files, "PySorApiC.py")
        self.market = fake_market(self.m)
        self.sor = fake_sor(self.s)

    def test_native_candles(self):
        self.assertEqual(replay(self.m), (104 if self.m.get("linux_version") else 100, 100))
        market = History(self.m, b"TXF")
        api = self.market

        def reply(handle, args):
            data = market.candle(Date=20260105, Time=90100000, OpenPrice=101,
                                 HighestPrice=105, LowestPrice=99, ClosePrice=102,
                                 TotalVolume=7, Status=0x25)
            result = market.reply(RespDataType=3, pData=ct.addressof(data), Count=1)
            market.listener.history_response(handle, args, ct.byref(result))
            return 0

        api.mdca_history_request.side_effect = reply
        from threading import Event
        stop, received = Event(), []

        def consume(tag, payload):
            if tag == "rows":
                received.extend(payload)
                stop.set()

        with redirect_stdout(StringIO()), market.session():
            items = market.catalog_for((b"demo.invalid:1", b"demo", b"fake"))
            self.assertEqual(items, [(20990101, "SIM.01")])
            market.stream(b"SIM.01", 1767574800, 1767574860, 0, consume, stop)
        self.assertEqual(received, [[20260105, 90100000, 101, 105, 99, 102, 7, 0x25]])
        api.mdca_history_unsubscribe.assert_not_called()

    def test_flow(self):
        market, sor = self.market, self.sor
        assign(today() + "/7", self.m, self.s)
        output = StringIO()
        synthetic = (b"demo.invalid:1", b"synthetic", b"example")
        with (patch("live.mdc.credentials", return_value=synthetic),
              patch("live.sor.credentials", return_value=synthetic),
              patch("builtins.input", return_value="1"), redirect_stdout(output)):
            result = operate(self.m, self.s, "both", 0.5, "both", False, False, b"TXF", 0)
        self.assertEqual(result, 0)
        self.assertIs(self.m["allowance"], self.s["allowance"])
        self.assertEqual(self.s["allowance"].left, 0)
        for label in ("TRADE_UPDATE", "QBal PARSED", "QINV PARSED"):
            self.assertIn(label, output.getvalue())
        for value in ("1234.56", "45.125", "DEMO-00001", "synthetic"):
            self.assertNotIn(value, output.getvalue())
        self.assertEqual([call.args[1] for call in sor.CSorClient_SendSorRequest.call_args_list],
                         [0x80, 0x80])
        market.mdca_quotation_unsubscribe.assert_called_once_with(11, b"TAIFEX", b"SIM.01", 1)
        market.mdca_connection_close.assert_called_once()
        market.mdca_terminal.assert_called_once()
        sor.CSorClient_Disconnect.assert_called_once()
        sor.CSorClient_Delete.assert_called_once()

    def test_interrupt_during_subscription(self):
        self.market.mdca_quotation_subscribe.side_effect = KeyboardInterrupt
        with (patch("live.mdc.credentials", return_value=(b"", b"", b"")),
              patch("builtins.input", return_value="1"), redirect_stdout(StringIO()),
              self.assertRaises(KeyboardInterrupt)):
            operate(self.m, self.s, "both", 1, "both", False, False, b"TXF", 0)
        self.market.mdca_quotation_unsubscribe.assert_called_once()
        self.market.mdca_connection_close.assert_called_once()
        self.market.mdca_terminal.assert_called_once()
        self.sor.CSorClient_Connect.assert_not_called()

    def test_structured_reply_checks_selected_account(self):
        api = self.sor
        # 登入表與結果表的欄位順序不同。回覆的帳號也刻意不相符。
        api.CSorTable_Fields.side_effect = lambda tab: self.s["CSorFields"](tab._obj.Impl_)
        api.CSorFields_Count.side_effect = lambda ref: 2 if ref._obj.Impl_ == 1 else 3
        api.CSorFields_IndexField.side_effect = lambda ref, i: self.s["CSorField"](ref._obj.Impl_ * 10 + i)
        names = {10: b"mkt", 11: b"acno", 20: b"BALN", 21: b"MCODE", 22: b"ACNO"}
        api.CSorProperties_Name.side_effect = lambda ref: names[ref._obj.Impl_]
        api.CSorTable_RecordsCount.side_effect = None
        api.CSorTable_RecordsCount.return_value = 1
        cells = {1: [b"2", b"DEMO-00001"], 2: [b"4567.89", b"NTX", b"00002"]}
        api.CSorTable_RecordIndexField.side_effect = lambda ref, i, j: cells[ref._obj.Impl_][j]
        for account, code in [(b"00002", 3), (b"00001", 0)]:
            self.s["allowance"] = Allowance(today() + "/2")
            cells[2][2] = account
            output = StringIO()
            with (patch("live.sor.credentials", return_value=(b"", b"", b"")),
                  patch("builtins.input", return_value="1"), redirect_stdout(output)):
                status = operate(self.m, self.s, "sor", 1, "QBal", False, True, b"TXF", 0)
            self.assertEqual(status, code)
            self.assertEqual("4567.89" in output.getvalue(), code == 0)
        api.CSorTaskResult_OrigResult.assert_not_called()

    def test_foreign_task_replay(self):
        api = self.sor
        api.CSorTaskResult_TableCount.return_value = 0
        api.CSorTaskResult_NameTable.side_effect = lambda ref, name: self.s["CSorTable"](1 if name == b"Accs" else 0)
        api.CSorTable_RecordIndexField.side_effect = lambda ref, i, j: (b"8", b"DEMO-00001")[j]
        for task in FOREIGN:
            assign(today() + "/2", self.s)
            api.CSorClient_SendSorRequest.reset_mock()
            output = StringIO()
            with (self.subTest(task=task), patch("live.sor.credentials", return_value=(b"", b"", b"")),
                  patch("builtins.input", return_value="1"), redirect_stdout(output)):
                self.assertEqual(operate(None, self.s, "sor", 1, task, False, False, b"TXF", 3,
                                         OPTIONS.get(task, Filters())), 0)
                self.assertIn(task + " PARSED", output.getvalue())
                self.assertNotRegex(output.getvalue(), "1234.56|TEST|DEMO|00001|12.50")
                api.CSorClient_SendSorRequest.assert_called_once()
                _, code, buf, size = api.CSorClient_SendSorRequest.call_args.args
                self.assertEqual(code, 0x80)
                self.assertEqual(buf.raw[:size].split(b"\x01")[1], task.encode())
                self.assertEqual(self.s["allowance"].left, 0)
        self.market.mdca_connection_start.assert_not_called()

    def test_foreign_structured_multi_account(self):
        api = self.sor
        api.CSorTable_Fields.side_effect = lambda ref: self.s["CSorFields"](ref._obj.Impl_)
        api.CSorFields_IndexField.side_effect = lambda ref, i: self.s["CSorField"](ref._obj.Impl_ * 100 + i)
        api.CSorTable_RecordsCount.side_effect = lambda ref: len(records[ref._obj.Impl_])
        api.CSorFields_Count.side_effect = lambda ref: len(columns[ref._obj.Impl_])

        def name(ref):
            if ref._obj.Impl_ == 90:
                return b"records"
            t, i = divmod(ref._obj.Impl_, 100)
            return columns[t][i].lower().encode()

        def value(ref, i, j):
            t = ref._obj.Impl_
            return records[t][i][columns[t][j]]

        api.CSorProperties_Name.side_effect = name
        api.CSorTable_RecordIndexField.side_effect = value
        approved = [
            {"MKT": b"2", "ACNO": b"DEMO-00003"},
            {"MKT": b"8", "ACNO": b"DEMO-00002"},
            {"MKT": b"10", "ACNO": b"DEMO-00001"},
        ]
        for task in FOREIGN:
            row = dict(sample(task), ORDNO=b"private", OPERATOR=b"private")
            self.s["raw_override"] = (b"big5\n\x02records\x04RowCount=1\n\x03"
                                      + b"\x01".join(k.encode() for k in row) + b"\n"
                                      + b"\x01".join(row.values()) + b"\n")
            api.CSorProperties_ToString.return_value = b"\x01RowCount=1"
            records = {1: approved, 2: [row]}
            columns = {1: ["ACNO", "MKT"], 2: list(reversed(row))}
            for chosen, expected in [("1", 3), ("2", 0)]:
                with self.subTest(task=task, chosen=chosen):
                    assign(today() + "/2", self.s)
                    output = StringIO()
                    with (patch("live.sor.credentials", return_value=(b"", b"", b"")),
                          patch("builtins.input", return_value=chosen), redirect_stdout(output)):
                        status = operate(None, self.s, "sor", 1, task, False, True, b"TXF", 3,
                                         OPTIONS.get(task, Filters()))
                    self.assertEqual(status, expected)
                    _, code, buf, size = api.CSorClient_SendSorRequest.call_args.args
                    self.assertEqual(code, 0x80)
                    number = b"00002" if chosen == "1" else b"00001"
                    self.assertIn(b"ivac=" + number, buf.raw[:size].lower().split(b"\x01"))
                    self.assertEqual("CURRENCY=USD" in output.getvalue(), expected == 0)
                    self.assertEqual("UNKNOWN" in output.getvalue(), expected != 0)
                    self.assertNotRegex(output.getvalue(), "private|DEMO|00001|00002")
        self.assertEqual(api.CSorTaskResult_OrigResult.call_count, 2 * len(FOREIGN))

    def test_download_only_history_in_order(self):
        from reconcile.worker import serve
        api = self.sor
        api.CSorTable_RecordIndexField.side_effect = lambda ref, i, j: (b"10", b"DEMO-00001")[j]
        api.CSorTable_Fields.side_effect = lambda tab: self.s["CSorFields"](tab._obj.Impl_)
        api.CSorFields_Count.side_effect = lambda ref: 2 if ref._obj.Impl_ == 1 else 0
        api.CSorProperties_ToString.return_value = b"\x01RowCount=0"
        self.s["raw_override"] = b"big5\n\x02records\x04RowCount=0\n"
        periods = [["2026-01-02", "2026-01-03"], ["2026-01-04", "2026-01-05"]]
        stream = iter([[["a", "b", "c"], ["x", "x", "x"], "ab"*32, periods, ""], 0,
                       ["next", 1], ["next", 2]])
        events = []
        assign(today() + "/3", self.s)
        with patch("reconcile.worker.time.sleep") as sleep:
            serve(self.s, stream.__next__, lambda a, b: events.append((a, b)))
            self.assertIn(((5,), {}), sleep.call_args_list)
        self.assertEqual([v for k, v in events if k == "end"], [1, 2])
        self.assertEqual([v[3] for k, v in events if k == "segment"], ["ZERO_ROWS"]*2)
        self.assertEqual(api.CSorClient_SendSorRequest.call_count, 2)
        for call in api.CSorClient_SendSorRequest.call_args_list:
            _, code, buf, size = call.args
            self.assertEqual((code, buf.raw[:size].split(b"\x01")[1]), (0x80, b"QHOIF"))
        self.assertEqual(self.s["allowance"].left, 0)

    def test_foreign_empty_untyped_table_is_unknown(self):
        api = self.sor
        self.s["raw_override"] = b"big5\n\x02records\n"
        api.CSorTable_RecordIndexField.side_effect = lambda ref, i, j: (b"8", b"DEMO-00001")[j]
        api.CSorTable_Fields.side_effect = lambda tab: self.s["CSorFields"](tab._obj.Impl_)
        api.CSorFields_Count.side_effect = lambda ref: 2 if ref._obj.Impl_ == 1 else 0
        output = StringIO()
        with (patch("live.sor.credentials", return_value=(b"", b"", b"")),
              patch("builtins.input", return_value="1"), redirect_stdout(output)):
            status = operate(None, self.s, "sor", 1, "QINVF", False, True, b"TXF", 3)
        self.assertEqual(status, 3)
        self.assertIn("UNKNOWN | EMPTY_TABLE", output.getvalue())
        self.assertNotIn("PARSED", output.getvalue())
        api.CSorClient_SendSorRequest.assert_called_once()
        api.CSorTaskResult_OrigResult.assert_called_once()

    def test_diagnose_same_reply_no_retry(self):
        api = self.sor
        api.CSorTable_RecordIndexField.side_effect = lambda ref, i, j: (b"10", b"DEMO-00001")[j]
        api.CSorTable_Fields.side_effect = lambda tab: self.s["CSorFields"](tab._obj.Impl_)
        api.CSorFields_Count.side_effect = lambda ref: 2 if ref._obj.Impl_ == 1 else 0
        api.CSorProperties_ToString.return_value = b"\x01RowCount=0"
        for task in ("QINVF", "QOpnPosF", "QOIF", "QHOIF"):
            for tag, props in (("ZERO_ROWS", b"RowCount=0"), ("COUNT_MISMATCH", b"RowCount=1"),
                               ("ACCESS_HINT", b"RowCount=0\x01Msg=Permission denied PRIVATE")):
                api.reset_mock()
                assign(today() + "/2", self.s)
                self.s["raw_override"] = b"big5\n\x02records\x04" + props.replace(b"\x01", b"\x04") + b"\n"
                with (self.subTest(task=task, tag=tag), redirect_stdout(StringIO()) as output,
                      patch("live.sor.credentials", return_value=(b"", b"", b"")),
                      patch("builtins.input", return_value="1")):
                    status = operate(None, self.s, "sor", 1, task, False, False, b"TXF", 3,
                                     OPTIONS.get(task, Filters()), diagnose=True)
                    self.assertEqual(status, 3)
                    self.assertIn(f"DIAG {task} | WorkID=matched | {tag}", output.getvalue())
                    self.assertIn(f"{task} UNKNOWN | {tag}", output.getvalue())
                    self.assertNotRegex(output.getvalue(), "PARSED|PRIVATE|DEMO|00001|Permission denied")
                    self.assertEqual(self.s["allowance"].left, 0)
                    api.CSorClient_SendSorRequest.assert_called_once()
                    self.assertEqual(api.CSorClient_SendSorRequest.call_args.args[1], 0x80)
                    api.CSorTaskResult_OrigResult.assert_called_once()
                    api.CSorClient_Disconnect.assert_called_once()
                    api.CSorClient_Delete.assert_called_once()

    def test_history_scope_on_one_matched_reply(self):
        api = self.sor
        api.CSorTaskResult_TableCount.return_value = 0
        api.CSorTaskResult_NameTable.side_effect = lambda ref, name: self.s["CSorTable"](1 if name == b"Accs" else 0)
        api.CSorTable_RecordIndexField.side_effect = lambda ref, i, j: (b"8", b"DEMO-00001")[j]
        for day, status, code in (("2026-01-02", 0, "DATE_REVIEW"), ("2026-01-03", 3, "DATE_MISMATCH")):
            assign(today() + "/2", self.s)
            api.reset_mock()
            with (patch("live.sor.credentials", return_value=(b"", b"", b"")),
                  patch("builtins.input", return_value="1"), redirect_stdout(StringIO()) as output):
                self.assertEqual(operate(None, self.s, "sor", 1, "QHOIF", False, False, b"TXF", 3,
                                         Filters(start=day, end=day), diagnose=True), status)
            self.assertIn(code, output.getvalue())
            self.assertNotRegex(output.getvalue(), "DEMO|2026/|2026-|00001|12.50")
            self.assertEqual("QHOIF PARSED" in output.getvalue(), status == 0)
            api.CSorClient_SendSorRequest.assert_called_once()
            api.CSorClient_Disconnect.assert_called_once()

    def test_domestic_only_cannot_query_foreign(self):
        with (patch("live.sor.credentials", return_value=(b"", b"", b"")),
              patch("builtins.input", side_effect=AssertionError), redirect_stdout(StringIO()),
              self.assertRaises(Problem)):
            operate(None, self.s, "sor", 1, "QINVF", False, False, b"TXF", 3)
        self.sor.CSorClient_SendSorRequest.assert_not_called()
        self.sor.CSorClient_Disconnect.assert_called_once()

    def test_rejected_account_does_not_query(self):
        with (patch("live.sor.credentials", return_value=(b"", b"", b"")),
              patch("builtins.input", return_value="2"), redirect_stdout(StringIO()),
              self.assertRaises(Problem)):
            operate(self.m, self.s, "sor", 1, "both", False, False, b"TXF", 0)
        self.sor.CSorClient_SendSorRequest.assert_not_called()
        self.sor.CSorClient_Disconnect.assert_called_once()
        self.sor.CSorClient_Delete.assert_called_once()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("python -I tests/binding_replay.py PySor.zip")
    BindingReplay.package = Path(sys.argv.pop())
    unittest.main()
