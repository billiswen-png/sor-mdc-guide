"""回傳不可變的日期、契約、行情與來源狀態。預設 repr 不顯示價格或帳務。"""

import csv
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path

TZ = timezone(timedelta(hours=8))


@dataclass(frozen=True, eq=False)
class Account:
    label: str = field(repr=False)
    domestic: bool
    foreign: bool
    first_dual: bool = field(default=False, repr=False)


@dataclass(frozen=True, eq=False)
class Contract:
    root: str
    symbol: str
    last_trading_day: int


@dataclass(frozen=True)
class Quote:
    symbol: str
    state: str
    date: int | None = field(repr=False)
    time: int | None = field(repr=False)
    price: float | None = field(repr=False)
    volume: int | None = field(repr=False)
    total_volume: int | None = field(repr=False)

    @classmethod
    def make(cls, symbol, state, fields):
        return cls(symbol, state, *(fields.get(k) for k in ("Date", "Time", "LastPrice", "Volume", "TotalVolume")))


@dataclass(frozen=True)
class Subscription:
    events: int
    trades: int
    baselines: int

    @property
    def status(self):
        return "COMPLETE" if self.baselines and self.trades else "INCOMPLETE"


@dataclass(frozen=True)
class KBar:
    symbol: str
    start: datetime
    open: float = field(repr=False)
    high: float = field(repr=False)
    low: float = field(repr=False)
    close: float = field(repr=False)
    volume: int = field(repr=False)

    @classmethod
    def make(cls, symbol, bar):
        return cls(symbol, datetime.fromtimestamp(bar["start"], TZ),
                   *(bar[k] for k in ("open", "high", "low", "close", "volume")))


def write_bars(rows, path):
    """使用第 13 課的 CSV 欄位，採獨立新檔避免重複追加及覆寫。"""
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as out:
            writer = csv.writer(out)
            writer.writerow("source exchange symbol period_min start end open high low close volume state minutes".split())
            for b in rows:
                writer.writerow(["mdc", "TAIFEX", b.symbol, 1, b.start.isoformat(timespec="minutes"),
                                 (b.start + timedelta(minutes=1)).isoformat(timespec="minutes"),
                                 b.open, b.high, b.low, b.close, b.volume, "CLOSED", 1])
    except BaseException:
        path.unlink(missing_ok=True)
        raise


@dataclass(frozen=True)
class QueryResult:
    task: str
    status: str
    rows: tuple[dict, ...] = field(repr=False)
    review_dates: bool = False
