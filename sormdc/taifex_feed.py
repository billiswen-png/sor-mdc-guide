"""TAIFEX public Daily CSV ZIP. No cookies, broker client or credentials."""

import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import hashlib
import http.client
import io
from pathlib import Path
import re
import ssl
import sys
import time
from urllib import error, request
from zipfile import BadZipFile, LargeZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED
import zlib

from .channel import Error
from .models import TZ

BASE = "https://www.taifex.com.tw/file/taifex/Dailydownload/DailydownloadCSV/"
MAX_ZIP = 64 << 20
MAX_CSV = 512 << 20
COLUMNS = ("成交日期", "商品代號", "到期月份(週別)", "成交時間", "成交價格",
           "成交數量(B+S)", "近月價格", "遠月價格", "開盤集合競價")
INTERVAL = 300


class _Temporary(Error):
    """A transient response is never eligible for parsing or archiving."""

    def __init__(self, reason):
        super().__init__(f"期交所暫時無法提供檔案（{reason}），請稍後重試。")
        self.reason = reason


@dataclass(frozen=True)
class FileData:
    content: bytes
    modified: str | None

    @property
    def sha256(self):
        return hashlib.sha256(self.content).hexdigest()


@dataclass
class Candle:
    first: int
    high: int
    low: int
    last: int
    volume: int
    trades: int = 1
    grouped: dict | None = None

    def update(self, price, quantity):
        self.high = max(self.high, price)
        self.low = min(self.low, price)
        self.last = price
        self.volume += quantity
        self.trades += 1

    def ohlcv(self):
        return self.first, self.high, self.low, self.last, self.volume


def name(day):
    return day.strftime("Daily_%Y_%m_%d")


class _FixedOrigin(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _context():
    context = ssl.create_default_context()
    # Some Python.org distributions on macOS ship without a default CA file.
    # Use the system bundle while retaining hostname and chain validation.
    if sys.platform == "darwin" and Path("/etc/ssl/cert.pem").is_file():
        context.load_verify_locations(cafile="/etc/ssl/cert.pem")
    return context


def _modified(value):
    # Only ever reflect a valid HTTP date into a conditional request.
    if value and re.fullmatch(r"[A-Za-z]{3}, [0-9]{2} [A-Za-z]{3} [0-9]{4} "
                              r"[0-9]{2}:[0-9]{2}:[0-9]{2} GMT", value):
        return value
    return None


def download(day, previous=None):
    """One HTTPS GET for an exact date. A 304 only preserves a pending state."""
    url = BASE + name(day) + ".zip"
    headers = {"Accept": "application/zip", "Cache-Control": "no-cache"}
    if _modified(previous):
        headers["If-Modified-Since"] = previous
    try:
        client = request.build_opener(_FixedOrigin(), request.HTTPSHandler(context=_context()))
        with client.open(request.Request(url, headers=headers), timeout=35) as r:
            size = r.headers.get("Content-Length")
            if (r.status != 200 or r.geturl() != url
                    or size is not None and not 0 <= int(size) <= MAX_ZIP):
                raise Error("期交所回覆類型、網址或檔案大小不符。")
            media = r.headers.get_content_type()
            if media == "text/html":
                raise _Temporary("HTML")
            if media not in ("application/zip", "application/octet-stream", "application/x-zip-compressed"):
                raise Error("期交所回覆類型不符。")
            raw = r.read(MAX_ZIP + 1)
            if not raw and (size is None or int(size) == 0):
                raise _Temporary("EMPTY")
            if not 0 < len(raw) <= MAX_ZIP or size is not None and len(raw) != int(size):
                raise Error("期交所檔案不完整或超過大小上限。")
            return FileData(raw, _modified(r.headers.get("Last-Modified")))
    except error.HTTPError as exc:
        exc.close()
        if (exc.code == 304 and _modified(previous)) or (
                exc.code == 404 and day == datetime.now(TZ).date()):
            return None
        if exc.code in (408, 500, 502, 503, 504):
            raise _Temporary(f"HTTP_{exc.code}") from None
        raise Error(f"期交所下載失敗，HTTP {exc.code}。請核對交易日及下載範圍。") from None
    except (OSError, ValueError, http.client.HTTPException) as exc:
        if isinstance(getattr(exc, "reason", exc), TimeoutError):
            raise _Temporary("TIMEOUT") from None
        raise Error("無法安全下載期交所檔案，請檢查網路、TLS 信任設定或改用官方 ZIP。") from None


def _local(path):
    p = Path(path).expanduser()
    if p.is_symlink() or not p.is_file() or not 0 < p.stat().st_size <= MAX_ZIP:
        raise Error("請指定期交所原始 CSV 版 ZIP。")
    with p.open("rb") as f:
        return FileData(f.read(MAX_ZIP + 1), None)


def _minute(clock):
    if not re.fullmatch("[0-9]{6}", clock):
        raise Error("逐筆成交時間必須為 HHMMSS。")
    h, m, s = int(clock[:2]), int(clock[2:4]), int(clock[4:])
    if h >= 24 or m >= 60 or s >= 60:
        raise Error("逐筆時間超出範圍。")
    return h * 60 + m - (8 * 60 + 45)


def _read(stream, day, month, focus, evening=None):
    expected = day.strftime("%Y%m%d")
    if evening is not None:
        first = evening.strftime("%Y%m%d")
        second = (evening + timedelta(days=1)).strftime("%Y%m%d")
    rows = csv.reader(stream, strict=True)
    if tuple(v.strip() for v in next(rows, [])) != COLUMNS:
        raise Error("請使用官方期貨每筆成交 CSV，欄位不符。")
    previous = ""
    dates = set()
    minutes = {}
    day_present = target_night = False
    for row in rows:
        if len(row) != len(COLUMNS):
            raise Error("逐筆檔列長度不正確。")
        if row[1].strip() != "TX":
            continue
        d, _, expiry, clock, price, both, near, far, auction = (x.strip() for x in row)
        index = _minute(clock)
        if d not in dates:
            # A Monday file may include Thursday evening and Friday
            # morning across a holiday, as well as Monday's day session.
            if not re.fullmatch("[0-9]{8}", d) or d > expected:
                raise Error("逐筆日期無法辨識或晚於指定交易日。")
            date.fromisoformat(d)
            dates.add(d)
        if evening is not None:
            minute = index + 525
            if 525 <= minute < 825 and d == expected:
                continue
            if minute >= 900 and d == first:
                index = minute - 900
            elif minute < 300 and d == second:
                index = minute + 540
            else:
                raise Error("期交所檔案含其他夜盤日期或時段，請核對實際開盤日及歸屬日。")
        elif not 0 <= index < 300:
            if expiry == month and (d == expected and clock < "050100"
                                    or d < expected and clock >= "150000"):
                target_night = True
            continue
        if evening is None and d != expected:
            raise Error("檔案含其他日期的 TX 日盤。")
        day_present = True
        if expiry != month:
            continue  # Other month or a calendar spread, never a substitute.
        if (d + clock < previous or near not in ("-", "") or far not in ("-", "")
                or auction not in ("", "*")):
            raise Error("TX 成交順序或單式契約欄位不符。")
        previous = d + clock
        if (not re.fullmatch(r"[0-9]{1,12}(?:\.0+)?", price)
                or not re.fullmatch("[0-9]{1,16}", both) or int(both) % 2):
            raise Error("TX 價格或成交數量 B+S 無法換算。")
        p, v = int(price.split(".")[0]), int(both) // 2
        if not p or not v:
            raise Error("成交價及成交量應大於零。")
        # File order determines first/last. Even identical prints in the same
        # second are separate executions and must keep their volume.
        if index not in minutes:
            minutes[index] = Candle(p, p, p, p, v, grouped={} if index in focus else None)
        else:
            minutes[index].update(p, v)
        if index in focus:
            grouped = minutes[index].grouped
            key = int(clock[-2:]), p
            grouped[key] = grouped.get(key, 0) + v
            if len(grouped) > 30000:
                raise Error("逐秒分組超過核對範圍。")
    if not minutes:
        if evening is not None:
            raise Error("來源沒有指定契約的夜盤資料，無法核對。")
        if not day_present and target_night:
            return None
        raise Error("檔案沒有指定月份的 TX 一般日盤成交，請核對來源。")
    return minutes


def parse(data, day, month, focus=(), *, evening=None):
    """Read one expected CSV member in place without extracting any paths."""
    if not 0 < len(data.content) <= MAX_ZIP:
        raise Error("壓縮檔超出大小限制。")
    try:
        with ZipFile(io.BytesIO(data.content)) as archive:
            entries = archive.infolist()
            if len(entries) != 1:
                raise Error("逐筆 ZIP 必須恰有一份 CSV。")
            info = entries[0]
            if (info.orig_filename != name(day) + ".csv" or info.flag_bits & 1
                    or info.compress_type not in (ZIP_DEFLATED, ZIP_STORED)
                    or not 0 < info.file_size <= MAX_CSV):
                raise Error("ZIP 的日期、檔名、壓縮方式或大小不符。")
            with archive.open(info) as f:
                encoding = "utf-8-sig" if f.peek(3).startswith(b"\xef\xbb\xbf") else "cp950"
                with io.TextIOWrapper(f, encoding=encoding, newline="") as stream:
                    return _read(stream, day, month, focus, evening)
    except (OSError, ValueError, csv.Error, EOFError, BadZipFile, LargeZipFile,
            NotImplementedError, zlib.error):
        raise Error("期交所 CSV 或 ZIP 損毀，未採用此回覆。") from None


def acquire(day, month, archive, wait_minutes, on_status, focus=(), *, evening=None):
    if (type(wait_minutes) is not int or not 0 <= wait_minutes <= 240
            or (archive is not None and wait_minutes)):
        raise Error("線上等待限 0 至 240 分鐘，使用本機檔案時不能等候。")
    opts = {} if evening is None else {"evening": evening}
    if archive is not None:
        data = _local(archive)
        return data, parse(data, day, month, focus, **opts), 0
    deadline = time.monotonic() + wait_minutes * 60
    wall = time.time() + wait_minutes * 60
    modified = None
    attempts = 0
    while True:
        attempts += 1
        failure = None
        try:
            data = download(day, modified)
        except _Temporary as exc:
            if not wait_minutes or evening is None or day != datetime.now(TZ).date():
                raise
            # Only retry the same day's public night archive when asked.
            # Never treat a failed download as an unpublished or empty session.
            data, failure = None, exc
        if data is not None:
            bars = parse(data, day, month, focus, **opts)
            if bars is not None:
                return data, bars, attempts
            modified = data.modified
        if on_status:
            on_status("RETRY_" + failure.reason if failure else "PENDING", attempts)
        remaining = min(deadline - time.monotonic(), wall - time.time())
        if remaining <= 0 or attempts >= 49:
            if failure:
                raise failure
            return None, None, attempts
        time.sleep(min(INTERVAL, remaining))
        # Allow the final poll at the requested minute boundary but never
        # start another request after a long pause or a clock jump.
        if time.monotonic() > deadline + 1 or time.time() > wall + 1:
            if failure:
                raise failure
            return None, None, attempts
