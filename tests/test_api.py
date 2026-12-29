"""Unit tests never sign in or contact a broker."""

from contextlib import nullcontext
from datetime import datetime
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from live.common import Problem
from live.foreign import FOREIGN
from live.records import DOMESTIC
from live.sor import Ledger
from maclab import abi
from paper.data import from_csv
import sormdc
from sormdc import bridge, client
from sormdc.models import TZ

ROOT = Path(__file__).resolve().parents[1]


class API(unittest.TestCase):
    def setUp(self):
        self.link = self.enterContext(patch("sormdc.client.Channel")).return_value
        self.api = sormdc.Client()
        self.addCleanup(self.api.close)

    def login(self, svc):
        application = {} if svc == "mdc" or sys.platform == "win32" else {"application": ("app", "1", "id")}
        return self.api.login(svc, host="offline.invalid:443", username="unused", password="unused",
                              **application)

    def test_probes_do_not_login_or_install(self):
        self.assertTrue(self.api.probe("mdc"))
        self.assertEqual(self.link.ask.call_args_list[0].args[0], True)
        self.assertEqual(self.link.ask.call_args_list[1].args[0], ["close", {}])
        self.link.close.assert_called_once()
        self.assertEqual(self.api.sor.accounts, ())
        with self.assertRaises(sormdc.Error):
            self.api.mdc.contracts()
        with self.assertRaises(sormdc.Error):
            self.api.login("live")

    def test_preflight_before_credential_prompt(self):
        with patch("sormdc.client.getpass.getpass") as prompt:
            self.link.ask.side_effect = sormdc.Error("stop")
            with self.assertRaises(sormdc.Error):
                self.api.login("mdc")
            prompt.assert_not_called()
            self.link.close.assert_called_once()

    def test_ledger_only_current_accounts_and_given_market(self):
        self.assertEqual(set(DOMESTIC), set(client.DOMESTIC))
        self.assertEqual(set(FOREIGN), set(client.OVERSEAS))
        self.link.ask.return_value = [["hidden", True, False], ["shared", True, True]]
        local, both = self.login("sor")
        self.assertNotIn("hidden", repr(local))
        self.link.ask.reset_mock()
        for task, acct, extras in [
            ("QINVF", local, {}), ("QBalF", both, {}), ("QBal", both, {"currency": "USD"}),
            ("QINV", sormdc.Account("shared", True, True), {}),
            ("QHOIF", both, {"start": "2020-01-01", "end": "2020-02-01"}),
            ("QHOIF", both, {"start": "2099-02-20", "end": "2099-02-21"}),
            ("QHOIF", both, {"start": "2021-02-29", "end": "2021-03-02"}),
            ("QBalF", both, {"currency": "XYZ"}), ("anything", both, {})]:
            with self.assertRaises(sormdc.Error):
                self.api.sor.query(task, acct, **extras)
        self.link.ask.assert_not_called()
        self.link.ask.return_value = ["PARSED", [{"value": "sensitive"}], False]
        for name in [*DOMESTIC, *FOREIGN]:
            opts = {"currency": "USD"} if name == "QBalF" else (
                {"start": "2020-01-01", "end": "2020-01-31"} if name == "QHOIF" else {})
            info = self.api.sor.query(name, both, **opts)
            self.assertEqual(info.task, name)
            self.assertNotIn("sensitive", repr(info))
            self.assertEqual(self.link.ask.call_args.args[0][1]["account"], 1)
        self.link.ask.return_value = ["EMPTY_TABLE", [], False]
        self.assertEqual(self.api.sor.positions(both, foreign=True).status, "EMPTY_TABLE")
        self.api.logout("sor")
        self.link.ask.return_value = [["shared", True, True]]
        self.login("sor")
        with self.assertRaises(sormdc.Error):
            self.api.sor.equity(both)

    def contract(self):
        self.login("mdc")
        self.link.ask.return_value = [[20200101, "contract"]]
        return self.api.mdc.contracts()[0]

    def test_subscribe_cancel_after_baseline(self):
        c = self.contract()
        self.link.ask.return_value = [["BASELINE", {}], ["TRADE_UPDATE", {}], ["TRADE_UPDATE", {}]]
        def callback(q):
            with self.assertRaises(sormdc.Error):
                self.api.mdc.snapshot(c)
            if q.state == "TRADE_UPDATE":
                self.api.mdc.unsubscribe()
        info = self.api.mdc.subscribe(c, callback, seconds=1)
        self.assertEqual((info.status, info.baselines, info.events, info.trades), ("COMPLETE", 1, 2, 1))
        self.assertEqual(self.link.ask.call_args.args[0][0], "unsubscribe")
        result = self.api.mdc.subscribe(c, lambda _: False)
        self.assertEqual(result.status, "INCOMPLETE")
        with self.assertRaises(RuntimeError):
            self.api.mdc.subscribe(c, Mock(side_effect=RuntimeError))
        self.assertEqual(self.link.ask.call_args.args[0], ["unsubscribe", {}])

    def test_contract_identity_and_failure_disconnect(self):
        c = self.contract()
        with self.assertRaises(sormdc.Error):
            self.api.mdc.snapshot(sormdc.Contract(c.root, c.symbol, c.last_trading_day))
        self.link.ask.side_effect = sormdc.Error("lost")
        with self.assertRaises(sormdc.Error):
            self.api.mdc.snapshot(c)
        self.link.close.assert_called_once()
        with self.assertRaises(sormdc.Error):
            self.api.mdc.contracts()

    def test_closed_bars_and_private_export(self):
        c = self.contract()
        left = int(datetime(2020, 2, 3, 9, 0, tzinfo=TZ).timestamp())
        args = {"left": left, "end": left + 60}
        row = [20200203, 90100000, 5, 6, 4, 5, 1, 0x24]
        values = bridge.normalized([row, row], args)
        self.assertEqual(len(values), 1)
        with self.assertRaises(Problem):
            bridge.normalized([row, [*row[:5], 4, 1, 0x24]], args)
        self.link.ask.return_value = values
        with TemporaryDirectory() as folder:
            path = Path(folder)/"minute.csv"
            data = self.api.mdc.kbars(c, start="2020-02-03 09:00", end="2020-02-03 09:01", csv_path=path)
            self.assertEqual(data[0].start.timestamp(), left)
            self.assertEqual(from_csv(path)[2][0].start, left)
            self.link.ask.reset_mock()
            with self.assertRaises(FileExistsError):
                self.api.mdc.kbars(c, csv_path=path)
            self.link.ask.assert_not_called()
            if sys.platform != "win32":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_window_limits(self):
        for params in ((0, None, None), (True, None, None), (1441, None, None),
                       (1, "2020-01-01 00:00", "2020-01-01 12:00"),
                       (None, "2020-01-01 00:00", "2020-01-02 00:01"),
                       (None, "2020-01-01 01:00", "2020-01-01 00:00")):
            with self.assertRaises(sormdc.Error):
                client._window(*params)
        with patch("sormdc.client.time.time", return_value=12605):
            self.assertEqual(client._window(None, None, None), (8940, 12540))

    def test_worker_budget_failure_stops_before_send(self):
        with patch.object(bridge, "launch", return_value=nullcontext((["worker"], {}))), \
                patch.object(bridge, "Channel") as channel, patch.object(bridge, "emit") as out, \
                patch.object(bridge, "read", side_effect=[False, ["login", {}]]), \
                patch.object(bridge, "record", side_effect=Problem("limit")) as record:
            self.assertEqual(bridge.serve("mdc"), 2)
            record.assert_called_once_with(1)
            channel.return_value.ask.assert_called_once_with(None, 30)
            self.assertEqual(out.call_args.kwargs, {"error": "limit"})

    def test_poll_and_cleanup_use_no_reservations(self):
        messages = [False] + [[name, {}] for name in (
            "login", "contracts", "snapshot", "subscribe", "poll", "poll", "unsubscribe", "close")]
        with patch.object(bridge, "launch", return_value=nullcontext((["worker"], {}))), \
                patch.object(bridge, "Channel") as channel, patch.object(bridge, "emit"), \
                patch.object(bridge, "read", side_effect=messages), \
                patch.object(bridge, "record", return_value=("day", 1)) as record:
            channel.return_value.ask.return_value = []  # successful MDC login, poll has no updates
            self.assertEqual(bridge.serve("mdc"), 0)
            self.assertEqual(record.call_count, 4)

    def test_sor_delete_callback_precedes_return_and_runs_while_closing(self):
        sdk = Mock()
        sdk.CSorClient_Create.return_value = abi.Ref(1)
        sdk.CSorClient_State.side_effect = (3, -1)
        ledger = Ledger({"sor_api": sdk, "CSorClientHandler": abi.Handler})
        stages = []

        def delete(ref):
            self.assertTrue(ledger.closing)
            self.assertFalse(ledger.delete_notified)
            ledger.handler.deleted(ref, None)
            stages.append((ledger.delete_notified, ledger.delete_returned))

        sdk.CSorClient_Delete.side_effect = delete
        with ledger.session():
            self.assertTrue(ledger.confirm_disconnect())
            self.assertFalse(ledger.delete_returned)
        self.assertEqual(stages, [(True, False)])
        self.assertTrue(ledger.delete_returned)
        sdk.CSorClient_Disconnect.assert_called_once()
        sdk.CSorClient_Delete.assert_called_once()
        sdk.CSorClient_SendSorRequest.assert_not_called()

    def test_sor_delete_must_return_even_after_callback(self):
        sdk = Mock()
        sdk.CSorClient_Create.return_value = abi.Ref(1)
        sdk.CSorClient_State.return_value = -1
        ledger = Ledger({"sor_api": sdk, "CSorClientHandler": abi.Handler})

        def delete(ref):
            ledger.handler.deleted(ref, None)
            raise TimeoutError

        sdk.CSorClient_Delete.side_effect = delete
        with self.assertRaises(TimeoutError), ledger.session():
            pass
        self.assertTrue(ledger.delete_notified)
        self.assertFalse(ledger.delete_returned)
        sdk.CSorClient_Disconnect.assert_not_called()
        sdk.CSorClient_Delete.assert_called_once()

    def test_rosetta_waits_for_sor_cleanup_without_new_query(self):
        for probe, timeout in ((False, 12), (True, 8)):
            frames = [probe] + ([] if probe else [["login", {"credentials": ["offline.invalid:443"]}]]) + [["close", {}]]
            with patch.object(bridge, "launch", return_value=nullcontext((["worker"], {}))), \
                    patch.object(bridge, "Channel") as channel, patch.object(bridge, "emit"), \
                    patch.object(bridge.rosetta, "HELPER_HASH", "verified"), \
                    patch.object(bridge, "read", side_effect=frames), \
                    patch.object(bridge, "record", return_value=("day", 1)) as record:
                channel.return_value.ask.side_effect = (
                    [None] + ([] if probe else [[], True]) + [{"notified": True, "returned": True}])
                channel.return_value.process.wait.return_value = 0
                self.assertEqual(bridge.serve("sor"), 0)
                channel.return_value.ask.assert_called_with(["close", {}, "-"], timeout)
                if not probe:
                    channel.return_value.ask.assert_any_call(["disconnect", {}, "-"], 12)
                channel.return_value.process.wait.assert_called_once()
                channel.return_value.close.assert_called_once()
                self.assertEqual(record.call_count, 0 if probe else 1)

    def test_incomplete_disconnect_and_release_are_distinct(self):
        for replies, code in (([sormdc.Error("timeout")], "DISCONNECT_UNCONFIRMED"),
                              ([True, sormdc.Error("timeout")], "RELEASE_UNCONFIRMED"),
                              ([True, {"notified": True, "returned": False}], "RELEASE_UNCONFIRMED"),
                              ([True, {"notified": False, "returned": True}], "RELEASE_UNCONFIRMED"),
                              ([True, {"notified": 1, "returned": True}], "RELEASE_UNCONFIRMED"),
                              ([False, {"notified": True, "returned": True}], "DISCONNECT_UNCONFIRMED"),
                              ([False, None], "DISCONNECT_UNCONFIRMED")):
            worker = Mock()
            worker.ask.side_effect = replies
            with patch.object(bridge.rosetta, "HELPER_HASH", "verified"):
                with self.assertRaisesRegex(Problem, code):
                    bridge.finish(worker, "sor", True)

    def test_sor_requires_normal_process_exit_after_release(self):
        for exit_result in (2, -9, subprocess.TimeoutExpired("worker", 5)):
            worker = Mock()
            worker.ask.side_effect = [True, {"notified": True, "returned": True}]
            worker.process.wait.side_effect = [exit_result]
            with patch.object(bridge.rosetta, "HELPER_HASH", "verified"):
                with self.assertRaisesRegex(Problem, "EXIT_UNCONFIRMED"):
                    bridge.finish(worker, "sor", True)
            self.assertEqual(worker.ask.call_count, 2)

    def test_sor_probe_requires_release_without_disconnect(self):
        worker = Mock()
        worker.ask.return_value = None
        with patch.object(bridge.rosetta, "HELPER_HASH", "verified"):
            with self.assertRaisesRegex(Problem, "試載時未確認"):
                bridge.finish(worker, "sor", False)
        worker.ask.assert_called_once_with(["close", {}, "-"], 8)

    def test_linux_abi(self):
        abi.check_layout()
        self.assertEqual((len(abi.MARKET), len(abi.LEDGER)), (13, 20))

    def test_examples_help(self):
        for module in ("examples.market", "examples.accounts"):
            r = subprocess.run([sys.executable, "-m", module, "--help"], cwd=ROOT, capture_output=True, timeout=10)
            self.assertEqual(r.returncode, 0, module)
            self.assertIn(b"--help", r.stdout)
