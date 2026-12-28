"""即時模擬的單日損益另存於本機。與查詢用量分開，不接收連線資料。"""

from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
import time

from live.common import Problem
from .risk import day_key


@contextmanager
def session(account):
    """只對啟用日限額的 live 生效。保留中斷狀態，避免並行或異常退出後不知情重開。"""
    if account is None or not account.rules.daily_loss:
        yield
        return
    folder = Path.home() / ".sor-mdc-guide"
    folder.mkdir(mode=0o700, exist_ok=True)
    day = day_key(int(time.time()))
    with closing(sqlite3.connect(folder / "paper-risk.sqlite3", timeout=4)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS paper_days (
                day TEXT PRIMARY KEY, pnl INTEGER NOT NULL, locked INTEGER NOT NULL, active INTEGER NOT NULL)""")
            prior, locked, active = db.execute(
                "SELECT pnl,locked,active FROM paper_days WHERE day=?", (day,)).fetchone() or (0, 0, 0)
            if active or type(prior) is not int:
                raise Problem("同時段已有工作或上次異常中止，不能核對日損。請改做離線練習。")
            if locked or prior <= -account.rules.daily_loss:
                raise Problem("本時段已達單日虧損門檻，停止新的風控模擬。請改做離線練習。")
            db.execute("INSERT OR REPLACE INTO paper_days VALUES(?,?,0,1)", (day, prior))
        account.prior = prior
        try:
            account.roll(int(time.time()))
            if account.day != day:
                raise Problem("啟動時跨過 15:00，請重新核對時段。")
            print("PAPER 風控版｜台北 15:00 起算，已載入同一時段的本機損益。")
            yield
        finally:
            # 每次仍從空手開始。帶入上次停止時的估值，既有未平倉不捏造平倉。
            net = account.equity[-1]["equity"] - account.model.capital if account.equity else 0
            with db:
                db.execute("UPDATE paper_days SET pnl=?,locked=?,active=0 WHERE day=?",
                           (prior + net, int(account.locked), day))
