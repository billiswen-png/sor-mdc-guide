"""Offline invariants only. The tests never load or start the broker SDK."""

from contextlib import redirect_stdout
import ctypes as c
from datetime import date, datetime
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from bars import native, store
from live.common import Problem, Timeout
from maclab.abi import HistoryRequest, HistoryResponse
from sormdc import postclose, recheck, verify
from sormdc.channel import Error
from sormdc.models import Contract, TZ
from tools.check_day import audit, coverage

DAY = date(2026, 12, 29)
LO = int(datetime(2026, 12, 29, 8, 45, tzinfo=TZ).timestamp())
HI = LO + 300 * 60
MID = HI - 44 * 60
END = HI - 60
CODE = "TXF.TEST"


def minute(key):
    day, clock = native.stamp(key + 60)
    return [day, clock, 10, 12, 9, 11, 7, 33 if key == END else 37]


def ticks(key):
    # Both trades in the same millisecond matter. Neither boundary guard
    # belongs to the result, even when the clock crosses an hour.
    return [[*native.stamp(key + offset), price, size, 37]
            for offset, price, size in ((-1, 99, 10), (0, 10, 1), (0, 12, 2),
                                        (13, 9, 1), (59, 11, 3), (60, 88, 12))]


class VerifyDay(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.src, self.dest = Path(folder.name) / "src", Path(folder.name) / "dest"
        self.path = self.src / "mdc.sqlite3"
        with store.database(self.src, "mdc", CODE) as book:
            book.start("day-follow", LO, None)
            with book.db:
                book.db.executemany("INSERT INTO minutes VALUES(?,?,?,?,?,?,?)",
                                    [(s, 10, 12, 9, 11, 8 if s == MID else 7,
                                      "CONFLICT" if s == MID else "CLOSED")
                                     for s in range(LO, END, 60)])
            book.finish("INCOMPLETE")
        self.before = self.path.read_bytes()
        self.calls = []
        self.frames = [minute(s) for s in range(LO, HI, 60)]
        for target, value in (("sormdc.recheck.time.time", HI + 120),
                              ("sormdc.verify.record", (DAY.isoformat(), 994))):
            change = patch(target, return_value=value)
            self.addCleanup(change.stop)
            change.start()
        change = patch.object(recheck, "Client")
        self.addCleanup(change.stop)
        self.client = change.start()
        self.api = self.client.return_value.__enter__.return_value
        self.api.mdc.contracts.return_value = [Contract("TXF", CODE, 20270120)]
        self.api.mdc._symbol.return_value = CODE
        self.api._send.side_effect = self.fetch

    def fetch(self, service, action, *, kind, symbol, start):
        self.assertEqual((service, action, symbol), ("mdc", "postclose", CODE))
        self.calls.append((kind, start))
        return ticks(start) if kind == "ticks" else self.frames

    def run_check(self):
        return recheck.recheck_day(self.src, self.dest, day=DAY)

    def test_published_only_after_exact_matches_and_close(self):
        result = self.run_check()
        self.assertEqual(result.verified, ("13:01", "13:44"))
        self.assertEqual(result.reconstructed, ("13:44",))
        self.assertEqual((result.matched, result.sdk_closed), (300, 299))
        self.assertEqual(self.calls, [("session", LO), ("extended", LO),
                                      ("ticks", MID), ("ticks", END)])
        self.assertEqual(audit(self.dest), ([300, 60, 20], 0))
        self.assertEqual(coverage(self.dest, DAY), {})
        self.assertEqual(self.before, self.path.read_bytes())
        self.assertEqual(coverage(self.src, DAY)["13:44"], "ABSENT")
        with store.database(self.dest, "mdc", CODE) as book:
            self.assertEqual(book.db.execute("SELECT method,sdk_flags,tick_count FROM postclose "
                                             "WHERE tick_count>0 ORDER BY start").fetchall(),
                             [("TICK_VERIFIED", 37, 4), ("TICK_REBUILT", 33, 4)])
            self.assertEqual(book.db.execute("SELECT count(*) FROM events WHERE flags IS NOT NULL")
                             .fetchone(), (0,))
        with self.assertRaises(Error):
            self.run_check()
        self.client.assert_called_once()

    def test_offline_cli_does_not_log_in(self):
        text = StringIO()
        with redirect_stdout(text):
            self.assertEqual(postclose.main(["--source", str(self.src), "--date", DAY.isoformat()]), 0)
        self.assertIn("CLOSED 298 REQUESTS 0", text.getvalue())
        self.client.assert_not_called()

    def test_not_yet_closed_or_over_budget(self):
        with patch("time.time", return_value=HI + 60), self.assertRaises(Error):
            self.run_check()
        verify.record.return_value = (DAY.isoformat(), 995)
        with self.assertRaises(Error):
            self.run_check()
        self.client.assert_not_called()

    def test_cross_date_or_expiring_contract_stops_before_history(self):
        self.api.mdc.contracts.return_value = [Contract("TXF", CODE, 20261229)]
        with self.assertRaises(Error):
            self.run_check()
        self.api.mdc.contracts.return_value = [Contract("TXF", CODE + "B", 20270120)]
        with self.assertRaises(Error):
            self.run_check()
        verify.record.side_effect = [(DAY.isoformat(), 2), ("2026-12-30", 0)]
        with self.assertRaises(Error):
            self.run_check()
        self.api._send.assert_not_called()

    def test_different_second_reply_or_duplicate_minute_rejected(self):
        changed = [r.copy() for r in self.frames]
        changed[1][6] += 1
        self.api._send.side_effect = [self.frames, changed]
        with self.assertRaises(Error):
            self.run_check()
        self.api._send.side_effect = [[self.frames[0], *self.frames[:-1]]]
        with self.assertRaises(Error):
            self.run_check()
        self.assertFalse(self.dest.exists())

    def test_strict_flag_validation_and_two_window_limit(self):
        for flags in (33, 34, 20, 0, 128):
            self.frames[1][-1] = flags
            with self.assertRaises(Error):
                self.run_check()
        self.frames[1][-1] = 37
        self.frames[1][-2] += 1
        with self.assertRaises(Error):
            self.run_check()
        self.assertFalse(any(k == "ticks" for k, s in self.calls))

    def test_tick_disagreement_or_teardown_failure_leaves_no_output(self):
        self.api._send.side_effect = [self.frames, self.frames, ticks(MID),
                                      ticks(END)[:-2]]
        with self.assertRaises(Error):
            self.run_check()
        self.api._send.side_effect = self.fetch
        self.client.return_value.__exit__.side_effect = Error("close")
        with self.assertRaises(Error):
            self.run_check()
        self.assertFalse(self.dest.exists())
        self.assertEqual(self.path.read_bytes(), self.before)

    def test_foreign_folder_running_and_mutated_sources_stop(self):
        with self.assertRaises(Error):
            recheck.recheck_day(self.src, self.src / "sub", day=DAY)
        with self.assertRaises(Error):
            recheck.recheck_day(self.src, self.dest, day=date(2026, 12, 28))
        with store.database(self.src, "mdc", CODE) as book:
            book.start("day-follow", LO, None)
            with self.assertRaises(Error):
                self.run_check()
            book.finish("COMPLETE")
        self.client.assert_not_called()
        def change(*args, **kwargs):
            result = self.fetch(*args, **kwargs)
            if kwargs["start"] == END:
                with store.database(self.src, "mdc", CODE) as book, book.db:
                    book.db.execute("UPDATE minutes SET v=2")
            return result
        self.api._send.side_effect = change
        with self.assertRaises(Error):
            self.run_check()
        self.assertFalse(self.dest.exists())

    def test_closed_tail_keeps_its_actual_source(self):
        self.frames[-1][-1] = 37
        r = self.run_check()
        self.assertEqual((r.sdk_closed, r.reconstructed), (300, ()))
        self.assertEqual(len(r.verified), 2)


class NativeReview(unittest.TestCase):
    def test_tick_edges_and_invalid_batches(self):
        key = LO + 14 * 60
        rows = ticks(key)
        self.assertEqual(recheck._from_ticks(rows, key), ((10, 12, 9, 11, 7), 4))
        for index, value in ((0, 20261230), (1, 85960000), (1, 85200000),
                             (2, float("nan")), (3, True), (3, 0), (4, 20), (4, 33)):
            events = ticks(key)
            events[1][index] = value
            with self.assertRaises(Error):
                recheck._from_ticks(events, key)
        for events in ([], rows[::-1], rows[:1]):
            with self.assertRaises(Error):
                recheck._from_ticks(events, key)

    def test_pointer_validation_and_copy(self):
        data = (native.Trade * 1)()
        data[0].Date, data[0].Time = native.stamp(MID)
        data[0].Price, data[0].Volume, data[0].Status = 10, 2, 37
        result = HistoryResponse()
        result.RespDataType, result.Count, result.pData = 1, 1, c.addressof(data)
        rows = native.trades(result)
        data[0].Price = 12
        self.assertEqual(rows[0][2], 10)
        for field, value in (("RespDataType", 3), ("Count", 30001), ("pData", None)):
            old = getattr(result, field)
            setattr(result, field, value)
            with self.assertRaises(Problem):
                native.trades(result)
            setattr(result, field, old)

    def test_request_scoping_order_and_original_flags(self):
        obj = Mock(active=None, root=b"TXF", symbol=b"TXF.TEST", subscribed=False,
                   handle=1, argument=HistoryRequest)
        obj.api.mdca_history_request.return_value = 0
        with patch("time.time", return_value=HI + 120):
            for kind, start, first, last, dtype in (
                    ("session", LO, 84500000, 134500001, 4),
                    ("extended", LO, 84500000, 134600001, 4),
                    ("ticks", MID, 130050000, 130210001, 1)):
                obj.wait.side_effect = [("review", 3, [[0]]), ("review", 5, [[1]]),
                                        ("review", 5, [[2]]), Timeout("end")]
                self.assertEqual(native.History.postclose(obj, start, kind, 5), [[1], [2]])
                req = obj.api.mdca_history_request.call_args[0][1]._obj
                self.assertEqual((req.StartTime, req.EndTime, req.DataType), (first, last, dtype))
                self.assertEqual((req.RequestId, req.Realtime, req.TimeZone, req.DockMode), (5, 0, 0, 0))
                self.assertIsNone(obj.active)
            for kind, start in (("ticks", HI), ("session", LO + 60), ("other", LO)):
                with self.assertRaises(Problem):
                    native.History.postclose(obj, start, kind, 6)
            self.assertEqual(obj.allowance.take.call_count, 3)
