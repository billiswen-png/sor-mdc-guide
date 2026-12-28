"""python -m reference [查詢詞] [--api MDC|SOR] [--kind task] [--level used]。"""

import argparse
import sys

from .catalog import ENTRIES, KINDS, LEVELS, find, summary


def main(argv=None):
    p = argparse.ArgumentParser(description="SOR / MDC 技術索引，完全離線。名稱完全相符時優先精確比對。")
    p.add_argument("query", nargs="?", default="", help="名稱、欄位、代碼或中文用途，空白分隔多個關鍵字")
    p.add_argument("--api", choices=("SOR", "MDC"), type=str.upper)
    p.add_argument("--kind", choices=KINDS, help=" / ".join(f"{k} {v}" for k, v in KINDS.items()))
    p.add_argument("--level", choices=LEVELS, help=" / ".join(f"{k} {v}" for k, v in LEVELS.items()))
    p.add_argument("--list", action="store_true", help="每筆只列名稱與分類")
    args = p.parse_args(argv)
    print("OFFLINE | 只查文件，電文 0 次，沒有送單功能。")
    if not any(vars(args).values()):
        print(*summary(), sep="\n")
        print(f"共 {len(ENTRIES)} 筆索引。範例　python -m reference QINV　或　python -m reference --kind task --list")
        return 0
    items = find(args.query, args.api, args.kind, args.level)
    if not items:
        print("無符合項目。請檢查大小寫以外的拼字、介面版本或篩選項。")
        return 1
    for entry in items:
        print(f"{entry.api}　{entry.name}　{KINDS[entry.kind]}　{LEVELS[entry.level]}")
        if not args.list:
            a, b = entry.labels
            print(f"  {a}　{entry.args}\n  {b}　{entry.result}\n  {entry.note}")
            print(f"  依據　{entry.source}　·　handbook/{entry.page}.html\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
