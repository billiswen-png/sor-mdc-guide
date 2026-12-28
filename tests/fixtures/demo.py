"""固定的合成資料，同時供網站、命令列和單元測試使用。"""

import sqlite3
from contextlib import closing

from bars.model import minute
from bars.native import stamp
from bars.output import frame
from bars.store import Book, DDL

BEGIN = minute("2026-01-05 09:00")
SYMBOL = "SIM.01"


def batches():
    prices = [(100, 102, 99, 101, 4), (101, 104, 100, 103, 6), (103, 105, 102, 104, 5),
              (104, 104, 101, 102, 7), (102, 106, 102, 105, 8)]
    for i in range(5, 59):
        op = prices[-1][3]
        cl = op + (2, -1, -2, 1, -1, 3, 1, -2, 2, 1, -1)[i % 11]
        prices.append((op, max(op, cl) + i % 3, min(op, cl) - (i + 1) % 3, cl, 3 + i * 7 % 16))
    base = [[*stamp(BEGIN + (i + 1) * 60), *values, 0x25] for i, values in enumerate(prices)]
    last = prices[-1][3]
    label = stamp(BEGIN + 3600)
    opening = [*label, last, last + 1, last, last + 1, 3, 0x21]
    update = [*label, last, last + 3, last - 1, last + 2, 7, 0x12]
    closing = [*label, last, last + 3, last - 1, last + 1, 9, 0x14]
    next_bar = [*stamp(BEGIN + 3660), last + 1, last + 2, last, last, 2, 0x11]
    return [
        ("歷史", "已下載 09:00 到 09:58 的 59 根收盤棒。切換週期，觀察尾端尚未湊齊的分鐘。", base),
        ("開棒", "回補重疊一根，09:59 新棒成交量為 3。已收盤的舊棒不會重複計算。", [base[-1], opening]),
        ("更新", "09:59 的累計量變成 7。相同更新重播一次，成交量依然是 7。", [update, update]),
        ("換分", "09:59 以量 9 收盤，10:00 以量 2 開棒。切到 5 分 K 檢查剛完成的區間。", [closing, next_bar]),
    ]


def simulate(book):
    for index, (title, note, rows) in enumerate(batches()):
        if index == 0:
            book.start("history", BEGIN, BEGIN + 59 * 60)
        elif index == 1:
            book.finish("HISTORY")
            book.start("follow", BEGIN + 58 * 60, None)
        book.put(rows, BEGIN + (3601 if index == 3 else 3590))
        yield title, note
    book.finish("DEMO")


def frames():
    # 網站只從空白記憶體資料庫建立，不讀取學員的檔案。
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(DDL)
        book = Book(None, "demo", SYMBOL, db)
        return [frame(book.rows(), title, note) for title, note in simulate(book)]
