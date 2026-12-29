"""所有開盤時間使用 Unix 秒。原始標籤和畫面一律按台北時間解讀。"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from itertools import groupby
import math
import re

if __package__ == "bars":
    from live.common import Problem
else:
    from ..live.common import Problem

TZ = timezone(timedelta(hours=8))
OPEN, UPDATE, CLOSE, REALTIME, HISTORY = 1, 2, 4, 16, 32
SYMBOL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,30}")
PERIODS = (1, 5, 15)


def iso(ts):
    return datetime.fromtimestamp(ts, TZ).isoformat(timespec="minutes")


def minute(text):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}", text):
        raise Problem("日期格式應為 YYYY-MM-DD HH:MM，使用台北時間。")
    try:
        return int(datetime.fromisoformat(text).replace(tzinfo=TZ).timestamp())
    except ValueError:
        raise Problem("請檢查日期及時間。") from None


@dataclass(frozen=True)
class Bar:
    start: int
    open: float
    high: float
    low: float
    close: float
    volume: int
    state: str
    count: int = 1

    def ohlcv(self):
        return self.open, self.high, self.low, self.close, self.volume


def decode(row, left, end, now):
    """國際歸線的 09:01 標籤對應 [09:00, 09:01)。None 代表左側邊界外一根。"""
    day, clock, op, hi, lo, cl, vol, flags = row
    if (type(day) is not int or type(clock) is not int or not 0 <= clock < 240000000
            or clock % 100000 or not 19000101 <= day <= 29991231):
        raise Problem("分 K 時間標籤無效，請核對時區與歸線模式。")
    date, time = str(day), f"{clock:09d}"
    start = minute(f"{date[:4]}-{date[4:6]}-{date[6:]} {time[:2]}:{time[2:4]}") - 60
    if start == left - 60:
        return None
    if start < left or start >= (end or now + 60) or start > now:
        raise Problem("回覆超過指定時窗，請核對電腦時鐘及 MDC 回傳時區。")
    if (type(flags) is not int or flags & ~55 or flags & 48 not in (HISTORY, REALTIME)
            or not flags & (OPEN | UPDATE | CLOSE)):
        raise Problem("無法辨認分 K 來源或狀態旗標。")
    if end is not None and (flags & REALTIME or not flags & CLOSE):
        raise Problem("純歷史查詢收到非歷史收盤列。")
    if flags & CLOSE and start + 60 > now:
        raise Problem("收盤時間尚未到達，請校準時鐘或確認服務的標籤定義。")
    if (any(type(v) not in (float, int) or not math.isfinite(v) or not 0 < v < 1e12
            for v in (op, hi, lo, cl)) or not lo <= min(op, cl) <= max(op, cl) <= hi
            or type(vol) is not int or not 0 <= vol < 2**63):
        raise Problem("OHLC 或成交量不符國內期貨範例，整批未寫入。")
    return Bar(start, op, hi, lo, cl, vol, "CLOSED" if flags & CLOSE else "OPEN")


def aggregate(rows, period):
    """只用每個分鐘的最新版本重組。台北時間的整點亦是這些週期的 UTC 邊界。"""
    if period not in PERIODS:
        raise Problem("週期只接受 1、5 或 15 分鐘。")
    width = period * 60
    for start, group in groupby(rows, key=lambda r: r.start // width * width):
        items = list(group)
        last = items[-1]
        continuous = all(b.start == start + i * 60 for i, b in enumerate(items))
        if any(b.state == "CONFLICT" for b in items):
            state = "CONFLICT"
        elif not continuous or any(b.state != "CLOSED" for b in items[:-1]):
            state = "PARTIAL"
        elif last.state in ("OPEN", "STALE"):
            state = last.state
        else:
            state = "CLOSED" if len(items) == period else "PARTIAL"
        yield Bar(start, items[0].open, max(b.high for b in items), min(b.low for b in items),
                  last.close, sum(b.volume for b in items), state, len(items))
