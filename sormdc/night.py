"""只讀 TXF 夜盤。觀察、正式收盤下載、期交所核對可分開執行。"""

import argparse
from datetime import date, datetime
from pathlib import Path
import sys

from .channel import Error
from .daybook import watch_night
from .models import TZ
from .nightcheck import crosscheck_night
from .nightdata import MAX_COST, collect_night
from .verify import LIMIT, Problem, record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    watch = commands.add_parser("watch", help="正式訂閱並留下私人紀錄", allow_abbrev=False)
    collect = commands.add_parser("collect", help="收盤後下載 MDC 分鐘與逐筆", allow_abbrev=False)
    check = commands.add_parser("check", help="比對期交所與已存 MDC，券商電文 0 次", allow_abbrev=False)
    for sub in (watch, collect, check):
        sub.add_argument("--out", required=True, type=Path, help="新的私人輸出資料夾")
    for sub in (watch, collect):
        sub.add_argument("--live", action="store_true", required=True, help="確認正式登入 MDC")
        sub.add_argument("--evening", type=date.fromisoformat, required=True, help="台北夜盤開盤日")
    watch.add_argument("--nearest", action="store_true", required=True, help="確認訂閱 TXF 近月")
    duration = watch.add_mutually_exclusive_group(required=True)
    duration.add_argument("--minutes", type=int, help="觀察 1 至 300 分鐘")
    duration.add_argument("--until-close", action="store_true", help="觀察至次日 05:00")
    watch.add_argument("--reconnects", type=int, choices=range(5), default=0)
    watch.add_argument("--rehearse", action="store_true", help="正常關閉第一段，等候 65 秒後重登一次")
    for sub in (collect, check):
        sub.add_argument("--source", type=Path, required=True, help="原始觀察資料夾")
    collect.add_argument("--trading-day", type=date.fromisoformat, required=True, help="期交所歸屬交易日")
    check.add_argument("--history", type=Path, required=True, help="收盤後下載的 MDC 資料夾")
    wait = check.add_mutually_exclusive_group()
    wait.add_argument("--archive", type=Path, help="本機期交所 CSV 版原始 ZIP")
    wait.add_argument("--wait-minutes", type=int, default=0, help="線上等待 0 至 240 分鐘")
    opt = parser.parse_args(argv)

    def notify(event, number):
        print(datetime.now(TZ).isoformat(timespec="seconds"), event, number, flush=True)

    try:
        if opt.action == "check":
            r = crosscheck_night(opt.source, opt.history, opt.out, archive=opt.archive,
                                 wait_minutes=opt.wait_minutes, on_status=notify)
            print(r.status, "MATCHED", r.matched, "NO_PRINTS", r.empty, "DIFFERENCES", r.differences,
                  "OVERLAP", r.overlaps, "HTTP", r.requests, "BROKER 0")
            return {"MATCH": 0, "PENDING": 3}.get(r.status, 1)
        day, used = record(0)
        cost = 4 * (opt.reconnects + 1) if opt.action == "watch" else MAX_COST
        print(f"MDC | {day} | 本機已計 {used}/{LIMIT} | 本次上限 {cost}", flush=True)
        if opt.action == "collect":
            saved = collect_night(opt.source, opt.out, evening=opt.evening, trading_day=opt.trading_day,
                                  on_status=notify)
            print("SAVED", saved, "MDC CLOSED")
            return 0
        if opt.out.is_symlink() or opt.out.exists():
            raise Error("請使用新的觀察資料夾。")
        r = watch_night(opt.out, evening=opt.evening, minutes=opt.minutes, reconnects=opt.reconnects,
                        rehearse=opt.rehearse, on_status=notify)
        print(r.status, "SESSIONS", r.sessions, "GAPS", r.gaps, "RESTORED", r.restored,
              "TRADES", r.trades, "REPAIRED", r.repaired)
        return 0 if r.status == "RECORDED" else 1
    except Error as error:
        print(str(error), file=sys.stderr)
    except (Problem, KeyboardInterrupt, OSError, EOFError):
        print("夜盤操作已停止，請檢查用量、連線與私人資料夾。", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
