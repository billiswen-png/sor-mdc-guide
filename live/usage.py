"""教材的本機用量。只在主機預留次數，容器內逐次核對日期與餘額。"""

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import sys

from .common import Problem
from .foreign import FOREIGN

LIMIT = 1000
MAX_SEGMENTS = 62
TAIPEI = timezone(timedelta(hours=8))


def today():
    return datetime.now(TAIPEI).date().isoformat()


def planned(mode, task="both", login_only=False):
    """登入也各預留一次。釋放資源不能受額度阻擋。"""
    if task in FOREIGN:
        if mode != "sor":
            raise Problem("國外查詢僅允許 sor 模式。")
        return 1 if login_only else 2
    if mode in {"check", "probe", "prepare", "doctor"}:
        return 0
    if mode in {"history", "follow"}:
        return 3  # MDC 登入、主檔、一次歷史請求或即時歷史訂閱
    if mode not in {"mdc", "sor", "both"} or task not in {"QBal", "QINV", "both"}:
        raise Problem("無法確認查詢項目，停止預留。")
    mdc = 1 if login_only else 4  # 登入、主檔、快照、訂閱
    sor = 1 if login_only else 1 + (2 if task == "both" else 1)
    return {"mdc": mdc, "sor": sor, "both": mdc + sor}[mode]


def record(amount, *, external=False):
    """在同一筆 SQLite 寫入交易中核對上限。異常結束也不退還預留次數。"""
    if type(amount) is not int or amount < 0:
        raise Problem("本機次數必須為非負整數。")
    try:
        folder = Path.home() / ".sor-mdc-guide"
        folder.mkdir(mode=0o700, exist_ok=True)
        with closing(sqlite3.connect(folder / "usage.sqlite3", timeout=5)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS daily (
                day TEXT PRIMARY KEY, used INTEGER NOT NULL CHECK(used BETWEEN 0 AND 1000))""")
            day = today()
            row = db.execute("SELECT used FROM daily WHERE day=?", (day,)).fetchone()
            used = row[0] if row else 0
            if type(used) is not int or not 0 <= used <= LIMIT:
                raise Problem("本機計數異常，停止連線。")
            if external:
                amount = min(amount, LIMIT - used)
            if used + amount > LIMIT:
                raise Problem(f"本機每日上限 {LIMIT:,} 次，已計 {used:,}，本次需 {amount:,}。"
                              "餘額不足，未啟動新連線。")
            if amount:
                db.execute("INSERT OR REPLACE INTO daily(day,used) VALUES(?,?)", (day, used + amount))
        return day, used + amount
    except (sqlite3.Error, OSError, RuntimeError):
        raise Problem("無法核對本機用量，停止連線。請檢查家目錄權限及計數資料庫。") from None


def summary(day, used):
    return f"台北日期 {day}｜本機已計 {used:,} / {LIMIT:,} 次，剩餘 {LIMIT-used:,} 次。"


def reserve(mode, task="both", login_only=False):
    count = planned(mode, task, login_only)
    if not count:
        return "-"
    return reserve_count(count)


def reserve_count(count):
    if type(count) is not int or not 1 <= count <= MAX_SEGMENTS + 1:
        raise Problem("預留批次大小異常。")
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise Problem("請在本機互動終端機執行。")
    day, used = record(count)
    print(f"本次預留 {count} 次。{summary(day, used)}", flush=True)
    return f"{day}/{count}"


class Allowance:
    """跨服務共用本次預留。傳遞的次數與日期不含主機計數檔或帳密。"""

    def __init__(self, ticket="-"):
        self.day, self.left = "", 0
        if ticket != "-":
            day, _, count = ticket.partition("/")
            if day != today() or count not in tuple(map(str, range(1, MAX_SEGMENTS + 2))):
                raise Problem("預留日期或次數無效，請從教材主程式重新啟動。")
            self.day, self.left = day, int(count)

    def take(self):
        if self.day != today() or self.left <= 0:
            raise Problem("已跨台北午夜或本次沒有可用額度，停止新請求。")
        self.left -= 1


def assign(ticket, *modules):
    allowance = Allowance(ticket)
    for module in modules:
        if module is not None:
            module["allowance"] = allowance


def main(argv=None):
    parser = argparse.ArgumentParser(description="查看教材用量。沒有網路連線或重設功能。")
    parser.add_argument("--add-external", type=int, default=0, metavar="N",
                        help="額外記入其他程式或裝置今天的 N 次用量，只能增加")
    args = parser.parse_args(argv)
    try:
        print(summary(*record(args.add_external, external=True)))
        print("只涵蓋這個使用者透過教材送出的請求及手動登記的用量。實際電文依券商紀錄。")
    except Problem as error:
        print(error)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
