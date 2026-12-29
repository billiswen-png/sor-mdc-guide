"""Private, bounded close-of-session downloads. No background or stored credentials."""

from contextlib import closing as close_db
from datetime import date, datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time

from .channel import Error
from .client import Client
from .daybook import night_bounds, _runtime
from .models import TZ
from .recovery import _budget

SLOTS = 840
WIDTH = 15 * 60
WINDOWS = 56
MAX_COST = 2 + 2 + WINDOWS


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write(path, data):
    encoded = json.dumps(data, allow_nan=False, separators=(",", ":")).encode()
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(encoded)
    expected = hashlib.sha256(encoded).hexdigest()
    if digest(path) != expected:
        raise Error("本機回覆檔案核對失敗。")
    return expected


def read(path, checksum=None):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 16 * 1024**2:
        raise Error("找不到有效的本機夜盤回覆。")
    raw = path.read_bytes()
    if checksum is not None and hashlib.sha256(raw).hexdigest() != checksum:
        raise Error("本機回覆檔案已改變。")
    return json.loads(raw)


def dates(evening, trading_day):
    opening, closing = night_bounds(evening)
    if (type(trading_day) is not date or trading_day.weekday() >= 5
            or not evening < trading_day <= evening + timedelta(days=31)):
        raise Error("請另外指定期交所歸屬交易日，假期前後請核對交易日曆。")
    if time.time() <= closing + 60:
        raise Error("請在夜盤結束一分鐘後再覆核。")
    return opening, closing


def plan(opening):
    yield "night", opening, "session.json"
    yield "night_plus", opening, "extended.json"
    for i in range(WINDOWS):
        yield "prints", opening + i * WIDTH, f"prints-{i:02d}.json"


def source(folder, opening, closing):
    path = folder / "mdc.sqlite3"
    if folder.is_symlink() or path.is_symlink() or not path.is_file() or any(
            Path(str(path) + suffix).exists() for suffix in ("-journal", "-wal", "-shm")):
        raise Error("請先關閉夜盤資料庫。")
    before = digest(path)
    origin, symbol = _runtime().identity(path)
    with close_db(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if (origin != "mdc" or not re.fullmatch(r"TXF\.[0-9]{4}", symbol)
                or db.execute("PRAGMA quick_check").fetchall() != [("ok",)]
                or db.execute("SELECT count(*) FROM series").fetchone() != (1,)
                or db.execute("SELECT opening,closing FROM feed_window").fetchall() != [(opening, closing)]
                or db.execute("SELECT 1 FROM requests WHERE result='RUNNING'").fetchone()
                or not db.execute("SELECT 1 FROM feed_tape WHERE decision IN ('ACCEPT','JUMP')").fetchone()):
            raise Error("未找到指定夜盤的實際訂閱紀錄。")
    if before != digest(path):
        raise Error("觀察資料已變動。")
    return symbol, before


def collect_night(observation, out, *, evening, trading_day, on_status=None,
                  host=None, username=None, password=None):
    """MDC 兩次分鐘及 56 次逐筆。一份原始檔對應一次回覆，完成登出後才寫入清單。"""
    from . import verify
    begin, end = dates(evening, trading_day)
    folder, dest = Path(observation).expanduser(), Path(out).expanduser()
    if (dest.exists() or dest.is_symlink() or dest.resolve().is_relative_to(folder.resolve())
            or on_status is not None and not callable(on_status)):
        raise Error("請使用新的獨立輸出資料夾，並核對回呼設定。")
    try:
        symbol, before = source(folder, begin, end)
        day = _budget(verify, MAX_COST)
        dest.mkdir(mode=0o700, parents=True)
        files = {}
        with Client() as api:
            api.login("mdc", host=host, username=username, password=password)
            _budget(verify, MAX_COST - 1, day)
            contracts = api.mdc.contracts("TXF")
            hits = [c for c in contracts if c.root == "TXF" and c.symbol == symbol
                    and c.last_trading_day > int(day.replace("-", ""))]
            if len(hits) != 1:
                raise Error("無法從當次主檔核對原契約。")
            code = api.mdc._symbol(hits[0])
            for kind, start, name in plan(begin):
                _budget(verify, 1, day)
                rows = api._send("mdc", "postclose", kind=kind, symbol=code, start=start)
                files[name] = write(dest / name, [symbol, kind, start, rows])
                if on_status:
                    on_status(kind, len(files))
        if source(folder, begin, end) != (symbol, before):
            raise Error("原始訂閱資料在核對期間改變。")
        write(dest / "manifest.json", dict(symbol=symbol, evening=evening.isoformat(),
              trading_day=trading_day.isoformat(), source_sha256=before, files=files, closed=True))
        return len(files)
    except (OSError, ValueError, sqlite3.Error, _runtime().Problem):
        raise Error("夜盤下載或本機輸出失敗，請保留已收到的回覆。") from None
