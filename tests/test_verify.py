"""Offline safety checks for the combined read-only exercise. Never connect to a broker."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from live.api_worker import first_dual
from live.records import read_account
from sormdc import Account, Client, Contract, Error, KBar, QueryResult, Quote, Subscription, verify
from sormdc.models import TZ, write_bars


class Check(unittest.TestCase):
    def setUp(self):
        self.out = self.enterContext(redirect_stdout(StringIO()))
        self.err = self.enterContext(redirect_stderr(StringIO()))
        self.api = Client()
        self.row = {"MKT": b"10", "ACNO": b"A-0001-01"}
        self.another = {"MKT": b"10", "ACNO": b"B-0002-02"}

    def test_first_means_first_before_filtering(self):
        allowed = read_account("A-0001-01")
        self.assertEqual(first_dual([self.row, self.another]), allowed)
        self.assertEqual(first_dual([dict(self.row, MKT=b"8"), dict(self.row, MKT=b"2")]), allowed)
        self.assertEqual(first_dual([dict(self.row, APIOK=b"Y")]), allowed)
        for rows in (
            [], [dict(self.row, MKT=b"2"), self.another],
            [dict(self.row, MKT=b"2"), dict(self.row, MKT=b"8", ACNO=b"A-0001-02")],
            [dict(self.row, MKT=b"8")], [dict(self.row, MKT=b"-1"), self.another],
            [dict(self.row, APIOK=b"N"), dict(self.another, APIOK=b"Y")],
            [dict(self.row, APIOK=b"Y"), dict(self.row, APIOK=b"N")],
            [dict(self.row, APIOK=b"?")], [dict(self.row, APIOK=b"Y"), self.another],
        ):
            self.assertIsNone(first_dual(rows))

    def test_never_switch_or_query_ambiguous_accounts(self):
        candidate = Account("private", True, True, True)
        for items in ((), (replace(candidate, first_dual=False),),
                      (Account("first", True, False), candidate),
                      (candidate, replace(candidate, first_dual=False)),
                      (candidate, replace(candidate, label="other")),
                      (replace(candidate, foreign=False),)):
            self.api.sor._accounts = items
            with patch.object(self.api.sor, "equity") as send:
                self.assertFalse(verify.check_equity(self.api))
                send.assert_not_called()
        self.assertNotIn("private", self.out.getvalue())

    def test_query_same_account_only_and_redact(self):
        first = Account("private", True, True, True)
        self.api.sor._accounts = (first, Account("other", False, True))
        local = QueryResult("QBal", "PARSED", ({"MCODE": "NTX", "BALN": "123456"},))
        usd = QueryResult("QBalF", "PARSED", ({"CURRENCY": "USD", "DBALN": "123456", "DBALNE": "123456"},))
        with patch.object(self.api.sor, "equity", side_effect=[local, usd]) as send:
            self.assertTrue(verify.check_equity(self.api))
            self.assertEqual([args[0][0] for args in send.call_args_list], [first, first])
            self.assertEqual(send.call_args.kwargs, {"currency": "USD"})
        with patch.object(self.api.sor, "equity", return_value=replace(local, status="UNKNOWN")) as send:
            self.assertFalse(verify.check_equity(self.api))
            self.assertEqual(send.call_count, 1)
        with patch.object(self.api.sor, "equity", side_effect=[local, replace(usd, rows=())]):
            self.assertFalse(verify.check_equity(self.api))
        self.assertNotRegex(self.out.getvalue(), "private|123456")

    def test_explicit_flags_quota_and_no_retries(self):
        with patch.object(verify, "Client") as client, patch.object(verify, "record", return_value=("day", 993)):
            for missing in ([], ["--nearest"], ["--first-dual"]):
                with self.assertRaises(SystemExit):
                    verify.main(["--live", *missing])
            args = ["--live", "--first-dual", "--nearest"]
            self.assertEqual(verify.main(args), 2)
            client.assert_not_called()
            session = client.return_value.__enter__.return_value
            self.assertEqual(verify.main([]), 0)
            self.assertEqual(session.probe.call_count, 2)
            session.login.assert_not_called()
            session.login.side_effect = Error("private")
            with patch.object(verify, "record", return_value=("day", 992)):
                self.assertEqual(verify.main(args), 2)
                session.login.assert_called_once_with("mdc")
            self.assertNotIn("private", self.out.getvalue() + self.err.getvalue())

    def test_sor_repeat_is_offline_only_and_stops_on_failure(self):
        with patch.object(verify, "Client") as client, patch.object(verify, "record", return_value=("day", 1000)):
            for args in (["--live", "--first-dual"], ["--service", "mdc"],
                         ["--repeat", "0"], ["--repeat", "21"]):
                with self.assertRaises(SystemExit):
                    verify.main(["--service", "sor", "--repeat", "3", *args])
            client.assert_not_called()
            session = client.return_value.__enter__.return_value
            self.assertEqual(verify.main(["--service", "sor", "--repeat", "3"]), 0)
            self.assertIn("SOR 試載 OK 3/3", self.out.getvalue())
            session.probe.side_effect = Error("SOR EXIT_UNCONFIRMED | private")
            self.assertEqual(verify.main(["--service", "sor", "--repeat", "3"]), 2)
            self.assertEqual(session.probe.call_count, 4)
            session.login.assert_not_called()
            self.assertNotIn("private", self.err.getvalue())

    def test_csv_roundtrip_and_extra_row(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "bars.csv"
            bars = [KBar("TEST", datetime(2026, 5, 1, 0, 1, tzinfo=TZ), 1, 2, 1, 2, 1)]
            self.assertFalse(verify.csv_matches(path, []))
            write_bars(bars, path)
            self.assertTrue(verify.csv_matches(path, bars))
            self.assertFalse(verify.csv_matches(path, [replace(bars[0], volume=2)]))
            with path.open("a") as out:
                out.write("extra\n")
            self.assertFalse(verify.csv_matches(path, bars))
            with self.assertRaises(SystemExit):
                verify.options(["--live", "--service", "mdc", "--nearest", "--csv", str(path)])

    def test_expiry_and_midnight(self):
        now = datetime(2026, 5, 1, 0, 0, 1, tzinfo=TZ)
        event = Quote("TEST", "TRADE_UPDATE", 20260430, 235959999, 10, 1, 10)
        self.assertTrue(verify.recent(event, now))
        self.assertFalse(verify.recent(event, now + timedelta(minutes=1)))
        self.assertFalse(verify.recent(replace(event, date=20260501), now))
        self.assertFalse(verify.recent(replace(event, price=float("nan")), now))
        invalid = replace(event, time=235999999)
        self.assertFalse(verify.recent(invalid, datetime(2026, 4, 30, 23, 59, 10, tzinfo=TZ)))
        c = Contract("TXF", "TEST", 20260520)
        self.assertEqual(verify.nearest([c], now), c)
        for choices in ([], [c, replace(c, symbol="OTHER")], [replace(c, last_trading_day=20260501), c]):
            self.assertIsNone(verify.nearest(choices, now))

    def test_baseline_alone_or_empty_history_is_not_a_pass(self):
        api = Mock()
        api.mdc.contracts.return_value = [Contract("TXF", "TEST", 20991231)]
        api.mdc.snapshot.return_value = Quote("TEST", "SNAPSHOT", None, None, 445566, 0, 0)
        api.mdc.kbars.return_value = []
        api.mdc.subscribe.return_value = Subscription(1, 0, 1)
        self.assertFalse(verify.check_market(api))
        self.assertNotIn("445566", self.out.getvalue())
        self.assertIn("STREAM INCOMPLETE", self.out.getvalue())
        self.assertIn("CSV INCOMPLETE", self.out.getvalue())

    def test_window_rejected_before_login(self):
        left = ["--start", "2025-01-02 10:00"]
        right = ["--end", "2025-01-02 11:00"]
        with patch.object(verify, "Client") as client:
            for invalid in (left, right, left + right + ["--minutes", "60"],
                            left + ["--end", left[1]], left + ["--end", "2025-01-04 10:00"],
                            left + right + ["--service", "sor"]):
                with self.assertRaises(SystemExit):
                    verify.main(["--live", "--first-dual", "--nearest", *invalid])
            client.assert_not_called()

    def test_fixed_history_is_independent_of_subscription_time(self):
        api = Mock()
        c = Contract("TXF", "TEST", 20991231)
        api.mdc.contracts.return_value = [c]
        api.mdc.snapshot.return_value = Quote(c.symbol, "SNAPSHOT", None, None, 1, 1, 1)
        start = datetime(2025, 1, 2, 10, tzinfo=TZ)

        def collect(contract, receive, *, seconds):
            stamp = datetime.now(TZ)
            receive(Quote(contract.symbol, "TRADE_UPDATE", int(stamp.strftime("%Y%m%d")),
                          int(stamp.strftime("%H%M%S")) * 1000, 1, 1, 2))
            return Subscription(2, 1, 1)

        api.mdc.subscribe.side_effect = collect
        for shift in (0, 1):
            def export(contract, *, start, end, csv_path):
                self.assertEqual((start, end), ("2025-01-02 10:00", "2025-01-02 10:02"))
                left = datetime.fromisoformat(start).replace(tzinfo=TZ)
                rows = [KBar(contract.symbol, left + timedelta(minutes=i+shift), 1, 1, 1, 1, 1)
                        for i in range(2)]
                write_bars(rows, csv_path)
                return rows

            api.mdc.kbars.side_effect = export
            result = verify.check_market(api, start=start.strftime("%Y-%m-%d %H:%M"), end="2025-01-02 10:02")
            self.assertEqual(result, shift == 0)
