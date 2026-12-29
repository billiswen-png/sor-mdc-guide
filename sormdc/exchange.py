"""Compare the 300 local TXF minutes with the same day's TAIFEX TX trades."""

from contextlib import closing
import csv
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory

from .channel import Error
from .models import TZ
from .recheck import _source, _runtime, _seconds_digest
from . import taifex_feed as feed


FIELDS = ("open", "high", "low", "close", "volume")


@dataclass(frozen=True)
class CrosscheckResult:
    status: str
    matched: int
    available: int
    differences: tuple[tuple[str, str], ...]
    requests: int
    archive_sha256: str | None
    second_matches: tuple[str, ...] = ()


def _month(symbol, day):
    code = re.fullmatch(r"TXF\.([0-9]{2})(0[1-9]|1[0-2])", symbol)
    if not code:
        raise Error("僅接受具有實際月份的 TXF.YYMM 契約。")
    yy, mm = map(int, code.groups())
    year = day.year + (yy - day.year % 100) % 100
    if not 0 <= 12 * (year - day.year) + mm - day.month <= 12:
        raise Error("TXF 到期月份與交易日期不符。")
    return f"{year:04d}{mm:02d}"


def _provenance(path, saved):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        tables = {r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('postclose','postclose_seconds')")}
        if not tables:
            return {key: ("MDC_CLOSED", None) for key in saved}, {}
        details = db.execute("SELECT start, method, sdk_flags, tick_count FROM postclose LIMIT 301").fetchall()
        groups = (db.execute("SELECT start,buckets,sha256 FROM postclose_seconds LIMIT 3").fetchall()
                  if "postclose_seconds" in tables else None)
    if len(details) != len(saved) or {r[0] for r in details} != set(saved):
        raise Error("收盤覆核紀錄不完整。")
    result = {}
    for key, method, flags, count in details:
        rebuilt = method == "TICK_REBUILT"
        if (method not in ("SDK_CLOSED", "TICK_VERIFIED", "TICK_REBUILT")
                or flags not in ((33, 34) if rebuilt else (36, 37, 38, 39))
                or (rebuilt and key != max(saved)) or type(count) is not int
                or (count != 0 if method == "SDK_CLOSED" else not 1 <= count <= 30000)):
            raise Error("收盤來源、旗標或逐筆筆數不符。")
        result[key] = method, flags
    # The v2.6.0 store has minute evidence only. Never infer sub-minute
    # agreement from a flag or from the number of executions.
    required = {s: count for s, _, _, count in details if count}
    if groups is None:
        return result, {}
    if (len(groups) > 2 or len(groups) != len(required) or {r[0] for r in groups} != set(required)
            or any(type(n) is not int or not 1 <= n <= required[s]
                   or not isinstance(sig, str) or not re.fullmatch("[0-9a-f]{64}", sig)
                   for s, n, sig in groups)):
        raise Error("MDC 逐秒同價量的覆核紀錄不完整。")
    return result, {s: (n, sig) for s, n, sig in groups}


def _normalize(saved, begin, end):
    if len(saved) != 300 or set(saved) != set(range(begin, end, 60)):
        raise Error("需有指定日期全部 300 個分鐘，請先完成 MDC 收盤覆核。")
    values = []
    for start in range(begin, end, 60):
        (o, h, l, c, v), state = saved[start]
        if (state != "CLOSED" or type(v) is not int or v <= 0
                or any(type(p) not in (int, float) or not math.isfinite(p)
                       or not 0 < p < 1e12 or int(p) != p for p in (o, h, l, c))
                or not l <= min(o, c) <= max(o, c) <= h):
            raise Error("MDC 尚有未確認分鐘或 TX 價量異常。")
        values.append((int(o), int(h), int(l), int(c), v))
    return values


def _compare(values, proofs, begin, candles, groups):
    fields = {k: 0 for k in FIELDS}
    report, issues = [], []
    for i, mdc in enumerate(values):
        key = begin + 60 * i
        stamp = datetime.fromtimestamp(key, TZ)
        method, flags = proofs[key]
        candle = candles.get(i)
        second_status = "NOT_CHECKED" if key not in groups else "MISSING_TX"
        if candle is None:
            tx, delta, count, result = (None,) * 5, None, None, "MISSING_TX"
        else:
            tx, count = candle.ohlcv(), candle.trades
            delta = mdc[4] - tx[4]
            failures = []
            for field, a, b in zip(FIELDS, mdc, tx):
                if a == b:
                    fields[field] += 1
                else:
                    failures.append(field)
            if key in groups:
                if _seconds_digest(candle.grouped) == groups[key]:
                    second_status = "MATCH"
                else:
                    second_status = "DIFFERENT"
                    failures.append("second_price_volume")
            result = "|".join(failures) or "MATCH"
        if result != "MATCH":
            issues.append((stamp.strftime("%H:%M"), result))
        report.append((stamp.isoformat(timespec="minutes"), method, flags, *mdc, *tx,
                       count, delta, second_status, result))
    return report, tuple(issues), fields


def _save(out, day, month, evidence, data, report, summary):
    columns = ("start", "mdc_method", "mdc_flags", *("mdc_" + x for x in FIELDS),
               *("taifex_" + x for x in FIELDS), "tx_rows", "volume_mdc_minus_tx",
               "second_price_volume", "result")
    out.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as staging:
        tmp = Path(staging)
        raw = tmp / (feed.name(day) + ".zip")
        raw.write_bytes(data.content)
        for filename in ("minutes.csv", "differences.csv"):
            with (tmp / filename).open("x", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(columns)
                writer.writerows(row for row in report if filename == "minutes.csv" or row[-1] != "MATCH")
        hashes = {}
        for p in tmp.iterdir():
            with p.open("rb") as f:
                hashes[p.name] = hashlib.file_digest(f, "sha256").hexdigest()
        if hashes[raw.name] != data.sha256:
            raise Error("寫入的期交所檔案與原檔不符。")
        summary.update(day=day.isoformat(), month=month, product="TX", timezone="Asia/Taipei",
                       session="[08:45,13:45)", mdc_sha256=evidence, files=hashes,
                       last_modified=data.modified, volume="B+S / 2")
        (tmp / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
        # Claim an unused destination, then publish the manifest last.
        out.mkdir(mode=0o700)
        for p in sorted(tmp.iterdir(), key=lambda item: item.name == "summary.json"):
            p.chmod(0o600)
            p.rename(out / p.name)


def crosscheck_day(source, out, *, day, archive=None, wait_minutes=0, on_status=None):
    """比對 MDC 與期交所逐筆。只讀本機資料和公開 ZIP，不載入 SDK 或登入。"""
    folder, dest = Path(source).expanduser(), Path(out).expanduser()
    if dest.is_symlink() or dest.exists() or dest.resolve().is_relative_to(folder.resolve()):
        raise Error("請選擇原資料夾以外、尚不存在的輸出資料夾。")
    try:
        symbol, begin, end, saved, digest, fingerprint = _source(folder, day)
        contract = _month(symbol, day)
        values = _normalize(saved, begin, end)
        proofs, groups = _provenance(folder / "mdc.sqlite3", saved)
        focus = {(s - begin) // 60 for s in groups}
        data, candles, attempts = feed.acquire(day, contract, archive, wait_minutes, on_status, focus)
        if fingerprint() != digest:
            raise Error("MDC 原資料在核對期間變動，請停止寫入後重新核對。")
        if candles is None:
            return CrosscheckResult("PENDING", 0, 0, (), attempts, None)
        rows, issues, scores = _compare(values, proofs, begin, candles, groups)
        status = "INCOMPLETE" if len(candles) != 300 else ("DIFFERENT" if issues else "MATCH")
        matched = 300 - len(issues)
        seconds = tuple(r[0][11:16] for r in rows if r[-2] == "MATCH")
        result = CrosscheckResult(status, matched, len(candles), issues, attempts, data.sha256, seconds)
        summary = dict(status=status, matched=matched, available=len(candles), expected=300,
                       field_matches=scores, acquisition="TAIFEX_HTTPS" if archive is None else "LOCAL_ZIP",
                       requests=attempts, broker_requests=0, taifex_sha256=result.archive_sha256,
                       second_checks=len(groups), second_matches=seconds,
                       reconstructed=[row[0][11:16] for row in rows if row[1] == "TICK_REBUILT"])
        _save(dest, day, contract, digest, data, rows, summary)
        return result
    except (OSError, sqlite3.Error, _runtime().Problem):
        raise Error("無法讀取完整分鐘、原始 ZIP 或寫入新資料夾。") from None
