"""python -m bars demo | probe | history | inspect | follow | export"""

import argparse
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time

from live.common import Problem
from . import demo
from .link import connected
from .model import SYMBOL, iso, minute
from .output import chart, export
from .store import database, identity, inspect_data


def options(argv=None):
    parser = argparse.ArgumentParser(description="TAIFEX 歷史下載、即時更新與 1 / 5 / 15 分 K")
    actions = parser.add_subparsers(dest="mode", required=True)
    for name in ("demo", "inspect", "export", "probe", "history", "follow"):
        p = actions.add_parser(name)
        if name != "probe":
            p.add_argument("--out", type=Path, required=name in ("inspect", "export"), help="獨立的本機資料夾")
        if name in ("demo", "inspect", "export"):
            continue
        platform = p.add_mutually_exclusive_group(required=True)
        platform.add_argument("--sdk", type=Path, help="Windows 官網 PySor ZIP")
        platform.add_argument("--mdc-sdk", type=Path, help="Mac 官網 MDC ZIP 或 lib64 目錄")
        p.add_argument("--context", help="Mac 的本機 Docker context")
        if name == "probe":
            continue
        p.add_argument("--root", default="TXF", help="TAIFEX 商品根")
        p.add_argument("--symbol", help="同一商品根下的完整主檔代碼，省略時互動選取")
        p.add_argument("--minutes", type=int, help="最近 1 至 1440 分鐘")
        if name == "history":
            p.add_argument("--from", dest="since", help="台北開盤時間 YYYY-MM-DD HH:MM")
            p.add_argument("--to", dest="until", help="台北結束時間，不含此分鐘")
        else:
            p.add_argument("--seconds", type=int, default=120, help="訂閱 5 至 900 秒")
    a = parser.parse_args(argv)
    if getattr(a, "sdk", None) and a.context:
        parser.error("Windows 不使用 Docker context")
    if a.mode in ("history", "follow"):
        if not re.fullmatch("[A-Z0-9]{1,12}", a.root) or (a.symbol and not SYMBOL.fullmatch(a.symbol)):
            parser.error("請核對商品根和合約格式")
        if a.minutes is not None and not 1 <= a.minutes <= 1440:
            parser.error("--minutes 允許 1 到 1440")
        if a.mode == "history":
            if bool(a.since) != bool(a.until) or (a.since and a.minutes is not None):
                parser.error("請成對填寫 --from 和 --to，或單用 --minutes")
        elif not 5 <= a.seconds <= 900:
            parser.error("--seconds 允許 5 到 900")
    return a


def window(a, now, latest=None):
    right = now // 60 * 60
    left = right - (a.minutes or 60) * 60
    if a.mode == "history":
        if a.since:
            left, right = minute(a.since), minute(a.until)
        if not 0 < right - left <= 86400 or right > now or left < 0:
            raise Problem("請選已結束的台北時間，單次大於 0 且至多 24 小時。")
        return left, right
    if a.minutes is None and latest is not None:
        left = min(left, latest)
        if right - left > 86400:
            raise Problem("距上次收盤超過 24 小時。請分段補查，或以 --minutes 明確選擇近端範圍。")
    return left, None


def download(pipe, book, args, observer=None):
    left, end = window(args, int(time.time()), book.latest())
    print("TAIFEX", book.symbol, iso(left), "→", iso(end) if end else "即時")
    book.start(args.mode, left, end)
    result = "STOPPED"
    last_draw = -10
    try:
        pipe.send([book.symbol, left, end, getattr(args, "seconds", 0)])
        print(f"已受理 RequestId={pipe.expect('accepted')}。資料僅寫到本機。")
        while True:
            kind, payload = pipe.read()
            if kind == "done":
                break
            if kind == "unsubscribe":
                print(f"已要求解除歷史訂閱 RequestId={payload}。")
                continue
            if kind == "pulse":
                if observer:
                    observer(book, [], int(time.time()))
                if book.seen:
                    book.put([], int(time.time()))
                    chart(book, active=True)
                continue
            if kind != "rows":
                raise Problem("意外的行情事件。")
            now = int(time.time())
            changes = book.put(payload, now)
            if observer:
                observer(book, changes, now)
            if not payload:
                print("EMPTY | 本次回覆零筆，保留既有資料。")
            if time.monotonic() - last_draw >= 1 and book.seen:
                last_draw = time.monotonic()
                print(f"本次已收 {len(book.seen)} 個分鐘，即時寫入 {book.live} 次。")
                if end is None:
                    chart(book, active=True)
        gap = book.missing()
        conflict = book.db.execute(
            "SELECT COUNT(*) FROM minutes WHERE state='CONFLICT' AND start>=? AND start<?",
            (left, end or int(time.time()) + 60)).fetchone()[0]
        if end is not None:
            print(f"時窗內未收到 {gap} 個分鐘，包含可能的休市或無成交。")
        print(f"重複 {book.duplicates} 次，時窗內衝突 {conflict} 根。")
        if not book.seen or conflict or gap or (end is None and not book.live):
            result = "INCOMPLETE"
        else:
            result = "HISTORY" if end is not None else "REALTIME"
        print(result, "| 即時僅表示觀察到更新，不保證時段完整。")
        return 3 if result == "INCOMPLETE" else 0
    finally:
        book.finish(result)
        export(book)


def run(args, observer=None):
    home = Path.home() / "MDC-Classroom"
    if args.mode == "demo":
        path = args.out or home / "demo"
        with database(path, "demo", demo.SYMBOL) as book:
            for title, note in demo.simulate(book):
                print(title, "|", note)
            export(book, demo.frames())
        return 0
    if args.mode in ("inspect", "export"):
        path = args.out.expanduser()
        if not (path / "mdc.sqlite3").is_file():
            raise Problem("請指定含 mdc.sqlite3 的課程資料夾。")
        source, symbol = identity(path / "mdc.sqlite3")
        if args.mode == "inspect":
            print(source, "TAIFEX", symbol)
            inspect_data(path / "mdc.sqlite3")
            return 0
        with database(path, source, symbol) as book:
            export(book, demo.frames() if source == "demo" else None)
        return 0
    if args.mode != "probe":
        window(args, int(time.time()))
        if args.out and args.out.expanduser().exists():
            path = args.out.expanduser()
            if not path.is_dir() or (not (path / "mdc.sqlite3").is_file() and any(path.iterdir())):
                raise Problem("請指定空資料夾，或沿用同一份 MDC 課程資料，停止登入。")
        if args.out and (args.out.expanduser() / "mdc.sqlite3").is_file():
            source, symbol = identity(args.out.expanduser() / "mdc.sqlite3")
            if source != "mdc" or (args.symbol and args.symbol != symbol):
                raise Problem("這個目錄的來源或合約不符，停止登入。")
            print("沿用已儲存的合約", symbol)
            args.symbol = symbol
    with connected(args) as pipe:
        symbol = pipe.select(args)
        if args.mode == "probe":
            print("PROBE OK | 歷史元件與合成測試通過，未登入或查詢。")
            return 0
        folder = args.out or home / ("TAIFEX-" + symbol)
        with database(folder, "mdc", symbol) as book:
            return download(pipe, book, args, observer)


def main():
    try:
        return run(options())
    except (KeyboardInterrupt, EOFError):
        print("已中止，請確認資料表及最後收盤狀態。")
        return 130
    except Problem as error:
        print(error)
    except (OSError, sqlite3.Error, ValueError, subprocess.TimeoutExpired) as error:
        print(f"執行未完成（{type(error).__name__}），請檢查環境、檔案權限或關閉占用中的 CSV。")
    return 2


if __name__ == "__main__":
    sys.exit(main())
