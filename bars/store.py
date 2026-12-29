"""主機端資料庫。每一個資料夾只保存一個來源、交易所、實際月份與歸線模式。"""

from contextlib import contextmanager
from contextlib import closing
from pathlib import Path
import sqlite3

if __package__ == "bars":
    from live.common import Problem
else:
    from ..live.common import Problem
from .model import Bar, decode, iso, SYMBOL, REALTIME

DDL = """
CREATE TABLE IF NOT EXISTS series (
 id INTEGER PRIMARY KEY CHECK(id=1), source TEXT, symbol TEXT, layout TEXT);
CREATE TABLE IF NOT EXISTS minutes (
 start INTEGER PRIMARY KEY, o REAL, h REAL, l REAL, c REAL, v INTEGER, state TEXT);
CREATE TABLE IF NOT EXISTS events (
 id INTEGER PRIMARY KEY, request_id INTEGER, start INTEGER, label_date INTEGER, label_time INTEGER,
 o REAL, h REAL, l REAL, c REAL, v INTEGER, flags INTEGER, result TEXT);
CREATE INDEX IF NOT EXISTS by_request ON events(request_id, start);
CREATE TABLE IF NOT EXISTS requests (
 id INTEGER PRIMARY KEY, mode TEXT, from_s INTEGER, until_s INTEGER, result TEXT);
"""


def identity(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute("SELECT source,symbol,layout FROM series WHERE id=1").fetchone()
    if not row or row[2] != "TAIFEX/local/international/1m" or not SYMBOL.fullmatch(row[1]):
        raise Problem("找不到本課的 TAIFEX 分 K 資料庫。")
    return row[:2]


def inspect_data(path):
    """離線唯讀核對。只列分鐘與狀態，不印價格、成交量或原始封包。"""
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        for state, n in db.execute("SELECT state,COUNT(*) FROM minutes GROUP BY state ORDER BY state"):
            print(state, n)
        row = db.execute("SELECT * FROM requests ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            print("尚無請求。")
            return
        rid, mode, left, end, result = row
        print(f"最近一次 #{rid} {mode} {result} | {iso(left)} → {iso(end) if end else '即時'}")
        for action, n in db.execute("SELECT result,COUNT(*) FROM events WHERE request_id=? "
                                    "GROUP BY result ORDER BY result", (rid,)):
            print(action, n)
        if end is not None:
            seen = {r[0] for r in db.execute("SELECT DISTINCT start FROM events WHERE request_id=?", (rid,))}
            missing = [iso(ts) for ts in range(left, end, 60) if ts not in seen]
            print("該次未收到的分鐘數", len(missing))
            if missing:
                print("前五個待查時間", *missing[:5])
        for ts, state in db.execute("SELECT start,state FROM minutes ORDER BY start DESC LIMIT 5"):
            print(iso(ts), state)


@contextmanager
def database(folder, source, symbol):
    if not SYMBOL.fullmatch(symbol) or source != "mdc":
        raise Problem("來源或合約代碼無效。")
    folder = Path(folder).expanduser().resolve()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / "mdc.sqlite3"
    if path.exists():
        if identity(path) != (source, symbol):
            raise Problem("這個資料夾已有另一來源或合約。請改用新目錄。")
    elif any(folder.iterdir()):
        raise Problem("新資料集需要空資料夾。請用 --out 選擇另一個目錄。")
    db = sqlite3.connect(path, timeout=3)
    try:
        db.executescript(DDL)
        with db:
            db.execute("INSERT OR IGNORE INTO series VALUES(1,?,?,'TAIFEX/local/international/1m')",
                       (source, symbol))
        yield Book(folder, source, symbol, db)
    finally:
        db.close()


class Book:
    def __init__(self, folder, source, symbol, db):
        self.folder, self.source, self.symbol, self.db = folder, source, symbol, db
        self.current = None
        self.seen = set()
        self.live = self.conflicts = self.duplicates = 0

    def latest(self):
        return self.db.execute("SELECT MAX(start) FROM minutes WHERE state='CLOSED'").fetchone()[0]

    def start(self, mode, left, end):
        self.left, self.end = left, end
        self.seen.clear()
        with self.db:
            self.db.execute("UPDATE minutes SET state='STALE' WHERE state='OPEN'")
            self.current = self.db.execute(
                "INSERT INTO requests(mode,from_s,until_s,result) VALUES(?,?,?,'RUNNING')",
                (mode, left, end)).lastrowid

    def put(self, batch, now, *, session=None):
        # 先整批檢查，遇到錯誤不會只寫半批。
        parsed = [(r, decode(r, self.left, self.end, now)) for r in batch]
        if session and any(bar and (bar.state != "CLOSED" or not session[0] <= bar.start < session[1])
                           for _, bar in parsed):
            raise Problem("收到交易時段外的分鐘或未收盤資料。")
        changes = []
        with self.db:
            for row, bar in parsed:
                if bar is None:
                    continue
                self.seen.add(bar.start)
                previous = self.db.execute("SELECT * FROM minutes WHERE start=?", (bar.start,)).fetchone()
                action = self.merge(bar, Bar(*previous) if previous else None)
                changes.append((bar, row[-1], action))
                self.db.execute("""INSERT INTO events(request_id,start,label_date,label_time,o,h,l,c,v,flags,result)
                                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""", (self.current, bar.start, *row, action))
                self.live += int(bool(row[-1] & REALTIME) and action == "WRITE")
            self.db.execute("UPDATE minutes SET state='STALE' WHERE state='OPEN' AND start<?",
                            (now // 60 * 60,))
        return changes  # 整批提交後，主機才能用於本機模擬。

    def confirm(self, bar):
        """Record one validated API bar in the caller's readback transaction."""
        if bar.state != "CLOSED" or not self.left <= bar.start < self.end or bar.start in self.seen:
            raise Problem("歷史覆核分鐘重複、未收盤或超出範圍。")
        self.seen.add(bar.start)
        previous = self.db.execute("SELECT * FROM minutes WHERE start=?", (bar.start,)).fetchone()
        action = self.merge(bar, Bar(*previous) if previous else None)
        # The typed API does not expose raw SDK label fields or flags.
        self.db.execute("""INSERT INTO events(request_id,start,o,h,l,c,v,result)
                           VALUES (?,?,?,?,?,?,?,?)""",
                        (self.current, bar.start, *bar.ohlcv(), action))
        return action

    def merge(self, bar, old):
        if old:
            if old.state == "CONFLICT" or (old.state == "CLOSED" and bar.state == "OPEN"):
                return "IGNORED"
            if old == bar:
                self.duplicates += 1
                return "REPEAT"
            if old.state == "CLOSED":
                self.conflicts += 1
                self.db.execute("UPDATE minutes SET state='CONFLICT' WHERE start=?", (bar.start,))
                return "CONFLICT"
            if old.state == "OPEN" and bar.state == "OPEN" and bar.volume < old.volume:
                return "OLDER"
        self.db.execute("INSERT OR REPLACE INTO minutes VALUES(?,?,?,?,?,?,?)",
                        (bar.start, *bar.ohlcv(), bar.state))
        return "WRITE"

    def rows(self, limit=None):
        if limit:
            cur = self.db.execute("SELECT * FROM (SELECT * FROM minutes ORDER BY start DESC LIMIT ?) "
                                  "ORDER BY start", (limit,))
        else:
            cur = self.db.execute("SELECT * FROM minutes ORDER BY start")
        return [Bar(*r) for r in cur]

    def finish(self, result):
        with self.db:
            self.db.execute("UPDATE minutes SET state='STALE' WHERE state='OPEN'")
            self.db.execute("UPDATE requests SET result=? WHERE id=?", (result, self.current))

    def missing(self):
        if self.end is None:
            return 0
        return (self.end - self.left) // 60 - len(self.seen)
