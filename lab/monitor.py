"""第 5 課。唯讀核對本機 MDC 和 SOR 快照，兩種資料不相加。"""

import argparse
from pathlib import Path
import sqlite3
import csv

from lab.review import review
from live.common import Problem
from reconcile.book import snapshot
from reconcile.report import build
from decimal import localcontext


def main():
    p = argparse.ArgumentParser(description="核對一份或兩份本機資料。電文 0 次。")
    p.add_argument("--data", type=Path, help="MDC 資料夾或一分 K CSV")
    p.add_argument("--product", choices=("TX", "MTX"))
    p.add_argument("--ledger", type=Path, help="QHOIF 批次目錄")
    args = p.parse_args()
    if not (args.data or args.ledger) or bool(args.data) != bool(args.product):
        p.error("請提供 --data 和 --product，或 --ledger。")
    try:
        if args.data:
            print(review(args.data, args.product))
        if args.ledger:
            with snapshot(args.ledger) as book, localcontext() as ctx:
                ctx.prec = 64
                _, status, dates = build(book)
                print("SOR QHOIF", status, "| 日期待核對" if dates else "")
                print("區間數", len(book.done), "明示空表", sum(s == "ZERO_ROWS" for _,s,_ in book.done))
                if status != "ARITHMETIC_OK":
                    return 3
        return 0
    except Problem as exc:
        print(exc)
    except (ValueError, OSError, sqlite3.Error, csv.Error) as exc:
        print(f"未完成（{type(exc).__name__}），確認資料檔與本機設定。")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
