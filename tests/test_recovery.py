"""Offline state transitions only. No SDK, login, network or account data."""

from datetime import datetime, timedelta
from unittest import TestCase
from unittest.mock import Mock, patch
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import subprocess

import sormdc
from live.api_worker import Quotes
from live.common import Problem, Timeout
from live.mdc import Market
from sormdc import bridge, recovery, verify, watch
from sormdc.channel import Error, StreamLost, STREAM_LOST
from sormdc.models import TZ, Contract, Quote


class Recovery(TestCase):
    def setUp(self):
        self.clock = datetime.now(TZ)
        self.day = self.clock.date().isoformat()
        self.expiry = int((self.clock + timedelta(days=8)).strftime("%Y%m%d"))
        self.counter = self.enterContext(patch.object(verify, "record", return_value=(self.day, 0)))
        self.sleep = self.enterContext(patch.object(recovery.time, "sleep"))
        self.factory = self.enterContext(patch.object(recovery, "Client"))
        self.events, self.ticks, self.sequence = [], [], []
        self.factory.side_effect = lambda: self.sequence.pop(0)

    def tick(self, total, state="TRADE_UPDATE", age=0, symbol="C"):
        t = self.clock - timedelta(seconds=age)
        return Quote(symbol, state, int(t.strftime("%Y%m%d")), int(t.strftime("%H%M%S%f")[:-3]),
                     1.0, 1, total)

    def session(self, *events, symbol="C", last=None):
        api = Mock()
        api.__enter__ = Mock(return_value=api)
        api.__exit__ = Mock(return_value=False)
        api._sessions = {"mdc": object()}
        contract = Contract("TXF", symbol, last or self.expiry)
        api.mdc.contracts.return_value = [contract]

        def subscribe(selected, callback, *, seconds):
            self.assertIs(selected, contract)
            for event in events:
                if isinstance(event, Exception):
                    api._sessions.clear()
                    raise event
                if callback(event) is False:
                    break

        api.mdc.subscribe.side_effect = subscribe
        self.sequence.append(api)
        return api

    def run_watch(self, **kwargs):
        args = dict(host="offline.invalid:1", username="unused", password="unused", seconds=90,
                    reconnects=1, on_status=lambda event, n: self.events.append((event, n)),
                    on_tick=self.ticks.append)
        return sormdc.watch_quotes(**{**args, **kwargs})

    def test_two_losses_restore_in_sequence_without_double_count(self):
        for n in (0, 1):
            self.session(self.tick(n, "BASELINE"), self.tick(n+1), StreamLost())
        self.session(self.tick(2, "BASELINE"), self.tick(2), self.tick(3, age=100),
                     self.tick(4, age=1), self.tick(5))
        result = self.run_watch(reconnects=2)
        self.assertEqual([q.total_volume for q in self.ticks], [1, 2, 5])
        self.assertEqual((result.sessions, result.gaps, result.restored, result.discarded), (3, 2, 2, 3))
        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual([n for e, n in self.events if e == "RESTORED"], [2, 3])
        self.assertEqual([int(c.args[0]) for c in self.sleep.call_args_list], [2, 4])
        self.assertTrue(all(c.args == (0,) for c in self.counter.call_args_list))

    def test_never_retry_before_first_trade_or_on_non_transport_errors(self):
        for failure in (StreamLost(), Error("state=33"), Error("state=30"), Error("timeout")):
            self.session(self.tick(0, "BASELINE"), failure)
            with self.assertRaises(Error):
                self.run_watch()
        self.assertEqual(self.factory.call_count, 4)
        self.sleep.assert_not_called()

    def test_no_rollover_or_expiry_change_on_recovery(self):
        for change in (dict(symbol="D"), dict(last=self.expiry + 1)):
            self.session(self.tick(0, "BASELINE"), self.tick(1), StreamLost())
            other = self.session(**change)
            with self.assertRaisesRegex(Error, "原契約"):
                self.run_watch()
            other.mdc.subscribe.assert_not_called()

    def test_new_baseline_and_fresh_trade_required(self):
        for events in ([self.tick(2)], [self.tick(1, "BASELINE")],
                       [self.tick(1, "BASELINE"), self.tick(1)], []):
            self.session(self.tick(0, "BASELINE"), self.tick(1), StreamLost())
            self.session(*events)
            result = self.run_watch()
            self.assertEqual((result.status, result.restored), ("INCOMPLETE", 0))

    def test_reset_or_symbol_mismatch_aborts(self):
        for tick in (self.tick(1, "BASELINE"), self.tick(3, symbol="other")):
            self.session(self.tick(0, "BASELINE"), self.tick(2), StreamLost())
            self.session(tick)
            with self.assertRaises(Error):
                self.run_watch()

    def test_stop_and_callback_error_do_not_restart(self):
        self.session(self.tick(0, "BASELINE"), self.tick(1), StreamLost())
        self.assertEqual(self.run_watch(on_tick=lambda _: False).status, "STOPPED")
        for error in (RuntimeError(), StreamLost()):
            self.session(self.tick(0, "BASELINE"), self.tick(1))
            with self.assertRaises(type(error)):
                self.run_watch(on_tick=Mock(side_effect=error))
        self.sleep.assert_not_called()

    def test_limits_and_auth_failure(self):
        for value in (-1, True, 3, 1.5):
            with self.assertRaises(Error):
                self.run_watch(reconnects=value)
        self.counter.return_value = self.day, 995
        with self.assertRaises(Error):
            self.run_watch()
        self.factory.assert_not_called()
        self.counter.return_value = self.day, 994
        session = self.session()
        session.login.side_effect = Error("state=30")
        with self.assertRaises(Error):
            self.run_watch()
        self.assertEqual(self.factory.call_count, 1)
        session.mdc.contracts.assert_not_called()

    def test_no_cross_day_or_unbounded_retries(self):
        self.session(self.tick(0, "BASELINE"), self.tick(1), StreamLost())
        self.sleep.side_effect = lambda _: setattr(self.counter, "return_value", ("other-day", 0))
        with self.assertRaisesRegex(Error, "跨台北日期"):
            self.run_watch()
        self.assertEqual(self.factory.call_count, 1)
        self.sleep.side_effect = None
        self.counter.return_value = self.day, 0
        for n in (0, 1):
            self.session(self.tick(n, "BASELINE"), self.tick(n+1), StreamLost())
        with self.assertRaises(StreamLost):
            self.run_watch()
        self.assertEqual(self.factory.call_count, 3)

    def test_planned_cycle_is_explicit(self):
        self.session(self.tick(0, "BASELINE"), self.tick(1), self.tick(2), self.tick(3))
        self.session(self.tick(4, "BASELINE"), self.tick(5))
        result = self.run_watch(rehearse=True)
        self.assertTrue(result.rehearsed)
        self.assertEqual((result.restored, result.status), (1, "COMPLETE"))
        self.assertIn(("PLANNED_GAP", 1), self.events)
        self.assertNotIn(("GAP", 1), self.events)

    def test_cli_is_offline_by_default(self):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()), patch.object(watch, "Client") as client:
            self.assertEqual(watch.main([]), 0)
            client.return_value.__enter__.return_value.probe.assert_called_once_with("mdc")
            self.factory.assert_not_called()
            for args in (["--live"], ["--nearest"], ["--reconnects", "1"],
                         ["--live", "--nearest", "--rehearse"], ["--live", "--nearest", "--reconnects", "3"]):
                with self.assertRaises(SystemExit):
                    watch.main(args)
            self.factory.assert_not_called()


class Transport(TestCase):
    def test_single_login_deadline_never_resubmits(self):
        for state in (0, 1, 3, 4, 5, 6, 7, 991):
            engine = Mock(last_state=state)
            engine.receive.side_effect = Timeout("private")
            with self.assertRaises(Problem) as failure:
                Quotes.start(engine, ())
            engine.allowance.take.assert_called_once_with()
            engine.api.mdca_connection_start.assert_called_once_with(engine.handle)
            engine.receive.assert_called_once_with("ready", timeout=35)
            text = verify.mdc_diagnostic(Error(str(failure.exception)))
            self.assertIn("READY_TIMEOUT", text)
            self.assertNotIn("991", text)
            self.assertNotIn("private", text)

    def test_only_whitelisted_outcomes_reach_cli(self):
        for prefix in ("MDC READY_TIMEOUT state=6 |", "MDC CLOSE_UNCONFIRMED |",
                       "MDC STREAM_LOST |", *[f"MDC 連線中止，state={s}，" for s in (2, 30, 31, 32, 33)]):
            reason = verify.mdc_diagnostic(Error(prefix + "private"))
            self.assertTrue(reason.startswith("MDC "))
            self.assertNotIn("private", reason)
        for other in (Error("private"), Error("MDC READY_TIMEOUT state=61 |"),
                      Error("其他 MDC 連線中止，state=2，"), ValueError("MDC STREAM_LOST |")):
            self.assertIsNone(verify.mdc_diagnostic(other))

    def test_disconnect_during_close_and_other_handles_do_not_restart(self):
        market = Mock(handle=1, ready=True, subscribed=True, closing=True,
                      last_state=20, lost_stream=False)
        Market.connection(market, 2, 2, None)
        self.assertEqual(market.last_state, 20)
        Market.connection(market, 1, 2, None)
        self.assertFalse(market.lost_stream)

    def test_state_callbacks(self):
        for state, ready, subscribed, expected in ((2, True, True, True), (2, False, True, False),
                                                  (2, True, False, False), (30, True, True, False),
                                                  (32, True, True, False), (33, True, True, False)):
            market = Mock(handle=1, ready=ready, subscribed=subscribed, closing=False, lost_stream=False)
            Market.connection(market, 1, state, None)
            self.assertIs(market.lost_stream, expected)

    def test_confirmed_worker_loss_only_in_poll(self):
        worker = Mock()
        worker.ask.side_effect = Error("closed")
        with patch.object(bridge.rosetta, "HELPER_HASH", "installed"):
            for rc in (-9, -15):
                worker.process.poll.return_value = rc
                with self.assertRaisesRegex(Problem, STREAM_LOST.split()[1]):
                    bridge.dispatch(worker, "mdc", "poll", {}, "-")
                for service, cmd in (("mdc", "login"), ("mdc", "kbars"), ("sor", "query")):
                    with self.assertRaises(Error):
                        bridge.dispatch(worker, service, cmd, {}, "-")
            for rc in (None, 0, 2, -2):
                worker.process.poll.return_value = rc
                with self.assertRaises(Error):
                    bridge.dispatch(worker, "mdc", "poll", {}, "-")

    def test_release_and_exit_are_mandatory(self):
        data = {"closed": True, "terminal": True, "interrupted": True}
        worker = Mock()
        worker.process.wait.return_value = 0
        worker.ask.return_value = data
        with self.assertRaisesRegex(Problem, "STREAM_LOST"):
            bridge.dispatch(worker, "mdc", "poll", {}, "-")
        for key in data:
            worker.ask.return_value = {**data, key: False}
            with self.assertRaisesRegex(Problem, "CLOSE_UNCONFIRMED"):
                bridge.dispatch(worker, "mdc", "poll", {}, "-")
        worker.ask.return_value = data
        for rc in (1, subprocess.TimeoutExpired("worker", 1)):
            worker.process.wait.side_effect = [rc]
            with self.assertRaisesRegex(Problem, "CLOSE_UNCONFIRMED"):
                bridge.dispatch(worker, "mdc", "poll", {}, "-")
