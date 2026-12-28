"""唯讀開啟第 12、13 課的單一合約 SQLite 或一分 K CSV。"""

from contextlib import closing
import csv
import sqlite3

from bars import demo
from bars.model import Bar, SYMBOL, iso, minute
from bars.store import Book, DDL, identity
from live.common import Problem
from .engine import PRODUCTS


def example():
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(DDL)
        book = Book(None, "demo", demo.SYMBOL, db)
        list(demo.simulate(book))
        return book.rows()


def check_product(source, symbol, product):
    if source == "demo" and symbol == demo.SYMBOL and product == "DEMO":
        return
    if source != "mdc" or product not in ("TX", "MTX") or not SYMBOL.fullmatch(symbol):
        raise Problem("正式資料須指定 --product TX 或 MTX，合成練習請用 DEMO。")
    # 舊檔只保存完整代碼，部分代碼未包含商品根。已能辨識的錯配不能放行。
    root = PRODUCTS[product][0]
    if symbol.startswith(("TXF", "MXF")) and not symbol.startswith(root):
        raise Problem("商品根和每點金額不符，請核對主檔及 --product。")


def check_bar(bar):
    if (type(bar.start) is not int or bar.start % 60 or not 0 <= bar.start < 32_503_680_000
            or any(type(n) not in (int, float) or not 0 < n < 10**12 or n != int(n)
                   for n in bar.ohlcv()[:4])
            or not bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high
            or type(bar.volume) is not int or not 0 <= bar.volume < 2**63
            or bar.state not in ("OPEN", "STALE", "CLOSED", "CONFLICT")):
        raise Problem("請檢查台北分鐘、整數點 OHLC、成交量和狀態。")
    if bar.state == "CLOSED" and not bar.volume:
        raise Problem("有零量收盤棒，請改選連續有成交的區間。")


def from_csv(path):
    header = "source exchange symbol period_min start end open high low close volume state minutes".split()
    key = None
    rows = []
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != header:
            raise Problem("請使用第 13 課匯出的 bars-1m.csv，保留欄位與順序。")
        for row in reader:
            if None in row or None in row.values():
                raise Problem("CSV 欄位筆數不符。")
            current = (row["source"], row["symbol"])
            if (row["exchange"] != "TAIFEX" or row["period_min"] != "1" or row["minutes"] != "1"
                    or key is not None and current != key):
                raise Problem("CSV 須為同一來源、合約與一分 K。")
            key = current
            start = minute(row["start"][:16])
            if row["start"] != iso(start) or row["end"] != iso(start + 60):
                raise Problem("CSV 起訖時間或時區不符。")
            prices = [float(row[k]) for k in ("open", "high", "low", "close")]
            rows.append(Bar(start, *prices, int(row["volume"]), row["state"]))
    if not key:
        raise Problem("CSV 沒有資料。")
    return *key, rows


def dataset(path, product, live=False):
    path = path.expanduser()
    if path.suffix.lower() == ".csv" and not live:
        source, symbol, rows = from_csv(path)
    else:
        dbpath = path / "mdc.sqlite3" if path.is_dir() else path
        if not dbpath.is_file() or (live and not path.is_dir()):
            raise Problem("請先完成第 12 課。連線需指定已有 mdc.sqlite3 的資料夾。")
        source, symbol = identity(dbpath)
        with closing(sqlite3.connect(dbpath.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            if live:
                if source != "mdc" or not db.execute("SELECT 1 FROM minutes WHERE state='CLOSED' LIMIT 1").fetchone():
                    raise Problem("連線需沿用已有收盤棒的 MDC 資料夾。")
                rows = []
            else:
                rows = Book(None, source, symbol, db).rows()
    check_product(source, symbol, product)
    return symbol, rows


def select(rows, since=None, until=None):
    if bool(since) != bool(until):
        raise Problem("請成對填寫 --from 和 --to。")
    left, right = (minute(since), minute(until)) if since else (None, None)
    if since and right <= left:
        raise Problem("起點應早於終點。")
    chosen = []
    for bar in rows:
        if left is not None and not left <= bar.start < right:
            continue
        check_bar(bar)
        if bar.state == "CONFLICT":
            raise Problem(f"{iso(bar.start)} 有收盤衝突，請先核對。")
        if chosen and bar.start != chosen[-1].start + 60:
            raise Problem(f"{iso(bar.start)} 重複、逆序或有缺口。請用 --from 和 --to 選連續一段。")
        chosen.append(bar)
    skipped = 0
    while chosen and chosen[-1].state != "CLOSED" and not since:
        chosen.pop()
        skipped += 1
    if not chosen or any(b.state != "CLOSED" for b in chosen):
        raise Problem("需要連續、已確認收盤的一分 K。")
    if since and (chosen[0].start != left or chosen[-1].start + 60 != right):
        raise Problem("指定時窗的開頭或結尾缺資料。")
    return chosen, skipped
