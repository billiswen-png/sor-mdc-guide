"""TXF 日盤訂閱與歷史一分 K 回補。未指定正式參數時只試載。"""

import argparse
from datetime import datetime
import sys

from . import Client, Error, watch_day
from .daybook import _validate
from .models import TZ
from .verify import LIMIT, Problem, mdc_diagnostic, record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="正式登入 MDC")
    parser.add_argument("--nearest", action="store_true", help="確認使用 TXF 近月")
    parser.add_argument("--out", help="私人資料夾，保存 mdc.sqlite3")
    duration = parser.add_mutually_exclusive_group()
    duration.add_argument("--minutes", type=int, help="觀察 1 至 300 分鐘，最晚日盤收盤")
    duration.add_argument("--until-close", action="store_true", help="持續到日盤收盤後 10 秒")
    parser.add_argument("--reconnects", type=int, choices=range(5), default=0)
    parser.add_argument("--wait-minutes", type=int, default=20, help="每次斷線等候本機路由，1 至 60 分鐘")
    opts = parser.parse_args(argv)
    if opts.live:
        if not (opts.nearest and opts.out and (opts.until_close or opts.minutes is not None)):
            parser.error("請指定 --live --nearest --out，並選 --minutes 或 --until-close。")
    elif opts.nearest or opts.out or opts.minutes is not None or opts.until_close or opts.reconnects:
        parser.error("未啟用 --live，請省略觀察選項。")

    def report(event, session):
        print(datetime.now(TZ).strftime("%H:%M:%S"), "MDC", session, event, flush=True)

    try:
        maximum = _validate(opts.minutes, opts.reconnects, opts.wait_minutes) if opts.live else 0
        day, used = record(0)
        print(f"MDC | {day} | 已計 {used}/{LIMIT} | 本次最多 {maximum}", flush=True)
        if used + maximum > LIMIT:
            raise Error("額度不足。")
        if not opts.live:
            with Client() as api:
                api.probe("mdc")
            print("MDC 試載 OK，未登入。")
            return 0
        result = watch_day(opts.out, minutes=opts.minutes, reconnects=opts.reconnects,
                           wait_minutes=opts.wait_minutes, on_status=report)
        print(result.status, "SESSIONS", result.sessions, "GAPS", result.gaps,
              "RESTORED", result.restored, "FRESH", result.trades, "DISCARDED", result.discarded)
        print(f"CLOSED_BARS {result.closed}/{result.expected} | MISSING {result.missing} | "
              f"CONFLICT {result.conflicts} | REPAIRED {result.repaired} | "
              f"REPEATS {result.repeats} | MATCHED {result.checked}")
        return 0 if result.status == "COMPLETE" else 1
    except (Error, Problem, OSError, EOFError, KeyboardInterrupt) as exc:
        print(mdc_diagnostic(exc) or "日盤觀察已停止。請核對最近階段、契約、用量與資料集。",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
