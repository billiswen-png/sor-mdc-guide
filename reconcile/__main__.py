"""python -m reconcile plan / download / report / compare / inspect / preflight / audit"""

import argparse
from collections import Counter
from contextlib import ExitStack
import csv
from decimal import InvalidOperation
from pathlib import Path
import sqlite3
import subprocess
import sys

from live.common import Problem
from live.usage import record, summary, LIMIT
from .book import windows, snapshot
from .audit import add_commands, run_local
from .link import download
from .report import export, identify


def options(argv=None):
    cli = argparse.ArgumentParser(description="SOR QHOIF 分段下載與已實現損益核對。不傳送委託。")
    actions = cli.add_subparsers(dest="mode", required=True)
    for name in ("plan", "download", "report", "compare"):
        p = actions.add_parser(name, allow_abbrev=False)
        if name != "plan":
            p.add_argument("--out", required=True, type=Path, help="獨立私人目錄，須在教材之外")
        if name == "compare":
            p.add_argument("--other", required=True, type=Path, help="另一份同帳戶、同期間、不同切法的完整批次")
            continue
        if name == "report":
            p.add_argument("--statement", type=Path, help="同帳戶同期間的獨立彙總 CSV")
            continue
        p.add_argument("--start-date", required=True, help="YYYY-MM-DD，含當日")
        p.add_argument("--end-date", required=True, help="YYYY-MM-DD，含當日")
        p.add_argument("--days", type=int, default=7, help="每段 1 至 31 天，預設 7 天")
        if name == "download":
            platform = p.add_mutually_exclusive_group(required=True)
            platform.add_argument("--sdk", type=Path, help="Windows PySor ZIP")
            platform.add_argument("--sor-sdk", type=Path, help="Mac Linux SOR 元件目錄或 ZIP")
            p.add_argument("--context", help="本機 Docker context")
            p.add_argument("--resume", action="store_true", help="核對帳戶後只補未完成段落")
    add_commands(actions)
    args = cli.parse_args(argv)
    if args.mode == "download" and args.sdk and args.context:
        cli.error("Windows 不使用 Docker context。")
    return args


def run(args):
    if args.mode in {"inspect", "preflight", "audit"}:
        return run_local(args)
    if args.mode == "compare":
        if args.out.expanduser().resolve() == args.other.expanduser().resolve():
            raise Problem("請提供兩份不同的批次。")
        with ExitStack() as stack:
            a, b = [stack.enter_context(snapshot(path)) for path in (args.out, args.other)]
            if (a.remaining or b.remaining or a.owner != b.owner or
                    a.plan[0][0] != b.plan[0][0] or a.plan[-1][-1] != b.plan[-1][-1]):
                raise Problem("帳戶、期間或完成狀態不同，拒絕比較。")
            x, y = [Counter(identify(row) for _, _, rows in book.done for row in rows)
                    for book in (a, b)]
            if not x and not y:
                print("NO_RECORDS | 兩邊都未取得明細。")
                return 3
            print("SNAPSHOTS_MATCH" if x == y else "SNAPSHOTS_DIFFER",
                  "| 僅第一份", (x-y).total(), "列，僅第二份", (y-x).total(), "列。未合併。")
            return 0 if x == y else 3
    if args.mode == "report":
        with snapshot(args.out) as book:
            return export(book, args.statement.expanduser() if args.statement else None)
    plan = windows(args.start_date, args.end_date, args.days)
    if args.mode == "plan":
        day, used = record(0)
        print("PLAN | 本次不登入。", summary(day, used))
        for i, (a, b) in enumerate(plan, 1):
            print(i, a, "→", b)
        print(f"新批次預留 {1+len(plan)} 次，含一次登入。分段含首尾，間隔至少 5 秒。")
        if used + len(plan) + 1 > LIMIT:
            raise Problem("本機額度不足，請勿執行新批次。")
        return 0
    with snapshot(args.out, plan) as book:
        download(book, args)
        return export(book)


def main():
    try:
        return run(options())
    except Problem as exc:
        print(exc)
    except (EOFError, KeyboardInterrupt):
        print("操作中止，已完成的分段保留。")
        return 130
    except (OSError, TypeError, KeyError, ValueError, InvalidOperation, sqlite3.Error,
            csv.Error, subprocess.TimeoutExpired) as exc:
        print(f"批次未完成（{type(exc).__name__}）。請核對離線檔案、格式、SDK 或資料夾是否正在使用。")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
