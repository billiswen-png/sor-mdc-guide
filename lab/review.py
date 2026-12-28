"""第 15 課。從個人 MDC 分 K 檔案檢查完整性。不連線、不填補缺口。"""

import argparse
from collections import Counter
import csv
from pathlib import Path
import sqlite3

from bars.model import aggregate, iso
from live.common import Problem
from paper.data import check_bar, dataset
from paper.strategy import target


def review(path, product):
    _, rows = dataset(path, product)
    if not rows:
        raise Problem("沒有分 K。請先完成歷史下載。")
    states = Counter(b.state for b in rows)
    runs, run, previous = [], [], None
    for bar in rows:
        check_bar(bar)
        if previous is not None and bar.start <= previous:
            raise Problem("資料重複或逆序。")
        if bar.state != "CLOSED" or previous is None or bar.start - previous != 60:
            run = []
        if bar.state == "CLOSED":
            if not run:
                runs.append(run)
            run.append(bar)
        previous = bar.start
    if not runs:
        raise Problem("沒有可用的連續收盤資料。")
    best = max(runs, key=len)
    lines = ["# MDC 本機資料檢查", "", f"商品規格 {product}，共 {len(rows)} 根。",
             "　".join(f"{k} {v}" for k, v in sorted(states.items())),
             f"可用連續段共 {len(runs)} 段，最長 {len(best)} 根。請核對休市和未成交分鐘。",
             "最長段的開盤時間範圍（右端不含）",
             '--from "' + iso(best[0].start)[:16].replace("T", " ") + '" --to "'
             + iso(best[-1].start + 60)[:16].replace("T", " ") + '"']
    index = {b.start: i for i, b in enumerate(best)}
    for period in (5, 15):
        complete = [b for b in aggregate(best, period) if b.state == "CLOSED"]
        for b in complete:
            i = index[b.start]
            part = best[i:i + period]
            if (len(part) != period or b.ohlcv() != (part[0].open, max(x.high for x in part),
                    min(x.low for x in part), part[-1].close, sum(x.volume for x in part))):
                raise Problem("分 K 彙整未通過驗算。")
        lines.append(f"最長段可核對的完整 {period} 分 K 共 {len(complete)} 根。")
    lines.append("策略暖機完成" if target([b.close for b in best[-5:]], 2, 5) is not None else "不足五根，尚未暖機。")
    return "\n".join(lines) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description="檢查自己下載的 MDC 一分 K 並產生私人品質報告")
    p.add_argument("--data", required=True, type=Path)
    p.add_argument("--product", required=True, choices=("TX", "MTX"))
    p.add_argument("--save", type=Path)
    args = p.parse_args(argv)
    try:
        report = review(args.data, args.product)
        if args.save:
            with args.save.expanduser().open("x", encoding="utf-8") as f:
                f.write(report)
        print(report, end="")
        return 0
    except Problem as exc:
        print(exc)
    except (OSError, ValueError, sqlite3.Error, csv.Error) as exc:
        print(f"未完成（{type(exc).__name__}），請確認來源檔及新報告路徑。")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
