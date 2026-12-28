"""本機分段快照。一個目錄只允許一個帳戶及固定的含首尾日期計畫。"""

from contextlib import closing, contextmanager
from datetime import datetime, timedelta
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3

from live.common import Problem
from live.foreign import calendar_day, clean, REQUIRED
from live.usage import MAX_SEGMENTS, TAIPEI, today

COLUMNS = ("TRDDT OSTRDDT ORDDT EXH COMNO COMTYPE COMYM CALLPUT STKPRC BS TRDPRC OSTRDPRC "
           "OSQTY CURRENCY OSPRTLOS FEE TAX NETRTLOS PDATE QTIME").split()
REQUIRED_FIELDS = set(REQUIRED["QHOIF"].split())


def windows(first, last, days):
    start, end = calendar_day(first), calendar_day(last)
    if type(days) is not int or not 1 <= days <= 31 or start > end or last > today():
        raise Problem("請指定不晚於今天的正序日期及每段 1 至 31 日。")
    result = []
    while start <= end:
        stop = min(start + timedelta(days=days - 1), end)
        result.append([start.isoformat(), stop.isoformat()])
        if len(result) > MAX_SEGMENTS:
            raise Problem("每批最多 62 段。請縮短期間或調整段長。")
        start = stop + timedelta(days=1)
    return result


def validate(rows, window, status):
    if (not isinstance(rows, list) or len(rows) >= 10000 or
            status != ("PARSED" if rows else "ZERO_ROWS")):
        raise Problem("批次狀態與實際列數不一致，停止。")
    for r in rows:
        if (not isinstance(r, dict) or set(r) - set(COLUMNS) - {"REF"} or
                not REQUIRED_FIELDS <= r.keys() or not all(isinstance(v, str) for v in r.values())
                or not re.fullmatch(r"(?:[a-f0-9]{64})?", r.get("REF", "?"))
                or not window[0] <= r["TRDDT"] <= window[1]):
            raise Problem("資料欄位、代碼或成交日期與分段不符。")
        for key, value in r.items():
            if key == "REF" or key == "PDATE" and value == "UNKNOWN":
                continue
            if clean(key, value) != value or (key in ("COMNO", "EXH") and value[0] in "=+-@"):
                raise Problem("未經正規化的欄位，未匯出。")
        if int(r["OSQTY"]) <= 0 or (r.get("COMTYPE") == "1" and not {"STKPRC", "CALLPUT"} <= r.keys()):
            raise Problem("沖銷口數或選擇權欄位不完整。")


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(key, *items):
    return hmac.new(key, encoded(items).encode(), hashlib.sha256).hexdigest()


def local_key(create):
    folder = Path.home() / ".sor-mdc-guide"
    folder.mkdir(mode=0o700, exist_ok=True)
    path = folder / "qhoif.local"
    if not path.exists() and create:
        with os.fdopen(os.open(path, os.O_EXCL | os.O_CREAT | os.O_WRONLY, 0o600), "wb") as f:
            f.write(os.urandom(32))
    if path.is_symlink() or not path.is_file() or path.stat().st_size != 32:
        raise Problem("本機核對金鑰缺失或異常，請保留原批次及原主機使用者的設定。")
    return path.read_bytes()


class Book:
    def __init__(self, path, db, key, plan):
        self.path, self.db, self.key = path, db, key
        self.owner, self.done = "", []
        meta = db.execute("SELECT plan,owner,seal FROM snapshot").fetchall()
        if not meta:
            if not plan:
                raise Problem("沒有下載計畫。")
            with db:
                db.execute("INSERT INTO snapshot VALUES(?,?,?)",
                           (encoded(plan), "", digest(key, "QHOIF", plan, "")))
            self.plan = plan
        else:
            (body, self.owner, seal), = meta
            self.plan = json.loads(body)
            if seal != digest(key, "QHOIF", self.plan, self.owner) or (plan and self.plan != plan):
                raise Problem("批次計畫、帳戶或本機金鑰不同，未連線。請勿混用資料夾。")
        for n, stamp, status, body, seal in db.execute("SELECT * FROM segments ORDER BY n"):
            if n != len(self.done) or n >= len(self.plan) or not self.owner or seal != digest(
                    key, self.owner, self.plan[n], stamp, status, body):
                raise Problem("已存分段有缺漏或被更動，停止。")
            rows = json.loads(body)
            validate(rows, self.plan[n], status)
            self.done.append((stamp, status, rows))

    def bind(self, owner):
        if not re.fullmatch("[0-9a-f]{64}", owner) or self.owner and self.owner != owner:
            raise Problem("本次帳戶不符，未送出帳務查詢。")
        with self.db:
            self.db.execute("UPDATE snapshot SET owner=?,seal=?",
                            (owner, digest(self.key, "QHOIF", self.plan, owner)))
        self.owner = owner

    def save(self, window, status, rows):
        n = len(self.done)
        if not self.owner or n >= len(self.plan) or window != self.plan[n]:
            raise Problem("分段重複、順序或帳戶不符。")
        validate(rows, window, status)
        stamp = datetime.now(TAIPEI).isoformat(timespec="seconds")
        body = encoded(rows)
        with self.db:
            self.db.execute("INSERT INTO segments VALUES(?,?,?,?,?)",
                            (n, stamp, status, body, digest(self.key, self.owner, window, stamp, status, body)))
        self.done.append((stamp, status, rows))

    @property
    def remaining(self):
        return self.plan[len(self.done):]


@contextmanager
def snapshot(folder, plan=None):
    path = folder.expanduser().resolve()
    if path.is_relative_to(Path(__file__).resolve().parents[1]):
        raise Problem("私人帳務請存到教材目錄以外。")
    dbpath = path / "qhoif.sqlite3"
    if not dbpath.is_file():
        if not plan or (path.exists() and (not path.is_dir() or any(path.iterdir()))):
            raise Problem("請指定新的私人資料夾，或現有 QHOIF 批次。")
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    for f in (dbpath, path / ".lock.sqlite3", path / "exports"):
        if f.is_symlink():
            raise Problem("拒絕使用連結作為帳務輸出。")
    with closing(sqlite3.connect(path / ".lock.sqlite3", timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        new = not dbpath.exists()
        key = local_key(new)
        if new:
            os.close(os.open(dbpath, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        with closing(sqlite3.connect(dbpath)) as db:
            if new:
                db.executescript("""
                    CREATE TABLE snapshot(plan TEXT, owner TEXT, seal TEXT);
                    CREATE TABLE segments(n INTEGER PRIMARY KEY, stamp TEXT, status TEXT, body TEXT, seal TEXT);
                """)
            yield Book(path, db, key, plan)
