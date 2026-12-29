"""Compare local CSV views with the saved MDC minutes. No SDK or network access."""

import argparse
import csv
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sqlite3
from contextlib import closing

TZ = timezone(timedelta(hours=8))


def require(value):
    if not value:
        raise ValueError("資料與分鐘紀錄不一致。")


def compare(folder, symbol, minutes, period):
    """Rebuild expected values directly from the minute rows, independent of export()."""
    groups = {}
    width = period * 60
    for row in minutes:
        groups.setdefault(row[0] // width * width, []).append(row)
    with (folder / f"bars-{period}m.csv").open(encoding="utf-8-sig", newline="") as f:
        data = csv.DictReader(f)
        require(data.fieldnames == ["source", "exchange", "symbol", "period_min",
                                    "start", "end", "open", "high", "low", "close",
                                    "volume", "state", "minutes"])
        for start, block in groups.items():
            row = next(data, None)
            require(row is not None and None not in row and row["source"] == "mdc"
                    and row["exchange"] == "TAIFEX" and row["symbol"] == symbol
                    and int(row["period_min"]) == period and int(row["minutes"]) == len(block))
            for field, stamp in (("start", start), ("end", start + width)):
                require(row[field] == datetime.fromtimestamp(stamp, TZ).isoformat(timespec="minutes"))
            closed = len(block) == period
            require(row["state"] == ("CLOSED" if closed else "PARTIAL"))
            require(float(row["open"]) == block[0][1] and float(row["close"]) == block[-1][4]
                    and float(row["high"]) == max(b[2] for b in block)
                    and float(row["low"]) == min(b[3] for b in block)
                    and int(row["volume"]) == sum(b[5] for b in block))
        require(next(data, None) is None)
    return len(groups)


def audit(folder):
    path = folder / "mdc.sqlite3"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        require(db.execute("PRAGMA quick_check").fetchall() == [("ok",)])
        series = db.execute("SELECT source,symbol,layout FROM series").fetchall()
        require(len(series) == 1 and series[0][0] == "mdc"
                and series[0][2] == "TAIFEX/local/international/1m")
        minutes = db.execute("SELECT start,o,h,l,c,v,state FROM minutes ORDER BY start").fetchall()
        require(minutes and all(s % 60 == 0 and state == "CLOSED"
                                for s, *_, state in minutes))
        require(len({r[0] for r in minutes}) == len(minutes))
        repeats, mismatches = db.execute("""
            SELECT count(*),count(*) FILTER (WHERE m.start IS NULL
              OR e.o IS NOT m.o OR e.h IS NOT m.h OR e.l IS NOT m.l
              OR e.c IS NOT m.c OR e.v IS NOT m.v)
              FROM events e LEFT JOIN minutes m ON e.start=m.start
             WHERE e.result='REPEAT'""").fetchone()
        require(not mismatches)
        counts = [compare(folder, series[0][1], minutes, p) for p in (1, 5, 15)]
    return counts, repeats


def coverage(folder, day):
    """Report each missing or disputed minute without displaying prices or quantities."""
    start = int(datetime(day.year, day.month, day.day, 8, 45, tzinfo=TZ).timestamp())
    end = start + 300 * 60
    path = folder / "mdc.sqlite3"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        saved = {key: (state, values) for key, state, *values in db.execute(
            "SELECT start,state,o,h,l,c,v FROM minutes WHERE start>=? AND start<?", (start, end))}
        require(all(key % 60 == 0 for key in saved))
        columns = ("OPEN", "HIGH", "LOW", "CLOSE", "VOLUME")
        problems = {}
        for key in range(start, end, 60):
            state, values = saved.get(key, ("ABSENT", []))
            if state == "CLOSED":
                continue
            tag = "ABSENT" if key not in saved else "UNCONFIRMED"
            if state == "CONFLICT":
                changes = set()
                for row in db.execute("SELECT o,h,l,c,v FROM events WHERE start=? AND result='CONFLICT'",
                                      (key,)):
                    changes.update(name for name, a, b in zip(columns, values, row) if a != b)
                tag = "CONFLICT " + ",".join(sorted(changes) or ["UNKNOWN"])
            problems[datetime.fromtimestamp(key, TZ).strftime("%H:%M")] = tag
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description="離線核對日盤資料夾中的已收盤分鐘與三份 CSV。")
    parser.add_argument("--out", type=Path, required=True, help="與 sormdc bars export 相同")
    parser.add_argument("--date", type=date.fromisoformat, help="另核對指定日 08:45 至 13:45，格式 YYYY-MM-DD")
    args = parser.parse_args(argv)
    try:
        if args.date:
            problems = coverage(args.out.expanduser(), args.date)
            print(f"DAY {args.date} | CLOSED {300-len(problems)}/300")
            for label, reason in problems.items():
                print(label, reason)
            if problems:
                return 1
        counts, repeats = audit(args.out.expanduser())
    except (sqlite3.Error, csv.Error, OSError, KeyError, ValueError, TypeError, OverflowError):
        print("核對未通過。請先停止寫入，檢查分鐘狀態、重複列及匯出檔案。")
        return 1
    print(f"CSV OK | 1m {counts[0]} | 5m {counts[1]} | 15m {counts[2]} | REPEATS {repeats}")
    print("核對範圍為本機已保存的分鐘與匯出檔。交易時段是否完整請另看日盤結果。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
