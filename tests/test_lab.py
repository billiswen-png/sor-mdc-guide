import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from zipfile import ZipFile

from lab.mapping import deal_fields, task_rows
from lab.model import Feed, Inquiry, Order, SNAPSHOT, REALTIME, LAST_RECORD
from tests.fixtures.scenarios import PRODUCT, TRACKS
from lab.sdk import inspect_zip
from tests.fixtures.monitor import simulate


class MarketTest(unittest.TestCase):
    def setUp(self):
        self.feed = Feed(*PRODUCT)
        self.feed.connection(20)
        self.feed.subscribe()
        self.deal = dict(Date="D1", Time=93000, LastPrice=50, Volume=1, TotalVolume=101)
        self.feed.change(*PRODUCT, SNAPSHOT | LAST_RECORD, {"TotalVolume": 100}, set())

    def test_ready(self):
        for state in (1, 2, 3, 5, 6, 30, 31, 32, 33):
            self.feed.connection(state)
            with self.assertRaises(ValueError):
                self.feed.request(1)

    def test_matching(self):
        f = self.feed
        f.unsubscribe()
        f.request(7)
        self.assertEqual(f.response(6, *PRODUCT, 0, 1), "UNMATCHED")
        with self.assertRaises(ValueError):
            f.request(8)
        self.assertEqual(f.response(7, *PRODUCT, 0, 1), "SNAPSHOT")
        self.assertEqual(f.response(7, *PRODUCT, 0, 1), "UNMATCHED")

    def test_empty_or_denied(self):
        self.feed.unsubscribe()
        for index, (exchange, symbol, error, count) in enumerate([
            (*PRODUCT, 0, 0), (*PRODUCT, -9, 1), ("X", "Y", 0, 1)], start=1):
            self.feed.request(index)
            self.assertEqual(self.feed.response(index, exchange, symbol, error, count), "UNKNOWN")

    def test_flags(self):
        fields, changed = deal_fields(0x607, 0x400, self.deal)
        self.assertEqual(fields, self.deal)
        self.assertEqual(changed, {"TotalVolume"})
        self.assertEqual(deal_fields(0x200, 0x200, self.deal), ({"Volume": 1}, {"Volume"}))

    def test_baseline(self):
        self.assertEqual(self.feed.updates, 0)
        self.assertEqual(self.feed.change(*PRODUCT, REALTIME, self.deal, set()), "NO_TRADE")

    def test_repeat(self):
        for expected in ("TRADE_UPDATE", "DUPLICATE"):
            actual = self.feed.change(*PRODUCT, REALTIME | LAST_RECORD, self.deal, {"TotalVolume"})
            self.assertEqual(actual, expected)
        self.assertEqual(self.feed.updates, 1)

    def test_reset(self):
        self.deal["TotalVolume"] = 2
        self.assertEqual(self.feed.change(*PRODUCT, REALTIME, self.deal, {"TotalVolume"}), "UNKNOWN")
        self.assertIsNone(self.feed.baseline)

    def test_missing_price(self):
        fields, changed = deal_fields(0x603, 0x400, self.deal)
        self.assertEqual(self.feed.change(*PRODUCT, REALTIME, fields, changed), "UNKNOWN")

    def test_wrong_symbol(self):
        self.assertEqual(self.feed.change("X", "Z", REALTIME, self.deal, {"TotalVolume"}), "UNMATCHED")
        self.assertEqual(self.feed.baseline, 100)

    def test_disconnect(self):
        self.feed.connection(32)
        self.assertFalse(self.feed.active)
        self.assertIsNone(self.feed.baseline)
        self.assertEqual(self.feed.change(*PRODUCT, REALTIME, self.deal, {"TotalVolume"}), "UNMATCHED")


class AccountTest(unittest.TestCase):
    def setUp(self):
        self.query = Inquiry(ready=True)

    def test_projection(self):
        data = task_rows("QBal", ["BALN", "ACNO", "MCODE"], [["0", "DEMO", "NTX"]])
        self.assertEqual(data, [{"MCODE": "NTX", "BALN": "0"}])

    def test_duplicate_or_short_column(self):
        self.assertIsNone(task_rows("QINV", ["OQTY", "OQTY"], [["1", "2"]]))
        self.assertIsNone(task_rows("QINV", ["OQTY", "SIDE"], [["1"]]))
        self.assertIsNone(task_rows("QINV", ["DQTY"], [["1"]]))

    def test_allow_list_and_serial(self):
        with self.assertRaises(ValueError):
            self.query.begin(1, "TwfNew")
        self.query.begin(1, "QBal")
        with self.assertRaises(ValueError):
            self.query.begin(2, "QINV")

    def test_mismatch(self):
        self.query.begin(2, "QINV")
        self.assertEqual(self.query.finish(2, "QBal", ok=True, rows=None), "UNMATCHED")
        self.assertEqual(self.query.finish(1, "QINV", ok=True, rows=None), "UNMATCHED")
        self.assertEqual(self.query.status, "PENDING")

    def test_zero_is_a_number(self):
        self.query.begin(1, "QBal")
        result = self.query.finish(1, "QBal", ok=True, rows=[{"MCODE": "NTX", "BALN": "0"}])
        self.assertEqual(result, "PARSED")

    def test_unreadable(self):
        for seq, rows in enumerate([None, [], [{}], [{"OQTY": "NaN"}], [{"OQTY": "-1"}],
                                    [{"OQTY": "1.5"}], [{"OQTY": "?"}]], start=1):
            self.query.begin(seq, "QINV")
            self.assertEqual(self.query.finish(seq, "QINV", ok=True, rows=rows), "UNKNOWN")

    def test_failed_task(self):
        self.query.begin(1, "QINV")
        result = self.query.finish(1, "QINV", ok=False, rows=[{"OQTY": "0"}])
        self.assertEqual(result, "UNKNOWN")

    def test_wrong_currency(self):
        self.query.begin(1, "QBal")
        result = self.query.finish(1, "QBal", ok=True, rows=[{"MCODE": "USX", "BALN": "0"}])
        self.assertEqual(result, "UNKNOWN")

    def test_disconnect(self):
        self.query.begin(1, "QBal")
        self.query.disconnect()
        self.assertIsNone(self.query.pending)
        with self.assertRaises(ValueError):
            self.query.begin(2, "QINV")


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.order = Order("A", 2)
        self.order.ack(True)

    def test_ack_only(self):
        self.assertEqual((self.order.state, self.order.filled), ("ACKED", 0))

    def test_rejection(self):
        order = Order("B", 1)
        order.ack(False)
        self.assertEqual(order.state, "REJECTED")

    def test_out_of_order(self):
        self.assertEqual(self.order.fill("A", "F1", 1), "RECONCILE")

    def test_duplicate(self):
        self.order.confirm()
        self.assertEqual(self.order.fill("A", "F1", 1), "PARTIAL")
        self.assertEqual(self.order.fill("A", "F1", 1), "DUPLICATE")
        self.assertEqual(self.order.filled, 1)
        self.assertEqual(self.order.fill("A", "F2", 1), "FILLED")

    def test_conflicting_id(self):
        self.order.confirm()
        self.order.fill("A", "F1", 1)
        self.assertEqual(self.order.fill("A", "F1", 2), "RECONCILE")
        self.assertEqual(self.order.filled, 1)

    def test_overfill(self):
        self.order.confirm()
        self.assertEqual(self.order.fill("A", "F1", 3), "RECONCILE")
        self.assertEqual(self.order.filled, 0)

    def test_unrelated(self):
        self.order.confirm()
        self.assertEqual(self.order.fill("B", "F1", 1), "UNMATCHED")
        self.assertEqual(self.order.filled, 0)


class CourseTest(unittest.TestCase):
    def test_outcomes(self):
        for track, expected in zip(TRACKS.values(), ["TRADE_UPDATE", "UNKNOWN", "FILLED"], strict=True):
            steps = list(track())
            self.assertEqual(len(steps), 6)
            self.assertEqual(steps[-1][0], expected)

    def test_integration(self):
        self.assertEqual(list(simulate()), [
            ("TRADE_UPDATE", "UNKNOWN", "ACKED", 0),
            ("TRADE_UPDATE", "PARSED", "PARTIAL", 1),
            ("STALE", "UNKNOWN", "RECONCILE", 1),
        ])

    def test_invalid_zip(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "package.zip"
            self.assertEqual(inspect_zip(path)[0], 2)
            path.write_bytes(b"broken")
            self.assertEqual(inspect_zip(path)[0], 2)
            with ZipFile(path, "w") as z:
                for name in ["PyMdcClient.py", "PySorClient.py", "PySorConsole.py",
                             "libMDCApi.dll", "SorApi.dll"]:
                    z.writestr(name, "raise RuntimeError")
            self.assertEqual(inspect_zip(path)[0], 1)
