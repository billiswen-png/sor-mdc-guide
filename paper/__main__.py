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
from .daily import session
from .compare import save_pair
from .engine import Model, PRODUCTS, Portfolio
from .report import save
from .risk import Managed, Rules, demo_rules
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
        p.add_argument("--compare", action="store_true", help="同一批行情並排比較原策略與風控版")
        p.add_argument("--stop-loss", type=int, help="距離進場成交價幾點停損")
        p.add_argument("--take-profit", type=int, help="距離進場成交價幾點停利")
        p.add_argument("--trailing-stop", type=int, help="從有利價回退幾點觸發移動停損")
        p.add_argument("--risk-pct", help="每筆預算占當前權益的百分比，0.1 表示 0.1%%")
        p.add_argument("--max-contracts", type=int, help="同時最多持有幾口，預設一口")
        p.add_argument("--margin", type=int, help="每口預留的假設原始保證金，元")
        p.add_argument("--daily-loss", type=int, help="15:00 起算的單日最大虧損門檻，元")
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


def configured(args):
    fields = ("stop_loss", "take_profit", "trailing_stop", "risk_pct", "max_contracts", "margin", "daily_loss")
    values = {k: getattr(args, k) for k in fields if getattr(args, k) is not None}
    if not values:
        if not args.compare:
            return None
        if args.mode == "demo":
            return demo_rules()
        raise Problem("比較個人資料時請明確指定風控參數，例如 --stop-loss 4。")
    if "risk_pct" in values:
        values["risk_pct"] = Decimal(values["risk_pct"])
    return Rules(**values)


def output(accounts, path, partial=False):
    if len(accounts) == 2:
        return save_pair(*accounts, path, partial)
    return save(accounts[0], path, partial)


def follow(args, accounts):
    account = accounts[-1]
    root = PRODUCTS[account.model.product][0]
    platform = ["--sdk", str(args.sdk)] if args.sdk else ["--mdc-sdk", str(args.mdc_sdk)]
    if args.context:
        platform += ["--context", args.context]
    opts = bars.options(["follow", "--root", root, "--symbol", account.symbol,
                         "--out", str(args.data), "--minutes", "60",
                         "--seconds", str(args.seconds), *platform])
    observers = [Forward(p) for p in accounts]

    def observe(book, changes, now):
        for feed in observers:
            feed(book, changes, now)

    rc = None
    partial = True
    try:
        # 在既有 follow 內預留 3 次。歷史回補與即時事件共用唯一一次訂閱。
        rc = bars.run(opts, observer=observe)
        for feed in observers:
            feed.check_time(int(time.time()))
        partial = rc != 0
        return 3 if partial or not account.signals else 0
    finally:
        if any(p.seen for p in accounts) or rc is not None:
            output(accounts, args.out, partial)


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
    rules = configured(args)
    for name in (("backtest", "replay") if demo else (args.mode,)):
        accounts = [Portfolio(model, symbol, name)] if args.compare or not rules else []
        managed = Managed(model, symbol, name, rules) if rules else None
        if managed:
            accounts.append(managed)
        if name == "live":
            with session(managed):
                return follow(args, accounts)
        for account in accounts:
            simulate(account, rows, getattr(args, "since", None), getattr(args, "until", None))
        output(accounts, args.out)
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
