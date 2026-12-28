"""第 15 課。只讀合成案例，輸出可重現的資料品質與成本練習。"""

import argparse
from contextlib import closing
from pathlib import Path
import sqlite3

from tests.fixtures import demo
from bars.model import aggregate, iso
from bars.store import Book, DDL

# 各情境的毛額、費用、滑價是虛構練習數字，未從 K 線推算損益。
COSTS = (("原案", 220, 140, 120), ("調整", 180, 110, 90),
         ("原案加倍滑價", 220, 140, 240), ("調整加倍滑價", 180, 110, 180))


def net(gross, fees, slippage):
    return gross - fees - slippage


def review(omit=False):
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(DDL)
        book = Book(None, "demo", demo.SYMBOL, db)
        for _ in demo.simulate(book):
            pass
        rows = book.rows()
    if omit:
        rows = [bar for bar in rows if bar.start != demo.BEGIN + 180]
    # 只驗收 09:00 到 10:00，不把 10:00 仍在形成的棒納入已結束區間。
    end = demo.BEGIN + 3600
    eligible = [bar for bar in rows if demo.BEGIN <= bar.start < end]
    missing = sorted(set(range(demo.BEGIN, end, 60)) - {bar.start for bar in eligible})
    complete = {period: sum(bar.state == "CLOSED" for bar in aggregate(eligible, period))
                for period in (1, 5, 15)}
    return {
        "count": len(rows), "pending": sum(bar.state == "STALE" for bar in rows),
        "closed": complete, "missing": [iso(ts) for ts in missing],
        "coverage": "COMPLETE" if complete[1] == 60 and not missing else "PARTIAL",
    }


def report(omit=False):
    result = review(omit)
    n = result["closed"]
    lines = [
        "# 合成研究報告",
        "",
        "離線案例 SIM.01。沒有下單、行情連線或實際交易績效。",
        "",
        "## 資料覆蓋",
        "",
        f"- 台北時間 2026-01-05 09:00 至 10:00（不含終點）　{result['coverage']}",
        f"- 全部分鐘 {result['count']} 根，區間外待核對 {result['pending']} 根。",
        f"- 區間內已完成的一分 K {n[1]} 根、五分 K {n[5]} 根、十五分 K {n[15]} 根。",
        "- 指定時段缺少的分鐘　" + ("、".join(result["missing"]) or "無"),
        "",
        "## 成本試算",
        "",
        "下表使用獨立的虛構金額，單位為美元。未依上述行情回測。淨額只扣一次成本。",
        "",
        "| 情境 | 毛額 | 費用 | 滑價 | 淨額 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, gross, fee, slip in COSTS:
        lines.append(f"| {name} | {gross} | {fee} | {slip} | {net(gross, fee, slip)} |")
    lines += ["", "四個情境扣除成本後均為負。單憑原案和調整版的差異無法推論未來表現。"]
    return "\n".join(lines) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description="第 15 課合成資料報告，完全離線。")
    p.add_argument("--omit", action="store_true", help="在分析用的副本中略過 09:03")
    p.add_argument("--save", type=Path, help="另存新 Markdown 檔，不覆寫既有檔案")
    args = p.parse_args(argv)
    output = report(args.omit)
    if args.save:
        try:
            with args.save.expanduser().open("x", encoding="utf-8") as file:
                file.write(output)
        except OSError:
            p.error("無法新增報告，請選擇可寫入的目錄與未使用的檔名。")
    print(output, end="")
    return 0


if __name__ == "__main__":
    main()
