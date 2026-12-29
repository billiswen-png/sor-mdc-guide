"""Offline tests of callback ownership, exact overlap and overnight date boundaries."""

import csv
from contextlib import closing
from datetime import date, datetime, timedelta
from io import BytesIO, TextIOWrapper
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile, ZIP_DEFLATED

from bars import store, native
from sormdc import Error, crosscheck_night, daybook, nightdata, nightcheck as check, tape
from sormdc import taifex_feed as feed, verify
from sormdc.models import TZ, Quote, Contract
from sormdc.recovery import _Cursor

DAY = date(2024, 6, 14)
NEXT = date(2024, 6, 17)
OPEN, END = daybook.night_bounds(DAY)
CODE = "TXF.2407"


def label(s):
    t = datetime.fromtimestamp(s, TZ)
    return [int(t.strftime("%Y%m%d")), int(t.strftime("%H%M%S")) * 1000]


def quote(s, total, size=1, state="TRADE_UPDATE"):
    return Quote(CODE, state, *label(s), 10, size, total)


def candle(s, volume=1, flags=37):
    return [*label(s + 60), 10, 10, 10, 10, volume, flags]


def tick(s, qty=1):
    return [*label(s), 10, qty, 37]


def zip_bytes(stamps, target=NEXT):
    raw = BytesIO()
    with ZipFile(raw, "w", compression=ZIP_DEFLATED) as z:
        with TextIOWrapper(z.open(feed.name(target) + ".csv", "w"), "cp950", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(feed.COLUMNS)
            for stamp in stamps:
                d, t = label(stamp)
                w.writerow([d, "TX", "202407", f"{t // 1000:06d}", 10, 2, "-", "-", ""])
    return raw.getvalue()


class Recorder(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))
        self.book = self.enterContext(store.database(self.path, "mdc", CODE))
        tape.check_session(self.book, OPEN, END)
        self.book.start("night-follow", OPEN, None)
        self.cursor = _Cursor()
        self.t = tape.Journal(self.book, self.cursor, OPEN + 13, OPEN, END)

    def send(self, q, received=OPEN + 24):
        return self.t.quote(q, {}, received, verify.recent)

    def test_baseline_repeated_and_same_stamp_distinct(self):
        self.assertFalse(self.send(quote(OPEN, 100, state="BASELINE")))
        self.assertTrue(self.send(quote(OPEN + 14, 101)))
        self.assertFalse(self.send(quote(OPEN + 14, 101)))
        self.assertTrue(self.send(quote(OPEN + 14, 102)))
        self.assertTrue(self.send(quote(OPEN + 14, 107)))
        self.t.flush()
        self.assertEqual(self.book.db.execute("select decision from feed_tape order by seq").fetchall(),
                         [(x,) for x in ("BASELINE", "ACCEPT", "DUPLICATE", "ACCEPT", "JUMP")])
        self.assertFalse(self.book.rows())

    def test_restart_preserves_watermark(self):
        self.send(quote(OPEN, 100, state="BASELINE"))
        self.send(quote(OPEN + 10, 101))
        self.t.flush()
        self.t = tape.Journal(self.book, _Cursor(), OPEN + 23, OPEN, END)
        with self.assertRaises(Error):
            self.send(quote(OPEN + 23, 100, state="BASELINE"))
        self.send(quote(OPEN + 23, 101, state="BASELINE"))
        self.assertFalse(self.send(quote(OPEN + 23, 101)))
        self.assertTrue(self.send(quote(OPEN + 23, 102)))

    def test_only_history_owns_join_minute(self):
        wire = [candle(OPEN, 11, 20)]
        self.t.candles(wire, OPEN + 61)
        self.assertEqual(self.t.put(wire + wire, OPEN + 61, store), [])
        self.assertFalse(self.book.rows())
        self.assertEqual(self.book.db.execute("select v,decision from join_bars").fetchall(), [(11, "PENDING")])
        self.t.put([candle(OPEN, 10)] * 2, OPEN + 61, store)
        self.assertEqual(self.book.rows()[0].volume, 10)
        self.assertEqual(self.book.duplicates, 1)
        self.assertEqual(self.book.db.execute("select v,decision from join_bars").fetchall(),
                         [(11, "VOLUME_DIFFERENT")])
        self.assertEqual(self.book.db.execute("select v from candle_tape").fetchone(), (11,))

    def test_history_check_on_join_does_not_add_volume(self):
        self.t.put([candle(OPEN, 12, 20)], OPEN + 61, store)
        api = Mock()
        api.mdc.kbars.return_value = [Mock(symbol=CODE, start=datetime.fromtimestamp(OPEN, TZ),
                                          open=10, high=10, low=10, close=10, volume=10)]
        daybook._confirm(self.book, api, Mock(symbol=CODE), OPEN, OPEN + 60)
        self.assertEqual(self.book.rows()[0].volume, 10)
        self.assertEqual(self.book.db.execute("select decision from join_bars").fetchone(),
                         ("VOLUME_DIFFERENT",))

    def test_later_live_close_is_not_held_and_conflicts_still_visible(self):
        self.t.put([candle(OPEN + 60, 8, 20)], OPEN + 121, store)
        result = self.t.put([candle(OPEN + 60, 9)], OPEN + 121, store)
        self.assertEqual(result[0][-1], "CONFLICT")
        self.assertEqual(self.book.rows()[0].state, "CONFLICT")

    def test_window_cannot_be_reused_for_another_day(self):
        with self.assertRaises(Error):
            tape.check_session(self.book, OPEN + 86400, END + 86400)

    def test_conflicting_join_candidates_fail(self):
        self.t.put([candle(OPEN, 2, 20)], OPEN + 61, store)
        with self.assertRaises(Error):
            self.t.put([candle(OPEN, 3, 20)], OPEN + 61, store)


class NightBoundaries(unittest.TestCase):
    def test_after_midnight_and_weekend(self):
        self.assertEqual((END - OPEN) // 60, 840)
        self.assertEqual(nightdata.dates(DAY, NEXT), (OPEN, END))
        with self.assertRaises(Error):
            nightdata.dates(DAY, DAY + timedelta(days=1))
        with patch.object(nightdata.time, "time", return_value=END + 58), self.assertRaises(Error):
            nightdata.dates(DAY, NEXT)
        with self.assertRaises(Error):
            daybook.night_bounds(NEXT + timedelta(days=5))

    def test_no_login_outside_selected_night(self):
        with patch.object(daybook, "Client") as client, self.assertRaises(Error):
            daybook.watch_night(".", evening=DAY)
        client.assert_not_called()

    def test_file_day_after_a_weekend(self):
        data = feed.FileData(zip_bytes([OPEN, OPEN + 539 * 60, OPEN + 540 * 60, END - 1]), None)
        parsed = feed.parse(data, NEXT, "202407", range(840), evening=DAY)
        self.assertEqual(sorted(parsed), [0, 539, 540, 839])
        with self.assertRaises(Error):
            feed.parse(data, NEXT, "202407", range(840), evening=DAY - timedelta(days=1))

    def test_midnight_not_sorted_by_clock_only(self):
        raw = feed.FileData(zip_bytes([OPEN + 540 * 60, OPEN + 539 * 60]), None)
        with self.assertRaises(Error):
            feed.parse(raw, NEXT, "202407", evening=DAY)

    def test_day_only_is_not_a_valid_night(self):
        t = int(datetime(2024, 6, 17, 8, 46, tzinfo=TZ).timestamp())
        with self.assertRaises(Error):
            feed.parse(feed.FileData(zip_bytes([t]), None), NEXT, "202407", evening=DAY)

    def test_midnight_candle_start(self):
        got = check._minute_rows([candle(OPEN + 539 * 60)], OPEN, END, False)
        self.assertEqual(list(got), [539])

    def test_millisecond_twins_and_overlap_keep_multiplicity(self):
        edge = OPEN + 900
        rows = [tick(edge - 1), tick(edge - 1), tick(edge), tick(edge)]
        dst = {}
        prev, _ = check._merge(rows, OPEN, OPEN, None, dst)
        _, repeated = check._merge(rows, edge, OPEN, prev, dst)
        self.assertEqual((repeated, dst[14].volume, dst[15].volume), (4, 2, 2))

    def test_different_overlap_rejected(self):
        with self.assertRaises(Error):
            check._merge([tick(OPEN + 900)], OPEN + 900, OPEN, [tick(OPEN + 899)], {})

    def test_exact_five_second_edges_are_compared_but_owned_only_once(self):
        edge = OPEN + 900
        rows = [tick(edge - 5), tick(edge - 5), tick(edge), tick(edge + 5)]
        dst = {}
        prev, _ = check._merge(rows, OPEN, OPEN, None, dst)
        _, repeated = check._merge(rows, edge, OPEN, prev, dst)
        self.assertEqual((repeated, dst[14].volume, dst[15].volume), (4, 2, 2))
        for cropped in (rows[1:], rows[:-1]):
            with self.assertRaises(Error):
                check._merge(cropped, edge, OPEN, prev, {})

    def test_timestamp_size_and_source(self):
        for row in ([20240614, 156000000, 10, 1, 37], tick(OPEN, 0),
                    [*label(OPEN), 10, 1, 20], tick(OPEN - 7)):
            with self.assertRaises(Error):
                check._merge([row], OPEN, OPEN, None, {})

    def test_adjacent_count_and_size(self):
        plan = list(nightdata.plan(OPEN))
        self.assertEqual(len(plan), 58)
        self.assertEqual(plan[-1][1] + nightdata.WIDTH, END)
        self.assertEqual(nightdata.MAX_COST, 60)
        self.assertEqual(len(set(p[2] for p in plan)), 58)

    def test_native_rejects_misaligned_blocks_before_sdk(self):
        engine = Mock(root=b"TXF", subscribed=False, active=None)
        with self.assertRaises(native.Problem):
            native.History.postclose(engine, OPEN + 60, "prints", 120)
        engine.api.mdca_history_request.assert_not_called()

    def test_midnight_reconnect_uses_new_date_and_same_month(self):
        midnight = OPEN + 540 * 60
        now = [midnight - 20]
        events, clients, budget, accepted = [], [], [], []

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls.fromtimestamp(now[0], tz)

        def usage(_):
            day = Clock.now(TZ).date().isoformat()
            budget.append(day)
            return day, 0

        def connect():
            api = Mock()
            api.__enter__ = Mock(return_value=api)
            api.__exit__ = Mock(return_value=False)
            api.mdc.contracts.return_value = [Contract("TXF", CODE, 20240717)]
            api._sessions = {"mdc": object()}
            clients.append(api)
            return api

        def stream(api, contract, left, handle, end, beat):
            self.assertEqual(contract.symbol, CODE)
            t = now[0]
            handle("BASELINE", {"TotalVolume": len(clients) * 10}, t)
            handle("BAR_TRACE", [candle(t // 60 * 60 - 60)], t)
            handle("CLOSED_BARS", [candle(t // 60 * 60 - 60)], t)
            fields = dict(zip(("Date", "Time"), label(t)))
            fields.update(Volume=1, LastPrice=10, TotalVolume=10 * len(clients) + 1)
            handle("TRADE_UPDATE", fields, t)
            if len(clients) == 1:
                now[0] += 90
                api._sessions.clear()
                raise daybook.StreamLost()
            return "CLOSED"

        with TemporaryDirectory() as out, patch.object(daybook, "datetime", Clock), \
                patch.object(daybook.time, "time", side_effect=lambda: now[0]), \
                patch.object(daybook, "Client", side_effect=connect), \
                patch.object(daybook, "_feed", side_effect=stream), \
                patch.object(daybook, "_wait_route", return_value=True), \
                patch.object(daybook, "_supported", return_value=True), \
                patch.object(verify, "record", side_effect=usage):
            r = daybook.watch_night(out, evening=DAY, on_tick=accepted.append,
                                  on_status=lambda state, n: events.append(state), reconnects=1,
                                  host="offline.invalid:1", username="unused", password="unused")
        self.assertEqual((r.status, r.restored, r.gaps), ("RECORDED", 1, 1))
        self.assertEqual({q.date for q in accepted}, {20240614, 20240615})
        self.assertEqual(set(budget), {"2024-06-14", "2024-06-15"})
        self.assertLess(events.index("SAME_CONTRACT"), events.index("RESTORED"))
        self.assertEqual(len(clients), 2)


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.obs, self.history, self.out = (self.base / n for n in ("watch", "history", "out"))
        with store.database(self.obs, "mdc", CODE) as book:
            tape.check_session(book, OPEN, END)
            book.start("night-follow", OPEN, None)
            t = tape.Journal(book, _Cursor(), OPEN, OPEN, END)
            t.quote(quote(OPEN, 1, state="BASELINE"), {}, OPEN, verify.recent)
            t.quote(quote(OPEN + 1, 2), {}, OPEN + 1, verify.recent)
            t.flush()
            t.put([candle(OPEN, 2, 20)], OPEN + 61, store)
            book.finish("CLOSED")
        self.stamps = [OPEN + 60 * i + 10 for i in range(840) if i != 50]
        self.archive = self.base / "archive.zip"
        self.archive.write_bytes(zip_bytes(self.stamps))
        api = Mock()
        api.mdc.contracts.return_value = [Mock(root="TXF", symbol=CODE, last_trading_day=20240717)]
        api.mdc._symbol.return_value = CODE

        def fetch(service, cmd, kind, symbol, start):
            self.assertEqual((service, cmd, symbol), ("mdc", "postclose", CODE))
            if kind == "prints":
                return [tick(t) for t in self.stamps if start <= t < start + 900]
            return [candle(s - 10, flags=33 if s == END - 50 else 37) for s in self.stamps]
        api._send.side_effect = fetch
        with patch.object(nightdata, "Client") as factory, patch.object(verify, "record", return_value=("2024-06-17", 0)):
            factory.return_value.__enter__.return_value = api
            saved = nightdata.collect_night(self.obs, self.history, evening=DAY, trading_day=NEXT)
        self.assertEqual(saved, 58)
        self.assertEqual(api._send.call_count, 58)
        factory.return_value.__exit__.assert_called_once()

    def run_check(self):
        with patch.object(nightdata, "Client") as api, patch.object(feed, "download") as net:
            result = crosscheck_night(self.obs, self.history, self.out, archive=self.archive)
        api.assert_not_called()
        net.assert_not_called()
        return result

    def test_full_offline_comparison(self):
        r = self.run_check()
        self.assertEqual((r.matched, r.empty, r.differences, r.requests), (839, 1, 0, 0))
        self.assertEqual(r.status, "MATCH")
        rep = nightdata.read(self.out / "summary.json")
        self.assertEqual(rep["reconstructed"], ["2024-06-15T04:59+08:00"])
        self.assertEqual(rep["join_differences"], 1)
        with (self.out / "minutes.csv").open(encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(len(rows), 840)
        self.assertEqual(rows[50]["result"], "NO_PRINTS")
        self.assertEqual(rows[0]["mdc_volume"], "1")

    def test_exact_trade_missing_on_one_side(self):
        self.archive.write_bytes(zip_bytes(self.stamps[:-1]))
        r = self.run_check()
        self.assertEqual((r.status, r.matched, r.empty, r.differences), ("DIFFERENT", 838, 1, 1))

    def test_minute_matches_but_second_does_not(self):
        self.archive.write_bytes(zip_bytes([self.stamps[0] + 1, *self.stamps[1:]]))
        self.assertEqual(self.run_check().differences, 1)

    def test_changed_history_stops(self):
        with (self.history / "prints-17.json").open("ab") as f:
            f.write(b" ")
        with self.assertRaises(Error):
            self.run_check()
        self.assertFalse(self.out.exists())

    def test_changed_observation_stops(self):
        with closing(sqlite3.connect(self.obs / "mdc.sqlite3")) as db, db:
            db.execute("DELETE FROM join_bars")
        with self.assertRaises(Error):
            self.run_check()

    def test_budget_stops_before_login(self):
        with patch.object(nightdata, "Client") as api, patch.object(verify, "record", return_value=("2024-06-17", 941)):
            with self.assertRaises(Error):
                nightdata.collect_night(self.obs, self.base / "new", evening=DAY, trading_day=NEXT)
        api.assert_not_called()
