"""TXF 一般日盤收盤覆核。未加 --live 時只檢查本機資料。"""

import argparse
from datetime import date
from pathlib import Path
import sqlite3
import sys

from . import Error, recheck_day
from .recheck import MAX_COST, _source
from . import taifex
from .verify import LIMIT, Problem, mdc_diagnostic, record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--source", type=Path, required=True, help="已停止寫入的日盤資料夾")
    parser.add_argument("--date", type=date.fromisoformat, required=True, help="YYYY-MM-DD")
    parser.add_argument("--live", action="store_true", help="登入 MDC 取得兩輪歷史與異常分鐘逐筆")
    parser.add_argument("--out", type=Path, help="新的私人資料夾，不能在原資料夾內")
    parser.add_argument("--taifex-out", type=Path, help="MDC 登出後接著下載期交所逐筆，另存至此")
    parser.add_argument("--wait-minutes", type=taifex.duration, help="等候期交所日盤，最長 240 分鐘")
    opts = parser.parse_args(argv)
    if opts.live != bool(opts.out):
        parser.error("正式核對請同時指定 --live 與 --out，離線時請省略兩者。")
    if opts.wait_minutes is not None and not opts.taifex_out:
        parser.error("--wait-minutes 需搭配 --taifex-out。")
    if opts.taifex_out:
        dest = opts.taifex_out.expanduser()
        if (not opts.live or dest.exists() or dest.is_symlink()
                or dest.resolve().is_relative_to(opts.source.expanduser().resolve())
                or dest.resolve().is_relative_to(opts.out.expanduser().resolve())
                or opts.out.expanduser().resolve().is_relative_to(dest.resolve())):
            parser.error("請搭配 --live 和兩個分開的新資料夾。已有覆核檔可直接用 sormdc taifex。")
    try:
        if not opts.live:
            _, _, _, saved, _, _ = _source(opts.source.expanduser(), opts.date)
            print("LOCAL", opts.date, "ROWS", len(saved), "CLOSED",
                  sum(state == "CLOSED" for _, state in saved.values()), "REQUESTS 0")
            return 0
        day, used = record(0)
        print(f"MDC | {day} | 已計 {used}/{LIMIT} | 本次最多 {MAX_COST}", flush=True)
        result = recheck_day(opts.source, opts.out, day=opts.date)
        print(f"VERIFIED {result.matched}/300 | SDK_CLOSED {result.sdk_closed}")
        print("TICK_CHECK", *result.verified)
        print("TICK_REBUILT", *result.reconstructed)
        if opts.taifex_out:
            print("MDC 已登出，日後重查期交所只需執行 sormdc taifex。", flush=True)
            return taifex.run(opts.out, opts.taifex_out, opts.date, opts.wait_minutes or 0)
        return 0
    except (Error, Problem, OSError, sqlite3.Error, EOFError, KeyboardInterrupt) as exc:
        print(mdc_diagnostic(exc) or "未完成核對。請檢查日期、原始狀態、契約、歷史權限和輸出位置。",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
