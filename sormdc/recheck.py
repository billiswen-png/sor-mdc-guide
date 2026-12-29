"""Read-only MDC day-session reconciliation. Never edit the observation store."""

from contextlib import closing
from dataclasses import dataclass, replace
from datetime import date, datetime
import hashlib
import math
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time

from .channel import Error
from .client import Client
from .daybook import _bounds, _runtime
from .models import TZ
from .recovery import _budget

MAX_REVIEWS = 2
MAX_COST = 4 + MAX_REVIEWS


@dataclass(frozen=True)
class RecheckResult:
    matched: int
    sdk_closed: int
    verified: tuple[str, ...]
    reconstructed: tuple[str, ...]


def _source(folder, day):
    if type(day) is not date or day.weekday() >= 5:
        raise Error("請指定一般日盤的交易日期。")
    begin, end = _bounds(datetime.combine(day, datetime.min.time(), TZ))
    if time.time() <= end + 60:
        raise Error("請在台北時間 13:46 過後核對。")
    path = folder / "mdc.sqlite3"
    if folder.is_symlink() or path.is_symlink() or not path.is_file():
        raise Error("找不到日盤資料庫或路徑為符號連結。")
    def fingerprint():
        if any(Path(str(path) + suffix).exists() for suffix in ("-journal", "-wal", "-shm")):
            raise Error("請先關閉日盤資料庫。")
        with path.open("rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()
    digest = fingerprint()
    origin, symbol = _runtime().identity(path)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        if (origin != "mdc" or db.execute("PRAGMA quick_check").fetchall() != [("ok",)]
                or db.execute("SELECT count(*) FROM series").fetchone() != (1,)
                or db.execute("SELECT 1 FROM requests WHERE result='RUNNING'").fetchone()):
            raise Error("請確認日盤已停止且只有一個 MDC 來源。")
        rows = db.execute("SELECT start,o,h,l,c,v,state FROM minutes ORDER BY start LIMIT 301").fetchall()
    if not 300 - MAX_REVIEWS <= len(rows) <= 300 or any(
            type(k) is not int or k % 60 or not begin <= k < end
            or state not in ("CLOSED", "CONFLICT") for k, *_, state in rows):
        raise Error("請使用單一日期、至少 298 根的日盤資料夾。")
    saved = {k: (tuple(values), state) for k, *values, state in rows}
    if (len(saved) != len(rows) or sum(state == "CLOSED" for _, state in saved.values()) < 298
            or fingerprint() != digest):
        raise Error("原資料變動或需要核對的分鐘超過兩根。")
    return symbol, begin, end, saved, digest, fingerprint


def _minutes(rows, begin, end):
    store = _runtime()
    if len(rows) != 300:
        raise Error("歷史資料未收到恰好 300 根。")
    result = {}
    for start, row in zip(range(begin, end, 60), rows):
        if len(row) != 8:
            raise Error("一分 K 欄位不符。")
        # Decode without a finite end only here, so a tentative final
        # candle survives for inspection. The normal kbars path stays strict.
        bar = store.decode(row, begin, None, int(time.time()))
        flags = row[-1]
        if (bar is None or bar.start != start or not flags & 32
                or (bar.state != "CLOSED" and (start != end - 60 or flags not in (33, 34)))):
            raise Error("一分 K 來源、順序、連續性或狀態不符。")
        result[start] = (bar, flags)
    return result


def _seconds_digest(grouped):
    """Canonical TX volumes at each second and price. No raw tick IDs."""
    digest = hashlib.sha256()
    for (second, price), size in sorted(grouped.items()):
        digest.update(f"{second},{price},{size}\n".encode("ascii"))
    return len(grouped), digest.hexdigest()


def _from_ticks(rows, start, *, grouped=None):
    """Retain original order, including multiple executions in a millisecond."""
    dt = datetime.fromtimestamp(start, TZ)
    ymd = int(dt.strftime("%Y%m%d"))
    lo = (dt.hour * 60 + dt.minute) * 60000
    prices, volume, last = [], 0, -1
    if not 0 < len(rows) <= 30000:
        raise Error("逐筆筆數無法驗證。")
    for row in rows:
        if len(row) != 5:
            raise Error("逐筆欄位不符。")
        day, label, price, size, flags = row
        if (type(day) is not int or day != ymd or type(label) is not int
                or type(flags) is not int or flags not in (36, 37, 38, 39)
                or type(price) not in (int, float) or not math.isfinite(price) or not 0 < price < 1e12
                or type(size) is not int or not 0 < size < 2**63):
            raise Error("逐筆來源、日期或成交內容無效。")
        hour, rest = divmod(label, 10000000)
        minute, ms = divmod(rest, 100000)
        stamp = (hour * 60 + minute) * 60000 + ms
        if (not 0 <= hour < 24 or minute >= 60 or ms >= 60000 or stamp < last
                or not lo - 10000 <= stamp <= lo + 70000):
            raise Error("逐筆時間超界或順序不符。")
        last = stamp
        if lo <= stamp < lo + 60000:
            prices.append(price)
            volume += size
            if grouped is not None:
                if price != int(price):
                    raise Error("TXF 成交價不符合整數跳動單位。")
                key = (stamp - lo) // 1000, int(price)
                grouped[key] = grouped.get(key, 0) + size
    if not prices or volume >= 2**63:
        raise Error("找不到可驗證的分鐘成交。")
    return (prices[0], max(prices), min(prices), prices[-1], volume), len(prices)


def _compare(saved, begin, end, fetch):
    first = _minutes(fetch("session", begin), begin, end)
    second = _minutes(fetch("extended", begin), begin, end)
    if first != second:
        raise Error("兩次歷史回覆內容或旗標不一致。")
    checks = [s for s, (bar, _) in first.items()
              if bar.state != "CLOSED" or saved.get(s) != (bar.ohlcv(), "CLOSED")]
    if len(checks) > MAX_REVIEWS:
        raise Error("需要逐筆核對的分鐘過多，停止查詢。")
    proofs = {}
    for s in checks:
        grouped = {}
        values, count = _from_ticks(fetch("ticks", s), s, grouped=grouped)
        if values != first[s][0].ohlcv():
            raise Error("逐筆合成與歷史分鐘價量不符。")
        proofs[s] = count, *_seconds_digest(grouped)
    return first, proofs


def _export(dest, symbol, saved, begin, end, digest, first, proofs):
    store = _runtime()
    if (Path(__file__).parent / "_runtime/bars/output.py").is_file():
        from ._runtime.bars.output import export
    else:
        from bars.output import export
    dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with TemporaryDirectory(dir=dest.parent) as work:
        folder = Path(work) / "verified"
        with store.database(folder, "mdc", symbol) as book:
            book.start("postclose", begin, end)
            with book.db:
                book.db.execute("""CREATE TABLE postclose (
                    start INTEGER PRIMARY KEY, source_sha256 TEXT, original_state TEXT,
                    sdk_flags INTEGER, method TEXT, tick_count INTEGER)""")
                book.db.execute("""CREATE TABLE postclose_seconds (
                    start INTEGER PRIMARY KEY, buckets INTEGER, sha256 TEXT)""")
                for s, (bar, flags) in first.items():
                    state = saved[s][1] if s in saved else "ABSENT"
                    if state == "CLOSED" and saved[s][0] != bar.ohlcv():
                        state = "DIFFERENT"
                    method = "SDK_CLOSED"
                    ticks = 0
                    if s in proofs:
                        ticks, buckets, signature = proofs[s]
                        book.db.execute("INSERT INTO postclose_seconds VALUES(?,?,?)",
                                        (s, buckets, signature))
                        method = "TICK_VERIFIED" if bar.state == "CLOSED" else "TICK_REBUILT"
                        # Only a complete equality of the five fields permits
                        # a local final bar. Never manufacture a broker flag.
                        bar = replace(bar, state="CLOSED")
                    elif bar.state != "CLOSED" or state != "CLOSED":
                        raise Error("未通過逐筆覆核。")
                    book.confirm(bar)
                    book.db.execute("INSERT INTO postclose VALUES(?,?,?,?,?,?)",
                                    (s, digest, state, flags, method, ticks))
            if book.missing() or len(book.rows()) != 300:
                raise Error("寫入分鐘數不符。")
            book.finish("COMPLETE")
            export(book, quiet=True)
        # Exclusive destination creation on both Windows and macOS.
        dest.mkdir(mode=0o700)
        for p in sorted(folder.iterdir(), key=lambda f: f.name == "mdc.sqlite3"):
            p.rename(dest / p.name)


def recheck_day(source, out, *, day, host=None, username=None, password=None):
    """核對一般日盤，另存新資料夾。僅登入 MDC，含登入在內至多六次。"""
    from . import verify

    folder, dest = Path(source).expanduser(), Path(out).expanduser()
    if dest.exists() or dest.is_symlink() or dest.resolve().is_relative_to(folder.resolve()):
        raise Error("請使用原資料夾以外、尚不存在的輸出位置。")
    try:
        symbol, begin, end, saved, digest, fingerprint = _source(folder, day)
        today = _budget(verify, MAX_COST)
        with Client() as api:
            api.login("mdc", host=host, username=username, password=password)
            _budget(verify, MAX_COST - 1, today)
            rows = api.mdc.contracts("TXF")
            hits = [c for c in rows if c.root == "TXF" and c.symbol == symbol
                    and c.last_trading_day > int(today.replace("-", ""))]
            if len(hits) != 1:
                raise Error("原契約不在有效主檔或已到最後交易日。")
            current = api.mdc._symbol(hits[0])
            def fetch(kind, start):
                _budget(verify, 1, today)
                return api._send("mdc", "postclose", kind=kind, symbol=current, start=start)
            first, proofs = _compare(saved, begin, end, fetch)
        if fingerprint() != digest:
            raise Error("核對時原資料已變動。")
        _export(dest, symbol, saved, begin, end, digest, first, proofs)
        def label(s):
            return datetime.fromtimestamp(s, TZ).strftime("%H:%M")
        rebuilt = tuple(label(s) for s in proofs if first[s][0].state != "CLOSED")
        return RecheckResult(len(first), len(first) - len(rebuilt),
                             tuple(map(label, proofs)), rebuilt)
    except (OSError, sqlite3.Error, _runtime().Problem):
        raise Error("請確認資料庫、歷史回覆及輸出位置。") from None
