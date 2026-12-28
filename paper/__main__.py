"""python -m paper demo | backtest | replay | live"""

import argparse
import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

from bars import __main__ as bars
from live.common import Problem
from .data import dataset, example
from .engine import Model, PRODUCTS, Portfolio
from .report import save
from .stream import Forward, simulate


def options(argv=None):
    parser = argparse.ArgumentParser(description="MDC 策略與模擬成交，永不傳送委託")
    subs = parser.add_subparsers(dest="mode", required=True)
    for name in ("demo", "backtest", "replay", "live"):
        p = subs.add_parser(name, allow_abbrev=False)
        p.add_argument("--out", type=Path, default=Path.home() / "MDC-Classroom" / "paper-reports",
                       help="報告根目錄，每次另建一個子目錄")
        p.add_argument("--fast", type=int, default=2, help="快均線根數")
        p.add_argument("--slow", type=int, default=5, help="慢均線根數")
        p.add_argument("--long-only", action="store_true", help="只做多，負訊號改為空手")
        p.add_argument("--capital", type=int, default=1_000_000, help="起始本金，新臺幣")
        p.add_argument("--fee", type=int, default=20, help="每口每邊手續費，示例 20 元")
        p.add_argument("--slippage", type=int, default=1, help="每邊不利滑價跳數")
        p.add_argument("--tax-rate", help="小數稅率，TX 和 MTX 預設 0.00002，DEMO 為 0")
        if name == "demo":
            continue
        p.add_argument("--data", type=Path, required=True, help="第 12 課資料夾，離線亦可用 bars-1m.csv")
        p.add_argument("--product", choices=("TX", "MTX") if name == "live" else tuple(PRODUCTS),
                       required=True, help="核對合約規格後指定商品")
        if name == "live":
            platform = p.add_mutually_exclusive_group(required=True)
            platform.add_argument("--sdk", type=Path, help="Windows 的 PySor ZIP")
            platform.add_argument("--mdc-sdk", type=Path, help="Mac 的 MDC ZIP 或 lib64 目錄")
            p.add_argument("--context", help="本機 Docker context")
            p.add_argument("--seconds", type=int, default=300, help="觀察 5 至 900 秒")
        else:
            p.add_argument("--from", dest="since", help="台北開盤時間 YYYY-MM-DD HH:MM")
            p.add_argument("--to", dest="until", help="不含此分鐘")
    return parser.parse_args(argv)


def follow(args, account):
    root = PRODUCTS[account.model.product][0]
    platform = ["--sdk", str(args.sdk)] if args.sdk else ["--mdc-sdk", str(args.mdc_sdk)]
    if args.context:
        platform += ["--context", args.context]
    opts = bars.options(["follow", "--root", root, "--symbol", account.symbol,
                         "--out", str(args.data), "--minutes", "60",
                         "--seconds", str(args.seconds), *platform])
    observer = Forward(account)
    rc = None
    partial = True
    try:
        # 在既有 follow 內預留 3 次。歷史回補與即時事件共用唯一一次訂閱。
        rc = bars.run(opts, observer=observer)
        observer.check_time(int(time.time()))
        partial = rc != 0
        return 3 if partial or not account.signals else 0
    finally:
        if account.seen or rc is not None:
            save(account, args.out, partial)


def run(args):
    demo = args.mode == "demo"
    product = "DEMO" if demo else args.product
    default_rate = "0" if product == "DEMO" else "0.00002"
    rate = Decimal(args.tax_rate if args.tax_rate is not None else default_rate)
    model = Model(product, args.fast, args.slow, args.capital, args.fee, args.slippage, rate, args.long_only)
    if demo:
        symbol, rows = "SIM.01", example()
    else:
        symbol, rows = dataset(args.data, product, live=args.mode == "live")
    print("PAPER | 本機模擬，不傳送委託。", symbol, product, f"每點 {model.point} 元")
    if args.mode == "live":
        return follow(args, Portfolio(model, symbol, "live"))
    for name in (("backtest", "replay") if demo else (args.mode,)):
        account = Portfolio(model, symbol, name)
        simulate(account, rows, getattr(args, "since", None), getattr(args, "until", None))
        save(account, args.out)
    return 0


def main():
    try:
        return run(options())
    except (KeyboardInterrupt, EOFError):
        print("已中止。若已產生報告，僅供核對中斷前的事件。")
        return 130
    except Problem as exc:
        print(exc)
    except (OSError, sqlite3.Error, csv.Error, ValueError, InvalidOperation, subprocess.TimeoutExpired) as exc:
        print(f"未完成（{type(exc).__name__}）。請核對數值、來源檔、環境與讀寫權限。")
    return 2


if __name__ == "__main__":
    sys.exit(main())
