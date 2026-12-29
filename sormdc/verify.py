"""檢查唯讀 API。預設只試載，正式連線須明確指定服務及選取條件。"""

import argparse
import csv
from datetime import datetime, timedelta
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from . import Client, Error, __version__
from .client import _window
from .models import TZ

if (Path(__file__).parent / "_runtime/live/usage.py").is_file():
    from ._runtime.live.common import Problem
    from ._runtime.live.usage import LIMIT, record
else:
    from live.common import Problem
    from live.usage import LIMIT, record

COST = {"sor": 3, "mdc": 5}


def mdc_diagnostic(exc):
    """Only expose known SDK stages. Never print user input or raw SDK text."""
    if not isinstance(exc, Error):
        return None
    message = str(exc)
    if message.startswith("MDC CONNECT_FAILED |"):
        return "MDC state=2 | 交握完成前連線失敗，請核對網路與端點。"
    if message.startswith("MDC CLOSE_UNCONFIRMED |"):
        return "MDC CLOSE_UNCONFIRMED | 未確認資源釋放及程序退出，請先離線試載。"
    for state, label in ((0, "未確認連線進度"), (1, "連線中"), (3, "交握完成"),
                         (4, "登入中"), (5, "已登入"), (6, "下載資源中"), (7, "負載平衡中")):
        if message.startswith(f"MDC READY_TIMEOUT state={state} |"):
            return f"MDC READY_TIMEOUT | {label}，35 秒內未就緒，未重送登入。"
    for state, label in ((2, "連線或交握失敗"), (30, "登入失敗"), (31, "資源下載失敗"),
                         (32, "連線已關閉"), (33, "伺服器要求離線")):
        if message.startswith(f"MDC 連線中止，state={state}，"):
            return f"MDC state={state} | {label}，已停止。"
    if message.startswith("MDC STREAM_LOST |"):
        return "MDC STREAM_LOST | 訂閱中斷，已停止。請核對前一段及剩餘額度。"
    return None


def check_equity(api):
    """前提為 SOR 已登入。只查同一個帳戶，不輸出帳戶標籤或任何金額。"""
    account = api.sor.first_dual
    if account is None:
        print("SOR SKIP | 無法確認首個國內戶具備同戶國外資格，未查帳務。")
        return False
    print("SOR SAME_ACCOUNT | 首個國內戶通過同戶檢查。")
    local = api.sor.equity(account)
    if not (local.task == "QBal" and local.status == "PARSED" and len(local.rows) == 1
            and local.rows[0].get("MCODE") == "NTX" and local.rows[0].get("BALN")):
        print("QBal INCOMPLETE | 無法核對國內權益，停止後續帳務查詢。")
        return False
    print("QBal PARSED | 國內權益欄位已核對。")
    foreign = api.sor.equity(account, currency="USD")
    if not (foreign.task == "QBalF" and foreign.status == "PARSED" and foreign.rows
            and all(r.get("CURRENCY") == "USD" and r.get("DBALN") and r.get("DBALNE")
                    for r in foreign.rows)):
        print("QBalF INCOMPLETE | 無法核對美元權益，請確認權限與幣別。")
        return False
    print("QBalF PARSED | 國外美元權益欄位已核對。")
    return True


def nearest(contracts, now):
    """只選仍在最後交易日前且到期日唯一的 TXF，避開到期日換月歧義。"""
    day = int(now.strftime("%Y%m%d"))
    choices = [c for c in contracts if c.root == "TXF" and c.last_trading_day >= day]
    if not choices:
        return None
    date = min(c.last_trading_day for c in choices)
    front = [c for c in choices if c.last_trading_day == date]
    return front[0] if date > day and len(front) == 1 else None


def csv_matches(path, bars):
    """依序讀回每列，包含時間邊界、OHLCV 和收盤狀態。"""
    if not bars:
        return False
    with path.open("r", encoding="utf-8-sig", newline="") as src:
        rows = csv.reader(src)
        if next(rows, None) != "source exchange symbol period_min start end open high low close volume state minutes".split():
            return False
        for b in bars:
            expected = ["mdc", "TAIFEX", b.symbol, "1", b.start.isoformat(timespec="minutes"),
                        (b.start + timedelta(minutes=1)).isoformat(timespec="minutes"),
                        str(b.open), str(b.high), str(b.low), str(b.close), str(b.volume), "CLOSED", "1"]
            if next(rows, None) != expected:
                return False
        return next(rows, None) is None


def recent(tick, now):
    """使用台北日曆時間，避免把陳舊回呼視為即時成交。"""
    if (type(tick.date) is not int or type(tick.time) is not int
            or not 0 <= tick.time < 240000000 or not 19000101 <= tick.date <= 29991231
            or tick.price is None or not math.isfinite(tick.price) or tick.price <= 0):
        return False
    try:
        # 固定欄寬，避免可變長度的時間解析把無效的秒數誤讀為小數秒。
        clock, ms = divmod(tick.time, 1000)
        stamp = datetime(tick.date // 10000, tick.date // 100 % 100, tick.date % 100,
                         clock // 10000, clock // 100 % 100, clock % 100, ms * 1000, tzinfo=TZ)
    except ValueError:
        return False
    return -2 <= (now - stamp).total_seconds() <= 30


def check_market(api, *, minutes=None, seconds=30, csv_path=None, start=None, end=None):
    """前提為 MDC 已登入。快照、歷史與訂閱共用同一個主檔物件。"""
    left, right = _window(minutes, start, end)
    expected = (right - left) // 60
    contracts = api.mdc.contracts("TXF")
    contract = nearest(contracts, datetime.now(TZ))
    if contract is None:
        print("MDC SKIP | 主檔未能唯一選取近月，或今天是最後交易日。")
        return False
    print("MDC CONTRACT | 已選定 TXF 近月。")
    quote = api.mdc.snapshot(contract)
    snapshot = (quote.symbol == contract.symbol and quote.state == "SNAPSHOT"
                and quote.price is not None and math.isfinite(quote.price) and quote.price > 0)
    print("SNAPSHOT OK" if snapshot else "SNAPSHOT INCOMPLETE")
    with TemporaryDirectory() as folder:
        path = Path(folder) / "minutes.csv" if csv_path is None else csv_path
        bars = api.mdc.kbars(contract, start=datetime.fromtimestamp(left, TZ).strftime("%Y-%m-%d %H:%M"),
                             end=datetime.fromtimestamp(right, TZ).strftime("%Y-%m-%d %H:%M"), csv_path=path)
        matches = csv_matches(path, bars)
        gaps = sum(b.start - a.start != timedelta(minutes=1) for a, b in zip(bars, bars[1:]))
        complete = (matches and not gaps and len(bars) == expected and
                    all(b.symbol == contract.symbol and b.start.timestamp() == left + i * 60
                        for i, b in enumerate(bars)))
        print(f"KBARS {len(bars)}/{expected} | 不連續 {gaps} | CSV", "MATCH" if matches else "INCOMPLETE")
    fresh = 0

    def receive(tick):
        nonlocal fresh
        if tick.state == "TRADE_UPDATE" and tick.symbol == contract.symbol and recent(tick, datetime.now(TZ)):
            fresh += 1

    result = api.mdc.subscribe(contract, receive, seconds=seconds)
    stream = result.status == "COMPLETE" and 0 < fresh <= result.trades
    print(f"BASELINE {result.baselines} | TRADE_UPDATE {result.trades} | 近期更新 {fresh}")
    print("STREAM OK | 已解訂閱" if stream else "STREAM INCOMPLETE | 已解訂閱")
    return snapshot and complete and stream


def options(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--service", choices=("mdc", "sor", "both"), default="both")
    p.add_argument("--live", action="store_true", help="連正式服務，使用不回顯的終端機提示")
    p.add_argument("--repeat", type=int, help="離線重複試載 SOR 1 至 20 次，不能搭配 --live")
    p.add_argument("--first-dual", action="store_true", help="只查首個國內帳戶，須同戶具備國外資格")
    p.add_argument("--nearest", action="store_true", help="同意按主檔選擇唯一 TXF 近月")
    p.add_argument("--minutes", type=int, help="回看 1 至 1440 分鐘，預設 60")
    p.add_argument("--start", help="已交易區間起點，台北時間 YYYY-MM-DD HH:MM，含")
    p.add_argument("--end", help="已交易區間終點，台北時間 YYYY-MM-DD HH:MM，不含")
    p.add_argument("--seconds", type=int, default=30, help="訂閱 1 至 300 秒")
    p.add_argument("--csv", type=Path, help="保留私人 CSV，限新檔。省略則核對後刪除")
    args = p.parse_args(argv)
    if args.repeat is not None and (args.live or args.service != "sor" or not 1 <= args.repeat <= 20):
        p.error("--repeat 只供 --service sor 離線試載，次數限 1 至 20。")
    args.services = ("mdc", "sor") if args.service == "both" else (args.service,)
    if not 1 <= args.seconds <= 300:
        p.error("請核對回看分鐘數與訂閱秒數。")
    if "mdc" not in args.services and any(v is not None for v in (args.minutes, args.start, args.end)):
        p.error("歷史區間僅適用 MDC。")
    try:
        _window(args.minutes, args.start, args.end)
    except Error as exc:
        p.error(str(exc))
    if args.live and "sor" in args.services and not args.first_dual:
        p.error("若同意只查首個國內戶及同戶美元權益，請加上 --first-dual。")
    if args.live and "mdc" in args.services and not args.nearest:
        p.error("若同意使用 TXF 唯一近月，請加上 --nearest。")
    if args.csv is not None:
        args.csv = args.csv.expanduser()
        if not args.live or "mdc" not in args.services or args.csv.exists() or args.csv.is_symlink():
            p.error("保留 CSV 需要啟用 MDC 連線並指定尚未使用的新檔名。")
    return args


def main(argv=None):
    opts = options(argv)
    needed = sum(COST[s] for s in opts.services) if opts.live else 0
    stage = "用量"
    try:
        day, used = record(0)
        print(f"sormdc {__version__} | {day} | 已計 {used}/{LIMIT} | 本次最多 {needed}")
        if used + needed > LIMIT:
            print("剩餘額度不足，未登入。")
            return 2
        for service in opts.services:
            stage = f"{service.upper()} 試載"
            for i in range(1, (opts.repeat or 1) + 1):
                with Client() as api:
                    api.probe(service)
                suffix = f" {i}/{opts.repeat}" if opts.repeat else ""
                print(stage, "OK" + suffix, flush=True)
        if not opts.live:
            print("離線檢查結束，未登入。")
            return 0
        passed = True
        for service in opts.services:
            stage = f"{service.upper()} 登入"
            with Client() as api:
                api.login(service)
                print(stage, "OK")
                if service == "mdc":
                    stage = "MDC 行情"
                    ok = check_market(api, minutes=opts.minutes, seconds=opts.seconds, csv_path=opts.csv,
                                      start=opts.start, end=opts.end)
                else:
                    stage = "SOR 權益"
                    ok = check_equity(api)
                passed = passed and ok
                stage = f"{service.upper()} 登出"
            print(stage, "OK")
        print("VERIFY OK" if passed else "VERIFY INCOMPLETE")
        return 0 if passed else 1
    except (Error, Problem, OSError, ValueError, csv.Error, EOFError, KeyboardInterrupt) as exc:
        reason = mdc_diagnostic(exc)
        if reason:
            print(reason, file=sys.stderr)
            return 2
        if isinstance(exc, Error) and str(exc).startswith("SOR EXIT_UNCONFIRMED |"):
            print("SOR EXIT_UNCONFIRMED | 物件已釋放，工作程序未確認正常退出。", file=sys.stderr)
            return 2
        if isinstance(exc, Error) and str(exc).startswith("SOR RELEASE_UNCONFIRMED |"):
            print("SOR RELEASE_UNCONFIRMED | SDK 已回報斷線，物件釋放未確認。", file=sys.stderr)
            return 2
        if isinstance(exc, Error) and str(exc).startswith("SOR DISCONNECT_UNCONFIRMED |"):
            print("SOR DISCONNECT_UNCONFIRMED | 未確認 SDK 正常斷線，請勿重送帳務。", file=sys.stderr)
            return 2
        print(f"{stage} 中止，未自動重試。請先核對環境、權限與用量。", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
