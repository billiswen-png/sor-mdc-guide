"""Offline transport, day-session and minute-store invariants. No broker access."""

from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from io import StringIO
import os
from pathlib import Path
import queue
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from bars import output, store
from bars.model import CLOSE, HISTORY, REALTIME
from live.api_worker import Quotes
from live.common import Problem
from sormdc import bridge, day, daybook, verify
from sormdc.channel import Channel, ConnectFailed, Error, StreamLost
from sormdc.models import Contract, KBar, TZ
from tools.check_day import audit, coverage

DAY = datetime(2026, 12, 29, 8, 45, tzinfo=TZ)
LO = int(DAY.timestamp())
CODE = "TXF.TEST"
CONTRACT = Contract("TXF", CODE, 20270120)


def wire(offset, price=10, flags=HISTORY | CLOSE):
    stamp = datetime.fromtimestamp(LO + 60 * (offset + 1), TZ)
    return [20261229, int(stamp.strftime("%H%M")) * 100000, price, price, price, price, 1, flags]


def bar(i, price=10):
    return KBar(CODE, datetime.fromtimestamp(LO + i * 60, TZ), price, price, price, price, 1)


class Pipe(unittest.TestCase):
    def start(self, code):
        ch = Channel([sys.executable, "-I", "-u", "-c", code])
        self.addCleanup(ch.close)
        return ch

    def test_sync_reply_and_fragmented_line(self):
        ch = self.start("import sys; input(); print('[null,',end=''); print('\"'+'x'*180000+'\"]')")
        if os.name == "posix" and ch.process.stdout.fileno() < 1024:
            self.assertIsNone(ch.reader)
        self.assertEqual(ch.ask(None), "x" * 180000)

    def test_eof_and_bad_json(self):
        for code in ("input()", "input();print('[')"):
            with self.assertRaises(Error):
                self.start(code).ask("poll")

    def test_deadline_not_reset_on_incomplete_frame(self):
        ch = self.start("import sys;input();print('[',end='');sys.stdin.read()")
        with self.assertRaisesRegex(Error, "逾時"):
            ch.ask(None, .05)

    @unittest.skipUnless(os.name == "posix", "POSIX framing")
    def test_extra_frame_is_not_a_future_response(self):
        with self.assertRaises(Error):
            self.start("import os;input();os.write(1,b'[null,1]\\n[null,2]\\n')").ask(None)


class Storage(unittest.TestCase):
    def setUp(self):
        self.folder = self.enterContext(TemporaryDirectory())
        self.book = self.enterContext(store.database(self.folder, "mdc", CODE))
        self.book.start("day-follow", LO, None)

    def test_overlapping_reconnect_goes_back_to_first_hole(self):
        self.book.put([wire(0), wire(2), wire(3)], LO + 300)
        self.assertEqual(daybook._checkpoint(self.book, LO, LO + 240), LO)
        self.book.put([wire(0), wire(1), wire(2, flags=REALTIME | CLOSE)], LO + 301)
        self.assertEqual(daybook._checkpoint(self.book, LO, LO + 240), LO + 180)
        self.assertEqual(self.book.duplicates, 2)
        self.assertEqual(sum(b.volume for b in self.book.rows()), 4)
        self.assertEqual(daybook._coverage(self.book, LO, LO + 240), (set(), 0))

    def test_readback_corrects_hole_but_does_not_overwrite_conflict(self):
        api = Mock()
        self.book.put([wire(0), wire(2)], LO + 190)
        api.mdc.kbars.return_value = [bar(0), bar(1), bar(2, 11)]
        self.assertEqual(daybook._confirm(self.book, api, CONTRACT, LO, LO + 180), (1, 3))
        self.assertEqual(daybook._coverage(self.book, LO, LO + 180), ({LO + 120}, 1))
        self.assertEqual(self.book.rows()[2].close, 10)
        with self.assertRaises(Error):
            daybook._checkpoint(self.book, LO, LO + 190)

    def test_kbar_readback_is_idempotent(self):
        api = Mock()
        api.mdc.kbars.return_value = [bar(0), bar(1)]
        for matched in (0, 2, 2):
            self.assertEqual(daybook._confirm(self.book, api, CONTRACT, LO, LO + 120), (matched, 2))
        self.assertEqual(len(self.book.rows()), 2)
        self.assertEqual(sum(b.volume for b in self.book.rows()), 2)

    def test_other_contract_stops(self):
        with self.assertRaises(Problem), store.database(self.folder, "mdc", "TXF.OTHER"):
            self.fail("different symbol")

    def test_bad_minute_preserves_prior_day_data(self):
        self.book.put([wire(0)], LO + 90)
        with self.assertRaises(Problem):
            self.book.put([wire(1), wire(2, 0)], LO + 181)
        self.assertEqual(len(self.book.rows()), 1)

    def test_audit_closed_and_partial_groups_with_repeats(self):
        self.book.put([wire(i, i + 1) for i in range(16)] + [wire(2, 3)], LO + 1000)
        with redirect_stdout(StringIO()):
            output.export(self.book)
        folder = Path(self.folder)
        self.assertEqual(audit(folder), ([16, 4, 2], 1))
        with self.book.db:
            self.book.db.execute("UPDATE events SET v=2 WHERE result='REPEAT'")
        with self.assertRaises(ValueError):
            audit(folder)

    def test_audit_does_not_accept_extra_or_missing_rows(self):
        self.book.put([wire(0), wire(1)], LO + 150)
        with redirect_stdout(StringIO()):
            output.export(self.book)
        folder = Path(self.folder)
        path = folder / "bars-1m.csv"
        rows = path.read_bytes().splitlines(keepends=True)
        for changed in (rows[:-1], rows + rows[-1:], [rows[0], rows[2], rows[1]]):
            path.write_bytes(b"".join(changed))
            with self.assertRaises(ValueError):
                audit(folder)

    def test_day_report_separates_volume_conflict_and_absent_minute(self):
        rows = [wire(i) for i in range(299)]
        self.book.put(rows, LO + 300 * 60)
        revised = wire(256)
        revised[6] += 1
        self.book.put([revised], LO + 300 * 60)
        self.assertEqual(coverage(Path(self.folder), DAY.date()),
                         {"13:01": "CONFLICT VOLUME", "13:44": "ABSENT"})


class Timing(unittest.TestCase):
    def test_only_clean_connecting_to_connectfail_has_transport_marker(self):
        exc = Problem("MDC 連線中止，state=2，請核對端點、權限與資源。")
        for states in ((1, 2), (2,), (1, 3, 2), (1, 4, 2), (1, 30), (1, 33), (1, 7, 2)):
            engine = Quotes.__new__(Quotes)
            engine.handle = 1
            engine.opening_states = ()
            engine.close_ok = engine.terminal_ok = True
            engine.closing = engine.ready = engine.subscribed = False
            engine.events = queue.Queue()
            for state in states:
                engine.connection(1, state, b"")
            self.assertEqual(engine.failed_before_handshake(exc), states == (1, 2))
            self.assertFalse(engine.failed_before_handshake(Problem("其他錯誤")))
            engine.terminal_ok = False
            self.assertFalse(engine.failed_before_handshake(exc))

    def test_transport_failure_needs_confirmed_exit(self):
        worker = Mock()
        worker.ask.return_value = dict(connect_failed=True, closed=True, terminal=True, interrupted=False)
        for code, message in ((0, "CONNECT_FAILED"), (1, "CLOSE_UNCONFIRMED")):
            worker.process.wait.return_value = code
            with self.assertRaisesRegex(Problem, message):
                bridge.dispatch(worker, "mdc", "login", {}, "-")
        worker.ask.return_value = []
        self.assertEqual(bridge.dispatch(worker, "mdc", "login", {}, "-"), [])
        for bad in ({}, None, False, ["unexpected"]):
            worker.ask.return_value = bad
            with self.assertRaisesRegex(Problem, "未確認登入成功"):
                bridge.dispatch(worker, "mdc", "login", {}, "-")

    def test_after_handshake_failure_waits_at_least_fifteen_seconds(self):
        with patch.object(daybook.time, "sleep") as sleep, patch.object(daybook, "_route", return_value=True):
            self.assertTrue(daybook._wait_route("none", daybook.time.time()+60, 3, Mock(), retry=True))
            self.assertGreaterEqual(sleep.call_args.args[0], 15)

    def test_wait_never_logs_in_while_route_is_down(self):
        now = [0.0]
        events = []
        def sleep(s):
            now[0] += s
        with patch.object(daybook.time, "time", lambda: now[0]), \
                patch.object(daybook.time, "sleep", sleep), \
                patch.object(daybook.random, "uniform", return_value=0), \
                patch.object(daybook, "_route", side_effect=lambda _: now[0] >= 900) as route:
            notify = lambda tag, n: events.append(tag)
            self.assertFalse(daybook._wait_route("none", 60, 2, notify))
            self.assertEqual(now[0], 60)
            self.assertTrue(daybook._wait_route("none", 1200, 2, notify))
            self.assertGreaterEqual(now[0], 900)
            self.assertLess(now[0], 931)
            self.assertLess(route.call_count, 40)
            self.assertEqual(events, ["BACKOFF", "OFFLINE", "BACKOFF", "OFFLINE", "ROUTE_AVAILABLE"])

    def test_cli_does_not_login_implicitly(self):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()), \
                patch.object(day, "Client") as client, patch.object(day, "watch_day") as watch, \
                patch.object(day, "record", return_value=("2026-12-29", 997)):
            self.assertEqual(day.main([]), 0)
            client.return_value.__enter__.return_value.probe.assert_called_once_with("mdc")
            for args in (["--live"], ["--until-close"], ["--live", "--nearest", "--out", "data"]):
                with self.assertRaises(SystemExit):
                    day.main(args)
            self.assertEqual(day.main(["--live", "--nearest", "--out", "data", "--minutes", "5"]), 2)
            watch.assert_not_called()

    def test_budget_ceiling(self):
        self.assertEqual(daybook._validate(None, 2, 20), 13)
        self.assertEqual(daybook._validate(300, 4, 60), 21)
        for invalid in ((0, 1, 20), (301, 1, 20), (10, True, 15), (1, 5, 1), (5, 1, 61)):
            with self.assertRaises(Error):
                daybook._validate(*invalid)

    def test_poll_keeps_callbacks_and_closed_only(self):
        engine = Mock(following=True)
        engine.wait.return_value = ("bars", [wire(0), wire(1, flags=0x11)])
        engine.events = queue.Queue()
        engine.events.put(("change", 2, {}, set()))
        engine.feed.change.return_value = "TRADE_UPDATE"
        self.assertEqual(Quotes.poll(engine), [["CLOSED_BARS", [wire(0)]], ["TRADE_UPDATE", {}]])

    def test_no_extra_subscription_after_close(self):
        engine = Mock(following=True, released=False, failure=None)
        engine.api.mdca_history_unsubscribe.return_value = 0
        Quotes.end_follow(engine)
        Quotes.end_follow(engine)
        engine.api.mdca_history_unsubscribe.assert_called_once()


class DayLoop(unittest.TestCase):
    def setUp(self):
        self.folder = self.enterContext(TemporaryDirectory())
        self.now = LO + 130
        self.status = []
        self.ticks = []
        test = self

        class Calendar(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls.fromtimestamp(test.now, tz)

        self.enterContext(patch.object(daybook, "datetime", Calendar))
        self.enterContext(patch.object(daybook.time, "time", side_effect=lambda: self.now))
        self.enterContext(patch.object(daybook, "_supported", return_value=True))
        self.enterContext(patch.object(verify, "record", return_value=("2026-12-29", 0)))
        self.route = self.enterContext(patch.object(daybook, "_wait_route", return_value=True))
        self.factory = self.enterContext(patch.object(daybook, "Client"))
        self.apis = []
        self.factory.side_effect = self.open_api

    def open_api(self):
        api = Mock()
        api.login.side_effect = getattr(self, "login_faults", {}).get(len(self.apis) + 1)
        api._sessions = {"mdc": object()}
        api.__enter__ = Mock(return_value=api)
        api.__exit__ = Mock(return_value=False)
        api.mdc.contracts.return_value = [Contract("TXF", CODE, 20270120)]
        api.mdc.kbars.side_effect = lambda *a, **kw: [bar(i) for i in range((self.now - LO) // 60)]
        self.apis.append(api)
        return api

    def run_stream(self, fn, **kwargs):
        opts = dict(host="offline.invalid:1", username="unused", password="unused",
                    on_tick=self.ticks.append, minutes=30, reconnects=1,
                    on_status=lambda tag, n: self.status.append((tag, n)))
        with patch.object(daybook, "_feed", side_effect=fn):
            return daybook.watch_day(self.folder, **{**opts, **kwargs})

    def quote(self, handle, vol):
        handle("BASELINE", {"TotalVolume": vol - 1}, self.now)
        stamp = datetime.fromtimestamp(self.now, TZ)
        fields = dict(Date=20261229, Time=int(stamp.strftime("%H%M%S")) * 1000,
                      LastPrice=10, Volume=1, TotalVolume=vol)
        handle("TRADE_UPDATE", fields, self.now)
        handle("TRADE_UPDATE", fields, self.now)

    def test_interruption_recovers_first_missing_minute_without_trading_history(self):
        def stream(api, c, left, handle, end, beat):
            self.assertIs(c, api.mdc.contracts.return_value[0])
            if len(self.apis) == 1:
                self.quote(handle, 2)
                handle("CLOSED_BARS", [wire(0), wire(1)], self.now)
                api._sessions.clear()
                self.now += 900
                raise StreamLost()
            self.assertEqual(left, LO + 60)
            handle("CLOSED_BARS", [wire(i) for i in range(1, 17)], self.now)
            self.quote(handle, 40)
            return "CLOSED"

        r = self.run_stream(stream)
        self.assertEqual(r.status, "COMPLETE")
        self.assertEqual((r.gaps, r.restored, r.repaired, r.checked, r.repeats), (1, 1, 15, 17, 18))
        self.assertEqual((r.expected, r.closed, r.missing, r.conflicts), (17, 17, 0, 0))
        self.assertEqual([q.total_volume for q in self.ticks], [2, 40])
        self.assertIn(("SAME_CONTRACT", 2), self.status)
        self.assertIn(("BACKFILLED", 2), self.status)
        self.assertIn(("RESTORED", 2), self.status)
        self.assertLess(self.status.index(("BACKFILLED", 2)), self.status.index(("RESTORED", 2)))
        self.apis[0].mdc.kbars.assert_not_called()
        self.apis[1].mdc.kbars.assert_called_once()
        buffer = StringIO()
        with redirect_stdout(buffer):
            store.inspect_data(Path(self.folder) / "mdc.sqlite3")
        self.assertIn("該次未收到的分鐘數 0", buffer.getvalue())

    def test_suspension_reconnects_but_a_snapshot_does_not_restore(self):
        def stream(api, c, left, handle, end, beat):
            handle("CLOSED_BARS", [wire(0), wire(1)], self.now)
            if len(self.apis) == 1:
                self.quote(handle, 2)
                return "PAUSE"
            handle("BASELINE", {"TotalVolume": 2}, self.now)
            return "CLOSED"

        r = self.run_stream(stream)
        self.assertEqual((r.status, r.gaps, r.restored), ("INCOMPLETE", 1, 0))
        self.assertIn(("PAUSE", 1), self.status)

    def lost(self, api, c, left, handle, end, beat):
        handle("CLOSED_BARS", [wire(0), wire(1)], self.now)
        self.quote(handle, 1)
        api._sessions.clear()
        raise StreamLost()

    def test_one_transport_retry_uses_an_existing_reconnect_and_same_deadline(self):
        self.login_faults = {2: ConnectFailed()}
        def loop(api, c, left, handle, end, beat):
            if len(self.apis) == 1:
                return self.lost(api, c, left, handle, end, beat)
            self.assertEqual(len(self.apis), 3)
            self.quote(handle, 3)
            handle("CLOSED_BARS", [wire(1)], self.now)
            return "CLOSED"
        r = self.run_stream(loop, reconnects=2)
        self.assertEqual((r.status, r.sessions, r.gaps, r.restored), ("COMPLETE", 2, 1, 1))
        self.apis[1].mdc.contracts.assert_not_called()
        self.assertIn(("CONNECT_FAILED", 2), self.status)
        self.assertIn(("SAME_CONTRACT", 3), self.status)
        first, second = self.route.call_args_list
        self.assertEqual(first.args[1], second.args[1])
        self.assertTrue(second.kwargs["retry"])

    def test_transport_retry_is_never_used_for_initial_connection(self):
        self.login_faults = {1: ConnectFailed()}
        with self.assertRaises(ConnectFailed):
            self.run_stream(self.lost, reconnects=4)
        self.assertEqual(len(self.apis), 1)

    def test_no_retry_when_no_attempt_left(self):
        self.login_faults = {2: ConnectFailed()}
        with self.assertRaises(ConnectFailed):
            self.run_stream(self.lost, reconnects=1)
        self.assertEqual(len(self.apis), 2)

    def test_one_retry_per_gap_at_most(self):
        self.login_faults = {2: ConnectFailed(), 3: ConnectFailed()}
        with self.assertRaises(ConnectFailed):
            self.run_stream(self.lost, reconnects=4)
        self.assertEqual(len(self.apis), 3)

    def test_never_retry_authentication_or_unclassified_state_two(self):
        for state in (2, 30, 31, 32, 33):
            # Each scenario starts at the same cumulative volume. A persisted
            # journal must never replay the previous scenario as a fresh trade.
            self.folder = self.enterContext(TemporaryDirectory())
            self.apis.clear()
            self.login_faults = {2: Error(f"MDC 連線中止，state={state}，")}
            with self.assertRaises(Error):
                self.run_stream(self.lost, reconnects=4)
            self.assertEqual(len(self.apis), 2)

    def test_route_wait_expired_counts_gap_without_extra_login(self):
        def offline(*args, **kwargs):
            self.now += 600
            return False
        self.route.side_effect = offline

        def stream(api, c, left, handle, end, beat):
            handle("CLOSED_BARS", [wire(0), wire(1)], self.now)
            self.quote(handle, 1)
            api._sessions.clear()
            raise StreamLost()

        r = self.run_stream(stream)
        self.assertEqual((r.status, r.sessions, r.gaps, r.missing), ("INCOMPLETE", 1, 1, 10))
        self.apis[0].mdc.kbars.assert_not_called()
        self.assertEqual(self.factory.call_count, 1)

    def test_incomplete_readback_does_not_pass_on_existing_data(self):
        def stream(api, c, left, handle, end, beat):
            handle("CLOSED_BARS", [wire(0), wire(1)], self.now)
            self.quote(handle, 1)
            api.mdc.kbars.side_effect = None
            api.mdc.kbars.return_value = [bar(0)]
            return "CLOSED"

        r = self.run_stream(stream)
        self.assertEqual((r.status, r.checked, r.expected), ("INCOMPLETE", 1, 2))

    def test_callback_error_does_not_trigger_login(self):
        def stream(api, c, left, handle, end, beat):
            self.quote(handle, 2)
        with self.assertRaises(StreamLost):
            self.run_stream(stream, on_tick=Mock(side_effect=StreamLost()))
        self.route.assert_not_called()

    def test_feed_drops_buffered_data_after_clock_gap(self):
        from sormdc.client import Client
        api = Client()
        ch = Mock()
        api._sessions["mdc"] = ch
        api.mdc._contracts.add(CONTRACT)
        def ask(data):
            if data[0] == "poll":
                self.now += 180
                return [["TRADE_UPDATE", {}]]
        ch.ask.side_effect = ask
        receive = Mock()
        self.assertEqual(daybook._feed(api, CONTRACT, LO, receive, self.now + 1000, Mock()), "PAUSE")
        receive.assert_not_called()
        self.assertEqual([c.args[0][0] for c in ch.ask.call_args_list],
                         ["subscribe", "follow", "poll", "unsubscribe"])
        self.assertFalse(api.mdc._streaming)
