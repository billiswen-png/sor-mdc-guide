"""python -m study demo | plan | fit | verify。所有子命令均不連線。"""

import argparse
import csv
from datetime import datetime
from decimal import InvalidOperation
from pathlib import Path
import sqlite3
import sys

from bars.model import TZ
from live.common import Problem
from .design import DEMO, Plan, experiment, source
from .files import final, train


def options(argv=None):
    parser = argparse.ArgumentParser(description="一分 K 參數搜尋與樣本外驗證，離線、零查詢、無委託")
    actions = parser.add_subparsers(dest="mode", required=True)
    for mode in ("demo", "plan", "fit", "verify"):
        p = actions.add_parser(mode, allow_abbrev=False)
        if mode in ("demo", "fit"):
            p.add_argument("--out", type=Path, help="新實驗目錄，預設以台北時間命名")
        if mode == "demo":
            continue
        p.add_argument("--data", type=Path, help="第 12 課資料夾、資料庫或一分 K CSV，省略則用合成資料")
        if mode == "verify":
            p.add_argument("--run", type=Path, required=True, help="已完成 fit 的原目錄")
            continue
        p.add_argument("--product", choices=["DEMO", "TX", "MTX"], default="DEMO")
        p.add_argument("--from", dest="since", help="台北起始分鐘")
        p.add_argument("--to", dest="until", help="台北終止分鐘，不含")
        p.add_argument("--day-window", help="例如 09:00-10:00，改用每日固定時段為單位")
        for name, label in (("train", "固定訓練長度"), ("test", "每輪測試長度及步長"),
                            ("gap", "訓練與測試間隔"), ("holdout", "獨立最終測試長度"),
                            ("min_trades", "訓練最少自然平倉筆數"), ("capital", "模擬本金"),
                            ("fee", "每口每邊手續費"), ("slippage", "單邊滑價跳數"),
                            ("max_contracts", "口數上限"), ("margin", "每口保證金假設")):
            p.add_argument("--" + name.replace("_", "-"), type=int, default=getattr(Plan, name), help=label)
        for key in ("fast", "slow", "stop_loss", "take_profit", "trailing_stop", "daily_loss"):
            p.add_argument("--" + key.replace("_", "-"), default=getattr(Plan, key),
                           help="候選值以逗號分開，預設 " + getattr(Plan, key))
        p.add_argument("--objective", choices=("net", "net-dd"), default="net-dd", help="淨額或淨額減最大回撤")
        p.add_argument("--tax-rate", help="固定稅率小數，TX 與 MTX 預設 0.00002")
        p.add_argument("--risk-pct", help="固定每筆風險百分比，需每組都有停損")
        p.add_argument("--long-only", action="store_true", help="只做多")
    return parser.parse_args(argv)


def run(args):
    print("OFFLINE | 本機研究，電文 0 次，不傳送委託。")
    data = getattr(args, "data", None)
    if args.mode == "verify":
        folder = args.run.expanduser()
    else:
        plan = DEMO if args.mode == "demo" else Plan(**{
            k: v for k, v in vars(args).items() if k not in ("data", "mode", "out")})
        if args.mode == "plan":
            symbol, rows = source(plan, data)
            groups, excluded, _, trials, folds, last, warm = experiment(rows, plan)
            print(symbol, "可用單位", len(groups), "排除", excluded, "共同暖機", warm, "根")
            print("候選", len(trials), "組｜滾動", len(folds), "輪｜含最後重選共",
                  len(trials) * (len(folds) + 1), "次訓練")
            print("首輪與最終區間的索引（右端不含）", folds[0], last)
            return 0
        folder = (args.out or Path.home() / "MDC-Classroom" / "studies" /
                  datetime.now(TZ).strftime("%Y%m%d-%H%M%S-%f")).expanduser()
        report = train(plan, data, folder)
        print("候選", len(report["candidates"]), "組｜滾動", len(report["folds"]), "輪｜訓練",
              report["trials"], "次")
        print("首輪選擇", report["initial"], "最終預選", report["refit"]["pick"]["candidate"])
        print("開發報告", (folder / "report.html").resolve())
        if args.mode == "fit":
            print("最終樣本尚未評分。確認設定後再使用 verify --run 指定這個目錄。")
            return 0
    test = final(folder, data)
    print("最終段淨額（原策略、固定、滾動）", *(test[a]["net"] for a in ("base", "fixed", "rolling")))
    print("最終報告", (folder / "final" / "report.html").resolve())
    return 0


def main():
    try:
        return run(options())
    except Problem as err:
        print(err)
    except (OSError, ValueError, KeyError, TypeError, InvalidOperation, sqlite3.Error, csv.Error) as err:
        print(f"未完成（{type(err).__name__}），請核對參數、資料、實驗目錄和權限。")
    except KeyboardInterrupt:
        print("已中止，請勿使用尚未寫完的報告。")
        return 130
    return 2


if __name__ == "__main__":
    sys.exit(main())
