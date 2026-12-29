"""用期交所逐筆核對 MDC 已完成的 300 根 TXF 日盤，券商電文 0 次。"""

import argparse
from datetime import date
from pathlib import Path
import sys

from .channel import Error
from .exchange import crosscheck_day


def duration(value):
    n = int(value)
    if not 0 <= n <= 240:
        raise argparse.ArgumentTypeError("等待限制為 0 至 240 分鐘。")
    return n


def run(source, out, day, wait_minutes=0, archive=None):
    def notify(status, attempt):
        print("TAIFEX", status, "HTTP", attempt, "尚無一般日盤，未核對。", flush=True)

    try:
        result = crosscheck_day(source, out, day=day, archive=archive, wait_minutes=wait_minutes,
                                on_status=notify)
    except Error as exc:
        print("TAIFEX ERROR |", exc, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("查核已中止。", file=sys.stderr)
        return 130
    if result.status == "PENDING":
        print("PENDING | 日盤檔尚未取得，請稍後再查，勿使用夜盤補值。")
        return 3
    print(f"TAIFEX {result.status} | {result.matched}/300 | AVAILABLE {result.available} "
          f"| HTTP {result.requests} | BROKER 0")
    if result.second_matches:
        print("SECOND_PRICE_VOLUME MATCH", *result.second_matches)
    for stamp, issue in result.differences:
        print(stamp, issue)
    return 0 if result.status == "MATCH" else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--source", type=Path, required=True, help="包含 mdc.sqlite3 的收盤覆核資料夾")
    parser.add_argument("--date", type=date.fromisoformat, required=True, help="交易日 YYYY-MM-DD")
    parser.add_argument("--out", type=Path, required=True, help="新的私人核對資料夾")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--archive", type=Path, help="離線使用已有的官方 CSV 版 ZIP")
    options.add_argument("--wait-minutes", type=duration, default=0, help="等候日盤上限，預設只查一次")
    opts = parser.parse_args(argv)
    return run(opts.source, opts.out, opts.date, opts.wait_minutes, opts.archive)


if __name__ == "__main__":
    raise SystemExit(main())
