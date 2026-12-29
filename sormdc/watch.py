"""在指定時限內觀察 TXF 近月，預設只檢查安裝，不登入。"""

import argparse
import sys

from . import Client, Error, watch_quotes
from .verify import LIMIT, Problem, mdc_diagnostic, record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="正式登入 MDC")
    parser.add_argument("--nearest", action="store_true", help="選取當次主檔的 TXF 唯一近月")
    parser.add_argument("--reconnects", type=int, choices=(0, 1, 2), default=0)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--rehearse", action="store_true", help="收到三次新成交更新後正常登出，再恢復同約")
    opts = parser.parse_args(argv)
    if opts.live != opts.nearest or (not opts.live and (opts.rehearse or opts.reconnects)):
        parser.error("正式觀察請同時指定 --live 與 --nearest。離線不重連。")
    if not 1 <= opts.seconds <= 300 or (opts.rehearse and opts.reconnects != 1):
        parser.error("秒數限 1 至 300，演練請指定 --reconnects 1。")
    try:
        day, used = record(0)
        cost = 3 * (opts.reconnects + 1) if opts.live else 0
        print(f"MDC | {day} | 已計 {used}/{LIMIT} | 本次最多 {cost}", flush=True)
        if used + cost > LIMIT:
            print("額度不足，未登入。")
            return 2
        with Client() as api:
            api.probe("mdc")
        if not opts.live:
            print("MDC 試載 OK，未登入。")
            return 0

        def report(event, session):
            print(f"MDC {session} | {event}", flush=True)

        result = watch_quotes(lambda tick: None, seconds=opts.seconds, reconnects=opts.reconnects,
                              rehearse=opts.rehearse, on_status=report)
        print(f"{result.status} | SESSIONS {result.sessions} | GAPS {result.gaps} | "
              f"RESTORED {result.restored} | FRESH {result.trades} | DISCARDED {result.discarded}")
        return 0 if result.status == "COMPLETE" else 1
    except (Error, Problem, OSError, EOFError, KeyboardInterrupt) as exc:
        print(mdc_diagnostic(exc) or "MDC 觀察已中止。請核對最近階段、授權、網路與用量。",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
