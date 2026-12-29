"""Bounded TXF stream recovery. No SOR session or automatic history requests."""

from dataclasses import dataclass
from datetime import datetime
import math
import random
import time

from .channel import Error, StreamLost
from .client import Client, _login_fields
from .models import TZ


@dataclass(frozen=True)
class WatchResult:
    status: str
    sessions: int
    gaps: int
    restored: int
    trades: int
    discarded: int
    rehearsed: bool


def _budget(verify, needed, day=None):
    try:
        current, used = verify.record(0)
    except verify.Problem:
        raise Error("無法核對當日用量。") from None
    if day is not None and current != day:
        raise Error("已跨台北日期，請重新核對契約和用量。")
    if used + needed > verify.LIMIT:
        raise Error("剩餘額度不足，未開始下一段行情。")
    return current


def _match(rows, previous, now):
    root, symbol, last = previous
    hits = [c for c in rows if (c.root, c.symbol) == (root, symbol)]
    if len(hits) != 1 or hits[0].last_trading_day != last or last <= int(now.strftime("%Y%m%d")):
        raise Error("無法從新主檔確認原契約及最後交易日，未改訂其他月份。")
    return hits[0]


class _Cursor:
    """Preserve only the high-water marks, never the old session's Contract."""

    def __init__(self):
        self.last = None
        self.volume = -1
        self.trades = self.discarded = 0
        self.baseline = False

    def accept(self, tick, now, recent):
        total = tick.total_volume
        if tick.state == "BASELINE":
            if type(total) is not int or total < 0 or total < self.volume:
                raise Error("新基準缺少累計量或累計量倒退，請核對交易時段。")
            self.baseline, self.volume = True, total
            return False
        if tick.state == "UNKNOWN":
            self.baseline = False
        if tick.state != "TRADE_UPDATE":
            self.discarded += tick.state in ("UNKNOWN", "DUPLICATE")
            return False
        if (not self.baseline or type(total) is not int or total <= self.volume
                or type(tick.volume) is not int or tick.volume <= 0 or not recent(tick, now)
                or (self.last is not None and (tick.date, tick.time) < self.last)):
            self.discarded += 1
            return False
        self.last, self.volume = (tick.date, tick.time), total
        self.trades += 1
        return True


def watch_quotes(on_tick, *, seconds=60, reconnects=0, rehearse=False, on_status=None,
                 host=None, username=None, password=None):
    """唯讀 TXF 近月。僅把近期且累計量增加的成交更新交給 on_tick。

    reconnects 限 0 至 2。rehearse 主動結束第一段再登入，佔用一次重連。
    on_status(event, session) 可觀察各階段。on_tick 傳回 False 即停止。
    """
    from . import verify

    if (not callable(on_tick) or (on_status is not None and not callable(on_status))
            or type(seconds) is not int or not 1 <= seconds <= 300
            or type(reconnects) is not int or not 0 <= reconnects <= 2
            or type(rehearse) is not bool or (rehearse and reconnects != 1)):
        raise Error("請核對回呼、秒數及重連次數。演練限一次重連。")
    day = _budget(verify, 3 * (reconnects + 1))
    auth = _login_fields("mdc", host, username, password, None)["credentials"]
    cursor = _Cursor()
    original = deadline = None
    gaps = restored = sessions = 0
    rehearsed = stopped = False
    status = on_status if on_status is not None else lambda *_: None
    try:
        for session in range(1, reconnects + 2):
            if session > 1:
                delay = 2 ** (session - 1) + random.uniform(0, .5)
                if time.monotonic() + delay >= deadline:
                    break
                status("BACKOFF", session)
                time.sleep(delay)
                if time.monotonic() >= deadline:
                    break
            _budget(verify, 3, day)
            active = False
            fresh = 0
            planned = False
            cursor.baseline = False
            with Client() as api:
                api.login("mdc", host=auth[0], username=auth[1], password=auth[2])
                sessions += 1
                status("READY", session)
                if deadline is not None and time.monotonic() >= deadline:
                    break
                _budget(verify, 2, day)
                rows = api.mdc.contracts("TXF")
                now = datetime.now(TZ)
                if original is None:
                    contract = verify.nearest(rows, now)
                    if contract is None:
                        raise Error("無法確認唯一近月，或已到最後交易日。")
                    original = contract.root, contract.symbol, contract.last_trading_day
                else:
                    contract = _match(rows, original, now)
                    status("SAME_CONTRACT", session)

                def receive(tick):
                    nonlocal fresh, restored, planned, stopped
                    if tick.symbol != contract.symbol:
                        raise Error("行情與指定契約不符。")
                    stamp = datetime.now(TZ)
                    if stamp.date().isoformat() != day:
                        raise Error("觀察期間跨日，請重新選約。")
                    if not cursor.accept(tick, stamp, verify.recent):
                        if tick.state == "BASELINE":
                            status("BASELINE", session)
                        return
                    fresh += 1
                    if fresh == 1:
                        if session > 1:
                            restored += 1
                        status("RESTORED" if session > 1 else "LIVE", session)
                    if on_tick(tick) is False:
                        stopped = True
                        return False
                    if rehearse and session == 1 and fresh >= 3:
                        planned = True
                        return False

                _budget(verify, 1, day)
                if deadline is None:
                    deadline = time.monotonic() + seconds
                left = math.floor(deadline - time.monotonic()) if session > 1 else seconds
                if left < 1:
                    break
                try:
                    api.mdc.subscribe(contract, receive, seconds=left)
                    active = True
                except StreamLost:
                    # _send detaches a failed worker before raising. A callback
                    # exception must not cause another login.
                    if ("mdc" in api._sessions or not fresh or rehearse or session > reconnects):
                        raise
            if active and not planned:
                status("CLOSED", session)
                ok = fresh > 0 and cursor.baseline and restored == gaps and (not rehearse or rehearsed)
                return WatchResult("STOPPED" if stopped else "COMPLETE" if ok else "INCOMPLETE",
                                   session, gaps, restored, cursor.trades, cursor.discarded, rehearsed)
            if planned:
                rehearsed = True
            gaps += 1
            status("PLANNED_GAP" if planned else "GAP", session)
        return WatchResult("INCOMPLETE", sessions, gaps, restored, cursor.trades,
                           cursor.discarded, rehearsed)
    finally:
        auth.clear()
