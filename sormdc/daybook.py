"""TAIFEX day session. One MDC login, two streams and a single SQLite writer."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import random
import socket
import sqlite3
import sys
import time

from .channel import ConnectFailed, Error, StreamLost
from .client import Client, _login_fields
from .models import TZ, Quote
from .recovery import _budget, _Cursor, _match


@dataclass(frozen=True)
class DayResult:
    status: str
    sessions: int
    gaps: int
    restored: int
    trades: int
    discarded: int
    expected: int
    closed: int
    missing: int
    conflicts: int
    repeats: int
    repaired: int
    checked: int


def _runtime():
    if (Path(__file__).parent / "_runtime/bars/store.py").is_file():
        from ._runtime.bars import store
    else:
        from bars import store
    return store


def _route(endpoint):
    """Check local routing only. No datagram is sent, no broker connection."""
    host, _, port = endpoint.partition(":")
    try:
        addresses = socket.getaddrinfo(host, int(port), socket.AF_INET, socket.SOCK_DGRAM)
    except OSError:
        return False
    for *_, addr in addresses:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect(addr)
                return True
        except OSError:
            pass
    return False


def _wait_route(endpoint, deadline, session, signal, *, retry=False):
    delay = 15 if retry else 2
    reported = False
    limit = time.monotonic() + max(0, deadline - time.time())
    signal("BACKOFF", session)
    while time.time() < deadline:
        pause = min(deadline - time.time(), limit - time.monotonic(),
                    delay + random.uniform(0, .5))
        if pause <= 0:
            return False
        time.sleep(pause)
        if time.time() >= deadline or time.monotonic() >= limit:
            return False
        if _route(endpoint):
            if reported:
                signal("ROUTE_AVAILABLE", session)
            return True
        if not reported:
            signal("OFFLINE", session)
            reported = True
        delay = min(delay * 2, 30)
    return False


def _bounds(stamp):
    start = stamp.replace(hour=8, minute=45, second=0, microsecond=0)
    end = stamp.replace(hour=13, minute=45, second=0, microsecond=0)
    return int(start.timestamp()), int(end.timestamp())


def _floor(now):
    return int(now) // 60 * 60


def _coverage(book, start, end):
    rows = dict(book.db.execute("SELECT start,state FROM minutes WHERE start>=? AND start<?",
                                (start, end)))
    closed = {s for s, state in rows.items() if state == "CLOSED"}
    return set(range(start, end, 60)) - closed, sum(s == "CONFLICT" for s in rows.values())


def _checkpoint(book, opening, now):
    # Overlap one closed minute. A hole before the high-water mark takes priority.
    right = max(opening, _floor(now))
    missing, collisions = _coverage(book, opening, right)
    if collisions:
        raise Error("已有衝突分鐘，請先查核原始資料。")
    return max(opening, min(missing, default=right) - 60)


def _confirm(book, api, contract, start, end):
    """Read back the same interval once. Merge only already validated final bars."""
    if end <= start:
        return 0, 0
    def label(value):
        return datetime.fromtimestamp(value, TZ).strftime("%Y-%m-%d %H:%M")

    rows = api.mdc.kbars(contract, start=label(start), end=label(end))
    model = _runtime().Bar
    book.start("day-check", start, end)
    checked = 0
    try:
        with book.db:
            for bar in rows:
                key = int(bar.start.timestamp())
                if bar.symbol != contract.symbol or not start <= key < end or key % 60:
                    raise Error("歷史分鐘或契約不符。")
                action = book.confirm(model(key, bar.open, bar.high, bar.low, bar.close,
                                            bar.volume, "CLOSED"))
                checked += action == "REPEAT"
        missing, conflicts = _coverage(book, start, end)
        book.finish("COMPLETE" if not missing and not conflicts and len(rows) == (end - start) // 60
                    else "INCOMPLETE")
    except BaseException:
        book.finish("INTERRUPTED")
        raise
    return checked, len(rows)


def _feed(api, contract, left, handle, deadline, heartbeat):
    """Serialize SDK operations. No user callback or SQLite work on SDK threads."""
    market = api.mdc
    with api._lock:
        symbol = market._symbol(contract)
        api._send("mdc", "subscribe", symbol=symbol)
        market._stop.clear()
        try:
            api._send("mdc", "follow", symbol=symbol, left=left)
            market._streaming = True
            wall, clock = time.time(), time.monotonic()
            pulse = clock + 60
            while wall < deadline and not market._stop.is_set():
                items = api._send("mdc", "poll")
                now, mono = time.time(), time.monotonic()
                # A long suspension or substantial wall clock change requires
                # a new baseline. Do not replay buffered quotes on resume.
                if now < wall - 2 or abs((now - wall) - (mono - clock)) > 3 or mono - clock > 15:
                    return "PAUSE"
                wall, clock = now, mono
                for kind, fields in items:
                    if handle(kind, fields, now) is False:
                        return "STOPPED"
                if mono >= pulse:
                    pulse = mono + 60
                    heartbeat()
            return "STOPPED" if market._stop.is_set() else "CLOSED"
        finally:
            market._streaming = False
            if "mdc" in api._sessions:
                api._send("mdc", "unsubscribe")


def _validate(minutes, reconnects, wait_minutes):
    if ((minutes is not None and (type(minutes) is not int or not 1 <= minutes <= 300))
            or type(reconnects) is not int or not 0 <= reconnects <= 4
            or type(wait_minutes) is not int or not 1 <= wait_minutes <= 60):
        raise Error("觀察限 1 至 300 分鐘，重連限 0 至 4 次，等候網路限 1 至 60 分鐘。")
    return 4 * (1 + reconnects) + 1


def watch_day(out, on_tick=None, *, minutes=15, reconnects=0, wait_minutes=20,
              on_status=None, host=None, username=None, password=None):
    """日盤 TXF 近月。minutes=None 到日盤結束。回呼只傳送新成交，不重播歷史。"""
    from . import verify

    cost = _validate(minutes, reconnects, wait_minutes)
    if any(f is not None and not callable(f) for f in (on_tick, on_status)):
        raise Error("請提供有效的回呼函式。")
    stamp = datetime.now(TZ)
    opening, closing = _bounds(stamp)
    if stamp.weekday() >= 5 or not opening <= stamp.timestamp() < closing:
        raise Error("本指令限台北平日日盤，請先核對交易日曆。")
    if not _supported():
        raise Error("日盤觀察限 Rosetta 或 Windows 版，容器工作階段有時間上限。")
    day = _budget(verify, cost)
    folder = Path(out).expanduser()
    if folder.is_symlink() or (folder / "mdc.sqlite3").is_symlink():
        raise Error("資料夾或資料庫不可使用符號連結。")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not (folder / "mdc.sqlite3").is_file() and any(folder.iterdir()):
        raise Error("請選擇專用空資料夾或同一契約的資料集。")
    signal = on_status if on_status is not None else lambda *_: None
    cursor = _Cursor()
    sessions = gaps = restored = repeats = repaired = checked = 0
    original = deadline = route_deadline = None
    retry = False
    result = "INCOMPLETE"
    store = _runtime()
    expected = closed = conflicts = returned = 0
    auth = _login_fields("mdc", host, username, password, None)["credentials"]
    try:
        for n in range(1, reconnects + 2):
            if n > 1 and not _wait_route(auth[0], route_deadline, n, signal, retry=retry):
                signal("WAIT_EXPIRED", n)
                break
            if not opening <= time.time() < closing:
                break
            _budget(verify, 4, day)
            with Client() as api:
                try:
                    api.login("mdc", host=auth[0], username=auth[1], password=auth[2])
                except ConnectFailed:
                    # One extra transport attempt per gap, from the original
                    # reconnect allowance. Never repeat an initial login or a
                    # session that reached the handshake or authentication.
                    if not original or retry or n >= reconnects + 1:
                        raise
                    retry = True
                    signal("CONNECT_FAILED", n)
                    continue
                retry = False
                sessions += 1
                signal("READY", n)
                now = datetime.now(TZ)
                if now.timestamp() >= (deadline or closing):
                    break
                _budget(verify, 3, day)
                contracts = api.mdc.contracts("TXF")
                if original is None:
                    contract = verify.nearest(contracts, now)
                    if contract is None:
                        raise Error("無法唯一選定 TXF 近月或已到最後交易日。")
                    original = contract.root, contract.symbol, contract.last_trading_day
                else:
                    contract = _match(contracts, original, now)
                    signal("SAME_CONTRACT", n)
                with store.database(folder, "mdc", contract.symbol) as book:
                    now = time.time()
                    if not opening <= now < min(closing, deadline or closing):
                        break
                    if deadline is None:
                        # Leave a small grace period for the final closed minute.
                        deadline = min(closing + 10, now + minutes * 60) if minutes else closing + 10
                    left = _checkpoint(book, opening, now)
                    book.start("day-follow", left, None)
                    gap_end = min(closing, _floor(now))
                    pending, _ = _coverage(book, opening, gap_end)
                    cursor.baseline = fresh = received_bars = False
                    status = "INTERRUPTED"

                    def handle(kind, fields, received):
                        nonlocal fresh, restored, repaired, received_bars
                        if kind == "CLOSED_BARS":
                            for bar, _, action in book.put(fields, int(received), session=(opening, closing)):
                                received_bars = True
                                if action == "CONFLICT":
                                    raise Error("相同分鐘資料不一致，已標記衝突。")
                                if action == "WRITE" and bar.start in pending:
                                    pending.remove(bar.start)
                                    if n > 1:
                                        repaired += 1
                                    if not pending:
                                        signal("BACKFILLED" if n > 1 else "HISTORY_READY", n)
                            return
                        tick = Quote.make(contract.symbol, kind, fields)
                        if not cursor.accept(tick, datetime.fromtimestamp(received, TZ), verify.recent):
                            if kind == "BASELINE":
                                signal("BASELINE", n)
                            return
                        if not fresh:
                            fresh = True
                            restored += int(n > 1)
                            signal("RESTORED" if n > 1 else "LIVE", n)
                        if on_tick is not None and on_tick(tick) is False:
                            return False

                    try:
                        try:
                            status = _feed(api, contract, left, handle, deadline, lambda: signal("HEARTBEAT", n))
                        except StreamLost:
                            if "mdc" in api._sessions or not fresh:
                                raise
                            status = "LOST"
                    finally:
                        book.finish(status)
                        repeats += book.duplicates
                    end = min(closing, _floor(time.time()))
                    if status == "STOPPED":
                        result = "STOPPED"
                    elif status in ("LOST", "PAUSE"):
                        if not fresh:
                            raise Error("尚未取得有效成交，不重試。")
                        gaps += 1
                        if status == "PAUSE":
                            signal("PAUSE", n)
                    else:
                        if end > opening:
                            _budget(verify, 1, day)
                            old = book.duplicates
                            checked, returned = _confirm(book, api, contract, opening, end)
                            repeats += book.duplicates - old
                            signal("CHECKED", n)
                    missing, conflicts = _coverage(book, opening, end)
                    expected = (end - opening) // 60
                    closed = expected - len(missing)
                    if (status == "CLOSED" and fresh and cursor.baseline and gaps == restored
                            and received_bars and not missing and not conflicts
                            and returned == expected and expected > 0):
                        result = "COMPLETE"
            if status not in ("PAUSE", "LOST"):
                signal("CLOSED", n)
                break
            signal("GAP", n)
            route_deadline = min(deadline, time.time() + wait_minutes * 60)
        if result == "INCOMPLETE" and gaps > restored:
            # The route may have remained offline for several minutes after
            # closing the store. Account for those unobserved minutes too.
            observed_end = min(closing, _floor(time.time()))
            expected = max(expected, (observed_end - opening) // 60)
        return DayResult(result, sessions, gaps, restored, cursor.trades, cursor.discarded,
                         expected, closed, expected - closed, conflicts, repeats, repaired, checked)
    except (sqlite3.Error, OSError, store.Problem):
        raise Error("資料或連線檢查失敗，請核對權限、磁碟與分鐘資料。") from None
    finally:
        auth.clear()


def _supported():
    return sys.platform == "win32" or (sys.platform == "darwin" and
            (Path(__file__).parent / "_runtime/maclab/elfuse").is_file())
