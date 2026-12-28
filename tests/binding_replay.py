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


def declarations(files, name):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / name
        path.write_bytes(files[name])
        with patch.object(ct.cdll, "LoadLibrary", return_value=Mock()):
            return runpy.run_path(str(path))


def fake_market(m):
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
    api.CSorProperties_Name.side_effect = lambda ref: (b"mkt", b"acno")[ref._obj.Impl_ - 1]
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
        api.CSorTaskResult_OrigResult.return_value = {
            b"QBal": b"\x03ACNO\x01MCODE\x01BALN\n00001\x01NTX\x011234.56\n",
            b"QINV": b"\x03SYMB\x01SIDE\x01OQTY\nTEST\x01B\x013\n",
        }[task]
        handler().OnSorTaskResultEvent(client, None, ct.byref(reply))
        return True

    api.CSorClient_Connect.side_effect = connect
    api.CSorClient_SendSorRequest.side_effect = query
    return api


class BindingReplay(unittest.TestCase):
    def test_flow(self):
        files = verified_files(self.package)
        m = declarations(files, "PyMdcApiC.py")
        s = declarations(files, "PySorApiC.py")
        market, sor = fake_market(m), fake_sor(s)
        output = StringIO()
        synthetic = (b"demo.invalid:1", b"synthetic", b"example")
        with (patch("live.mdc.credentials", return_value=synthetic),
              patch("live.sor.credentials", return_value=synthetic),
              patch("builtins.input", return_value="1"), redirect_stdout(output)):
            result = operate(m, s, "both", 0.5, "both", False, False, b"TXF", 0)
        self.assertEqual(result, 0)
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


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("python -I tests/binding_replay.py PySor.zip")
    BindingReplay.package = Path(sys.argv.pop())
    unittest.main()
