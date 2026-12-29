"""Cross-check one TX night in local calendar time. Never fill a silent minute."""

from contextlib import closing
import csv
from dataclasses import dataclass
from datetime import date, datetime
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time

from . import taifex_feed as feed
from .channel import Error
from .exchange import FIELDS, _month
from .models import TZ
from .nightdata import dates, digest, plan, read, source, write, SLOTS, WIDTH
from .recheck import _runtime, _seconds_digest


@dataclass(frozen=True)
class NightResult:
    status: str
    matched: int
    empty: int
    differences: int
    overlaps: int
    requests: int


def _minute_rows(rows, opening, end, extended):
    result = {}
    previous = -1
    for row in rows:
        if len(row) != 8 or type(row[-1]) is not int or not row[-1] & 32:
            raise Error("夜盤分 K 格式或來源錯誤。")
        # The midnight UTC+8 end label belongs to the previous 23:59 slot.
        bar = _runtime().decode(row, opening, None, int(time.time()))
        if bar is None or extended and bar.start == end:
            continue
        i = (bar.start - opening) // 60
        if (not 0 <= i < SLOTS or i <= previous
                or any(int(p) != p for p in bar.ohlcv()[:4])):
            raise Error("夜盤分 K 亂序、重複、超出時段或價格不符。")
        result[i] = tuple(map(int, bar.ohlcv())), row[-1]
        previous = i
    return result


def _stamp(row):
    if len(row) != 5:
        raise Error("夜盤逐筆格式不符。")
    day, clock, price, size, flag = row
    if (type(day) is not int or type(clock) is not int or not 0 <= clock < 240000000
            or type(price) not in (int, float) or not 0 < price < 1e12 or int(price) != price
            or type(size) is not int or not 0 < size < 2**63
            or type(flag) is not int or flag not in (36, 37, 38, 39)):
        raise Error("夜盤逐筆日期、價格、數量或旗標無法確認。")
    try:
        t = datetime(day // 10000, day // 100 % 100, day % 100, clock // 10000000,
                     clock // 100000 % 100, clock // 1000 % 100, tzinfo=TZ)
    except (ValueError, OverflowError):
        raise Error("逐筆時間無效。") from None
    return int(t.timestamp()) * 1000 + clock % 1000


def _merge(rows, start, opening, previous, values):
    """Verify the shared strip, including multiplicity, before discarding overlap."""
    left = start * 1000
    right = (start + WIDTH) * 1000
    leading, trailing = [], []
    last = left - 5000
    if not 0 < len(rows) <= 30000:
        raise Error("夜盤逐筆批次大小不符。")
    for row in rows:
        stamp = _stamp(row)
        if not last <= stamp <= right + 5001:
            raise Error("逐筆成交亂序或超過指定查詢範圍。")
        last = stamp
        # The SDK request begins at -5000 ms and sends the upper bound
        # as +5001 ms. Both exact five-second edges belong to both replies.
        # Only the comparison strip is closed. Trade ownership is [left, right).
        if left - 5000 <= stamp <= left + 5000:
            leading.append(row)
        if right - 5000 <= stamp <= right + 5000:
            trailing.append(row)
        if not left <= stamp < right:
            continue
        i = (stamp // 1000 - opening) // 60
        price, size = int(row[2]), row[3]
        if i not in values:
            values[i] = feed.Candle(price, price, price, price, size, grouped={})
        else:
            values[i].update(price, size)
        grouped = values[i].grouped
        key = stamp // 1000 % 60, price
        grouped[key] = grouped.get(key, 0) + size
    if previous is not None and leading != previous:
        raise Error("相鄰逐筆查詢的交疊內容不同，無法安全合併。")
    return trailing, len(leading) if previous is not None else 0


def _history(folder, manifest, begin, end):
    files = manifest["files"]
    if set(files) != {name for _, _, name in plan(begin)}:
        raise Error("缺少夜盤分鐘或逐筆檔案。")
    tick, previous, overlaps = {}, None, 0
    for kind, start, name in plan(begin):
        if not isinstance(files[name], str):
            raise Error("檔案摘要無效。")
        symbol, operation, stamp, rows = read(folder / name, files[name])
        if (symbol, operation, stamp) != (manifest["symbol"], kind, start):
            raise Error("逐筆或分鐘來源不符。")
        if kind == "night":
            bars = _minute_rows(rows, begin, end, False)
        elif kind == "night_plus":
            other = _minute_rows(rows, begin, end, True)
        else:
            previous, shared = _merge(rows, start, begin, previous, tick)
            overlaps += shared
    if not bars or not other or not tick:
        raise Error("夜盤原始資料不足。")
    return bars, other, tick, overlaps


def _trace(db, request, start):
    # Wall-clock reception and exchange time are separate columns. A quote
    # whose cumulative increase spans multiple prints is never split by price.
    dt = datetime.fromtimestamp(start, TZ)
    label = datetime.fromtimestamp(start + 60, TZ)
    date_key, clock = int(dt.strftime("%Y%m%d")), int(dt.strftime("%H%M")) * 100000
    first = db.execute("""SELECT flags,v FROM candle_tape
                          WHERE request_id=? AND label_date=? AND label_time=?
                          ORDER BY seq LIMIT 1""", (request, int(label.strftime("%Y%m%d")),
                                                  int(label.strftime("%H%M")) * 100000)).fetchone()
    stats = db.execute("""SELECT COUNT(*), SUM(decision='DUPLICATE'), SUM(decision='JUMP'),
                          SUM(CASE WHEN decision IN ('ACCEPT','JUMP') THEN advance ELSE 0 END),
                          SUM(CASE WHEN decision IN ('ACCEPT','JUMP') THEN size ELSE 0 END)
                          FROM feed_tape WHERE request_id=? AND trade_date=?
                          AND trade_clock>=? AND trade_clock<?""", (request, date_key, clock, clock + 60000))
    return (*(first or (None, None)), *stats.fetchone())


def _observations(folder, begin):
    db_path = (folder / "mdc.sqlite3").resolve()
    with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        joins = list(db.execute("SELECT request_id,start,o,h,l,c,v,flags FROM join_bars ORDER BY request_id,start"))
        traces = {(r, s): _trace(db, r, s) for r, s, *_ in joins}
        observations = {}
        for s, *values, state in db.execute("SELECT * FROM minutes ORDER BY start"):
            if not begin <= s < begin + SLOTS * 60 or s % 60:
                raise Error("觀察資料含其他時段。")
            observations[(s - begin) // 60] = tuple(values), state
        counts = dict(db.execute("SELECT decision,count(*) FROM feed_tape GROUP BY decision"))
        requests = list(db.execute("SELECT id,result FROM requests WHERE mode='night-follow' ORDER BY id"))
        return observations, joins, traces, counts, requests


def _compare(bars, other, tick, tx, observed, begin):
    scores = dict.fromkeys(FIELDS, 0)
    records, mismatches, capture_alerts = [], [], []
    empty = matched = 0
    for i in range(SLOTS):
        stamp = datetime.fromtimestamp(begin + i * 60, TZ).isoformat(timespec="minutes")
        a, b, raw, exchange = bars.get(i), other.get(i), tick.get(i), tx.get(i)
        values, flags = a or ((None,) * 5, None)
        prints = raw.ohlcv() if raw else (None,) * 5
        official = exchange.ohlcv() if exchange else (None,) * 5
        issues = []
        if a != b:
            issues.append("MDC_RECHECK")
        if not raw and not exchange and not a and not b:
            result = "NO_PRINTS"
            empty += 1
        else:
            if not a:
                issues.append("MISSING_BAR")
            if not raw:
                issues.append("MISSING_PRINTS")
            if not exchange:
                issues.append("MISSING_TX")
            if raw and exchange:
                if _seconds_digest(raw.grouped) != _seconds_digest(exchange.grouped):
                    issues.append("SECOND_VOLUME")
                for j, field in enumerate(FIELDS):
                    if values[j] == prints[j] == official[j]:
                        scores[field] += 1
                    else:
                        issues.append(field)
            if a and not flags & 4 and (i != SLOTS - 1 or flags not in (33, 34)):
                issues.append("OPEN")
            if issues:
                result = "|".join(issues)
            else:
                result = "MATCH" if flags & 4 else "TICK_REBUILT"
                matched += 1
        capture = observed.get(i)
        observation = "ABSENT"
        if capture:
            observation = "MATCH" if capture == (official, "CLOSED") else "REVIEW"
            if observation != "MATCH":
                capture_alerts.append(stamp)
        row = [stamp, flags, *values, *prints, *official, raw.trades if raw else None,
               exchange.trades if exchange else None, observation, result]
        records.append(row)
        if issues:
            mismatches.append(row)
    return records, mismatches, scores, matched, empty, capture_alerts


def _joins(joins, traces, begin, bars, tx):
    rows = []
    for request, start, *values, flags in joins:
        i = (start - begin) // 60
        if start % 60 or not 0 <= i < SLOTS:
            raise Error("接點分鐘超出範圍。")
        bar = bars.get(i)
        official = tx[i].ohlcv() if i in tx else None
        result = "UNCONFIRMED"
        if bar and official == bar[0]:
            result = "MATCH" if tuple(values) == official else "DIFFERENT"
        rows.append([request, datetime.fromtimestamp(start, TZ).isoformat(timespec="minutes"),
                     flags, *values, bar[0][4] if bar else None, official[4] if official else None,
                     values[4] - official[4] if official else None, *traces[request, start], result])
    return rows


def _export(dest, day, data, summary, rows, diffs, joins):
    columns = ["start", "mdc_flags"] + [s + "_" + f for s in ("mdc", "prints", "taifex")
                                          for f in FIELDS] + ["mdc_rows", "tx_rows", "observation", "result"]
    joined = ["request", "start", "flags", *FIELDS, "history_volume", "taifex_volume", "live_minus_tx",
              "first_flags", "first_volume", "callbacks", "duplicates", "jumps",
              "accepted_advance", "accepted_size", "result"]
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as work:
        folder = Path(work)
        archive = folder / (feed.name(day) + ".zip")
        archive.write_bytes(data.content)
        hashes = {archive.name: digest(archive)}
        if hashes[archive.name] != data.sha256:
            raise Error("期交所檔案保存不完整。")
        for name, header, content in (("minutes.csv", columns, rows),
                                      ("differences.csv", columns, diffs), ("joins.csv", joined, joins)):
            with (folder / name).open("x", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(header)
                writer.writerows(content)
            hashes[name] = digest(folder / name)
        write(folder / "summary.json", dict(summary, files=hashes))
        dest.mkdir(mode=0o700)
        for path in sorted(folder.iterdir(), key=lambda p: p.name == "summary.json"):
            path.chmod(0o600)
            path.rename(dest / path.name)


def crosscheck_night(observation, history, out, *, archive=None, wait_minutes=0, on_status=None):
    """Read local MDC replies and the exact TAIFEX night. No SDK session or login."""
    folder, cache, dest = (Path(p).expanduser() for p in (observation, history, out))
    if (cache.is_symlink() or dest.exists() or dest.is_symlink()
            or any(dest.resolve().is_relative_to(p.resolve()) for p in (folder, cache))):
        raise Error("請指定獨立的新輸出資料夾。")
    try:
        manifest_path = cache / "manifest.json"
        mid = digest(manifest_path)
        manifest = read(manifest_path, mid)
        evening = date.fromisoformat(manifest["evening"])
        day = date.fromisoformat(manifest["trading_day"])
        begin, end = dates(evening, day)
        symbol, before = source(folder, begin, end)
        if (manifest["closed"] is not True or manifest["symbol"] != symbol
                or manifest["source_sha256"] != before):
            raise Error("收盤回覆與原訂閱資料庫不符。")
        bars, other, tick, overlaps = _history(cache, manifest, begin, end)
        observed, joins, traces, counts, requests = _observations(folder, begin)
        data, tx, attempts = feed.acquire(day, _month(symbol, evening), archive,
                                          wait_minutes, on_status, range(SLOTS), evening=evening)
        if tx is None:
            return NightResult("PENDING", 0, 0, 0, overlaps, attempts)
        if (source(folder, begin, end) != (symbol, before) or digest(manifest_path) != mid
                or any(digest(cache / name) != h for name, h in manifest["files"].items())):
            raise Error("驗證期間原始資料有變動。")
        rows, diffs, scores, matched, empty, alerts = _compare(bars, other, tick, tx, observed, begin)
        audit = _joins(joins, traces, begin, bars, tx)
        status = "DIFFERENT" if diffs else "MATCH"
        summary = dict(status=status, evening=evening.isoformat(), trading_day=day.isoformat(),
                       slots=SLOTS, matched=matched, empty=empty, differences=len(diffs),
                       overlaps=overlaps, field_matches=scores, joins=len(joins),
                       join_differences=sum(row[-1] != "MATCH" for row in audit),
                       observation_alerts=alerts, callbacks=counts, sessions=requests,
                       observation_rows=len(observed), observations_missing=len(set(tx)-set(observed)),
                       reconstructed=[r[0] for r in rows if r[-1] == "TICK_REBUILT"],
                       broker_requests=0, requests=attempts, source_sha256=before,
                       history_sha256=mid, last_modified=data.modified, taifex_sha256=data.sha256)
        _export(dest, day, data, summary, rows, diffs, audit)
        return NightResult(status, matched, empty, len(diffs), overlaps, attempts)
    except (OSError, ValueError, KeyError, IndexError, TypeError, OverflowError,
            sqlite3.Error, _runtime().Problem):
        raise Error("夜盤來源、逐筆回覆或輸出異常，請核對日期及檔案。") from None
