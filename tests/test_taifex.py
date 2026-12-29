"""Offline regression cases for the public download and the two-source audit."""

from contextlib import redirect_stderr, redirect_stdout
import csv
from datetime import date, datetime
from email.message import Message
import hashlib
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from zipfile import ZipFile, ZIP_DEFLATED

from bars import store
from sormdc import Error, crosscheck_day, exchange, postclose, recheck, taifex
from sormdc import taifex_feed as feed
from sormdc.models import TZ

DAY = date(2026, 12, 29)
BEGIN = int(datetime(2026, 12, 29, 8, 45, tzinfo=TZ).timestamp())
MONTH = "202701"
MEMBER = "Daily_2026_12_29.csv"
MODIFIED = "Mon, 28 Dec 2026 21:10:54 GMT"


def trade(clock, price=10, size=2, expiry=MONTH, day="20261229", product="TX"):
    return [day, product, expiry, clock, price, size, "-", "-", ""]


def archive(rows, *, filename=MEMBER, header=feed.COLUMNS, charset="cp950"):
    buf = StringIO()
    csv.writer(buf).writerows([header, *rows])
    raw = BytesIO()
    with ZipFile(raw, "w", ZIP_DEFLATED) as bundle:
        bundle.writestr(filename, buf.getvalue().encode(charset))
    return feed.FileData(raw.getvalue(), MODIFIED)


def full():
    return [trade(datetime.fromtimestamp(s, TZ).strftime("%H%M%S"))
            for s in range(BEGIN, BEGIN + 18000, 60)]


class PublicArchive(unittest.TestCase):
    def test_single_month_both_sides_and_same_second_order(self):
        rows = [trade("084459"), trade("084500", 11), trade("084500", 13, 4),
                trade("084500", 13, 4), trade("084559", 9), trade("084600"),
                trade("130100", expiry=MONTH + "/202702"),
                trade("130100", expiry="202702"), trade("130100", product="MTX"),
                trade("134459"), trade("134500")]
        rows[1][-1] = "*"
        for charset in ("cp950", "utf-8-sig"):
            result = feed.parse(archive(rows, charset=charset), DAY, MONTH, {0})
            self.assertEqual(list(result), [0, 1, 299])
            self.assertEqual(result[0].ohlcv(), (11, 13, 9, 9, 6))
            self.assertEqual(result[0].grouped, {(0, 11): 1, (0, 13): 4, (59, 9): 1})
            self.assertIsNone(result[1].grouped)

    def test_calendar_dates_across_holiday_and_night_only(self):
        rows = [trade("150000", day="20261224"), trade("010101", day="20261225")]
        self.assertIsNone(feed.parse(archive(rows), DAY, MONTH))
        self.assertEqual(len(feed.parse(archive(rows + full()), DAY, MONTH)), 300)

    def test_bad_headers_zip_members_or_dates(self):
        for item in [archive([], header=feed.COLUMNS[:-1]),
                     archive([trade("084500")], filename="../" + MEMBER),
                     archive([trade("084500")], filename=MEMBER.replace("29", "28")),
                     archive([trade("084500", day="20261228")]),
                     archive([trade("134400", expiry="202702")]),
                     archive([trade("134400", day="20260231")]),
                     feed.FileData(b"not a ZIP", None)]:
            with self.assertRaises(Error):
                feed.parse(item, DAY, MONTH)

    def test_invalid_row_and_reversed_prints_rejected(self):
        for rows in ([trade("134460")], [trade("1345000")], [trade("084550"), trade("084545")],
                     [trade("134400", size=3)], [trade("134400", size=0)],
                     [trade("134400", price="nan")], [trade("134400", price="1.5")],
                     [trade("134400")[:-1]]):
            with self.assertRaises(Error):
                feed.parse(archive(rows), DAY, MONTH)

    def test_date_and_month_are_independent(self):
        self.assertEqual(exchange._month("TXF.2701", DAY), MONTH)
        for code in ("TX.2701", "TXF.2611", "TXF.2713", "TXF.2901", "TXF.NEAR"):
            with self.assertRaises(Error):
                exchange._month(code, DAY)

    @patch.object(feed.request, "build_opener")
    def test_exact_https_only_and_conditional_header(self, opener):
        url = feed.BASE + "Daily_2026_12_29.zip"
        response = Mock()
        response.status = 200
        response.geturl.return_value = url
        response.headers = Message()
        response.headers["Content-Type"] = "application/zip"
        response.headers["Content-Length"] = "3"
        response.read.return_value = b"zip"
        op = opener.return_value.open
        op.return_value.__enter__.return_value = response
        self.assertEqual(feed.download(DAY, MODIFIED).content, b"zip")
        req = op.call_args.args[0]
        self.assertEqual(req.full_url, url)
        self.assertIsNone(req.data)
        self.assertEqual(req.get_header("If-modified-since"), MODIFIED)
        self.assertNotIn("Authorization", req.headers)
        response.read.return_value = b"x"
        with self.assertRaises(Error):
            feed.download(DAY)
        op.side_effect = HTTPError(url, 304, "cached", {}, None)
        self.assertIsNone(feed.download(DAY, MODIFIED))
        with self.assertRaises(Error):
            feed.download(DAY)

    @patch.object(feed, "download")
    @patch.object(feed.time, "sleep")
    def test_wait_reuses_only_last_modified_not_the_night_payload(self, sleep, get):
        night = archive([trade("024501")])
        get.side_effect = [night, None, archive(full())]
        status = Mock()
        _, bars, n = feed.acquire(DAY, MONTH, None, 30, status)
        self.assertEqual((len(bars), n, status.call_count), (300, 3, 2))
        self.assertEqual(get.call_args.args, (DAY, MODIFIED))
        self.assertEqual(sleep.call_count, 2)

    @patch.object(feed.time, "sleep")
    @patch.object(feed, "download", return_value=None)
    def test_pending_has_bounded_retry(self, get, sleep):
        self.assertEqual(feed.acquire(DAY, MONTH, None, 0, None), (None, None, 1))
        sleep.assert_not_called()
        self.assertEqual(feed.acquire(DAY, MONTH, None, 240, None), (None, None, 49))
        self.assertEqual(get.call_count, 50)
        with self.assertRaises(Error):
            feed.acquire(DAY, MONTH, None, 241, None)

    @patch.object(feed, "datetime", wraps=datetime)
    @patch.object(feed.time, "sleep")
    @patch.object(feed.request, "build_opener")
    def test_morning_wait_discards_non_archives_and_rechecks_exact_url(self, opener, sleep, now):
        now.now.return_value = datetime(2026, 12, 29, 5, 6, tzinfo=TZ)
        url = feed.BASE + feed.name(DAY) + ".zip"

        def reply(media, payload):
            r = Mock(status=200, headers=Message())
            r.geturl.return_value = url
            r.headers["Content-Type"] = media
            r.headers["Content-Length"] = str(len(payload))
            r.read.return_value = payload
            ctx = Mock()
            ctx.__enter__ = Mock(return_value=r)
            ctx.__exit__ = Mock(return_value=False)
            return ctx

        good = archive([trade("045959")])
        op = opener.return_value.open
        op.side_effect = [HTTPError(url, 503, "", {}, None), reply("text/html", b"wait"),
                          reply("application/zip", b""), TimeoutError(),
                          reply("application/zip", good.content)]
        events = []
        data, bars, attempts = feed.acquire(DAY, MONTH, None, 30,
                                            lambda *args: events.append(args),
                                            evening=date(2026, 12, 28))
        self.assertEqual((data.content, list(bars), attempts), (good.content, [839], 5))
        self.assertEqual(events, [("RETRY_HTTP_503", 1), ("RETRY_HTML", 2),
                                  ("RETRY_EMPTY", 3), ("RETRY_TIMEOUT", 4)])
        self.assertEqual([c.args[0].full_url for c in op.call_args_list], [url] * 5)
        self.assertEqual([c.args for c in sleep.call_args_list], [(300,)] * 4)

    @patch.object(feed, "datetime", wraps=datetime)
    @patch.object(feed.time, "sleep")
    @patch.object(feed, "download")
    def test_transient_failure_requires_explicit_current_night_and_has_limit(self, get, sleep, now):
        evening = date(2026, 12, 28)
        get.side_effect = feed._Temporary("HTTP_503")
        now.now.return_value = datetime(2026, 12, 29, 5, 6, tzinfo=TZ)
        for day, start, wait in [(DAY, evening, 0), (DAY, None, 30), (evening, evening, 30)]:
            with self.assertRaisesRegex(Error, "HTTP_503"):
                feed.acquire(day, MONTH, None, wait, None, evening=start)
        sleep.assert_not_called()
        get.reset_mock()
        with self.assertRaisesRegex(Error, "HTTP_503"):
            feed.acquire(DAY, MONTH, None, 240, None, evening=evening)
        self.assertEqual((get.call_count, sleep.call_count), (49, 48))

    @patch.object(feed, "datetime", wraps=datetime)
    @patch.object(feed.time, "sleep")
    @patch.object(feed.request, "build_opener")
    def test_night_wait_rejects_redirect_access_errors_tls_and_invalid_file(self, opener, sleep, now):
        now.now.return_value = datetime(2026, 12, 29, 5, 6, tzinfo=TZ)
        evening = date(2026, 12, 28)
        for exc in [HTTPError(feed.BASE, n, "", {}, None) for n in (302, 401, 403, 429)] + [
                feed.ssl.SSLCertVerificationError()]:
            opener.return_value.open.side_effect = exc
            with self.assertRaises(Error):
                feed.acquire(DAY, MONTH, None, 30, None, evening=evening)
        for bad in (feed.FileData(b"bad zip", None), archive([trade("043000", day="20261228")])):
            with patch.object(feed, "download", return_value=bad), self.assertRaises(Error):
                feed.acquire(DAY, MONTH, None, 30, None, evening=evening)
        sleep.assert_not_called()


class Crosscheck(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.source = self.home / "mdc"
        self.path = self.source / "mdc.sqlite3"
        self.out = self.home / "checked"
        self.archive = self.home / "daily.zip"
        with store.database(self.source, "mdc", "TXF.2701") as book, book.db:
            book.db.executemany("INSERT INTO minutes VALUES(?,?,?,?,?,?,?)",
                                [(s, 10, 10, 10, 10, 1, "CLOSED")
                                 for s in range(BEGIN, BEGIN + 18000, 60)])
        timer = patch("sormdc.recheck.time.time", return_value=BEGIN + 36000)
        self.addCleanup(timer.stop)
        timer.start()

    def run_audit(self, rows):
        self.archive.write_bytes(archive(rows).content)
        return crosscheck_day(self.source, self.out, day=DAY, archive=self.archive)

    def test_readback_and_digests_without_accessing_broker_or_web(self):
        before = self.path.read_bytes()
        with patch.object(recheck, "Client") as broker, patch.object(feed, "download") as http:
            r = self.run_audit(full())
        broker.assert_not_called()
        http.assert_not_called()
        self.assertEqual((r.status, r.matched, r.differences, r.requests), ("MATCH", 300, (), 0))
        self.assertEqual(self.path.read_bytes(), before)
        record = json.loads((self.out / "summary.json").read_text())
        self.assertEqual(record["field_matches"], dict.fromkeys(exchange.FIELDS, 300))
        self.assertEqual(record["second_checks"], 0)
        for filename, digest in record["files"].items():
            self.assertEqual(digest, hashlib.sha256((self.out / filename).read_bytes()).hexdigest())
        self.assertEqual(len((self.out / "differences.csv").read_text().splitlines()), 1)
        with self.assertRaises(Error):
            self.run_audit(full())

    def test_each_field_and_missing_minute_reported(self):
        rows = full()
        rows[256][5] = "4"
        rows[-1][4] = "11"
        del rows[0]
        result = self.run_audit(rows)
        self.assertEqual(result.status, "INCOMPLETE")
        self.assertEqual(result.matched, 297)
        self.assertEqual(result.differences, (("08:45", "MISSING_TX"), ("13:01", "volume"),
                                              ("13:44", "open|high|low|close")))
        with (self.out / "differences.csv").open(encoding="utf-8-sig") as f:
            issues = list(csv.DictReader(f))
            self.assertEqual(issues[0]["taifex_close"], "")
            self.assertEqual(issues[1]["volume_mdc_minus_tx"], "-1")

    def add_seconds(self, proof=True, legacy=False):
        with store.database(self.source, "mdc", "TXF.2701") as book, book.db:
            db = book.db
            db.execute("CREATE TABLE postclose (start, method, sdk_flags, tick_count)")
            db.execute("INSERT INTO postclose SELECT start,'SDK_CLOSED',37,0 FROM minutes")
            last = BEGIN + 299 * 60
            db.execute("UPDATE postclose SET method='TICK_REBUILT',sdk_flags=33,tick_count=1 "
                       "WHERE start=?", (last,))
            if not legacy:
                db.execute("CREATE TABLE postclose_seconds(start,buckets,sha256)")
                if proof:
                    db.execute("INSERT INTO postclose_seconds VALUES(?,?,?)",
                               (last, *recheck._seconds_digest({(0, 10): 1})))

    def test_legacy_has_no_subminute_claim(self):
        self.add_seconds(legacy=True)
        self.assertEqual(self.run_audit(full()).second_matches, ())

    def test_equal_ohlcv_but_different_seconds(self):
        self.add_seconds()
        rows = full()
        rows[-1][3] = "134459"
        r = self.run_audit(rows)
        self.assertEqual(r.status, "DIFFERENT")
        self.assertEqual(r.differences, (("13:44", "second_price_volume"),))

    def test_summary_only_when_proofs_exist(self):
        self.add_seconds()
        self.assertEqual(self.run_audit(full()).second_matches, ("13:44",))

    def test_missing_proof_is_not_legacy(self):
        self.add_seconds(proof=False)
        with self.assertRaises(Error):
            self.run_audit(full())
        self.assertFalse(self.out.exists())

    def test_pending_cli_not_success_and_no_output(self):
        self.archive.write_bytes(archive([trade("010000")]).content)
        with redirect_stdout(StringIO()):
            code = taifex.main(["--date", DAY.isoformat(), "--source", str(self.source),
                                "--out", str(self.out), "--archive", str(self.archive)])
        self.assertEqual(code, 3)
        self.assertFalse(self.out.exists())

    def test_mutation_stops_audit(self):
        def change(*_):
            with store.database(self.source, "mdc", "TXF.2701") as book, book.db:
                book.db.execute("UPDATE minutes SET v=2")
            return archive(full())
        with patch.object(feed, "download", side_effect=change), self.assertRaises(Error):
            crosscheck_day(self.source, self.out, day=DAY)
        self.assertFalse(self.out.exists())

    def test_no_request_if_conflict_in_source(self):
        with store.database(self.source, "mdc", "TXF.2701") as book, book.db:
            book.db.execute("UPDATE minutes SET state='CONFLICT' WHERE start=?", (BEGIN,))
        with patch.object(feed, "download") as http, self.assertRaises(Error):
            crosscheck_day(self.source, self.out, day=DAY)
        http.assert_not_called()

    def test_chain_validates_before_login_and_preserves_pending_status(self):
        mdc_out = self.home / "verified"
        args = ["--source", str(self.source), "--date", DAY.isoformat(), "--live",
                "--out", str(mdc_out), "--taifex-out"]
        with patch.object(postclose, "recheck_day") as check, patch.object(postclose, "record") as usage:
            usage.return_value = (DAY.isoformat(), 0)
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                postclose.main(args + [str(mdc_out)])
            check.assert_not_called()
            with patch.object(taifex, "run", return_value=3) as run, redirect_stdout(StringIO()):
                self.assertEqual(postclose.main(args + [str(self.out), "--wait-minutes", "10"]), 3)
            check.assert_called_once()
            run.assert_called_once_with(mdc_out, self.out, DAY, 10)
