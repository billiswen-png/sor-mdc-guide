"""登入 MDC、選擇實際契約、讀取快照和分鐘資料、接收成交更新。"""

import argparse
from datetime import datetime
from pathlib import Path

import sormdc


def choose(items):
    for i, c in enumerate(items, 1):
        print(f"{i:2}. {c.symbol}　最後交易日 {c.last_trading_day}")
    value = input("請核對月份，輸入要讀取的契約編號，直接按 Enter 取消 ").strip()
    if not value.isdecimal() or not 1 <= int(value) <= len(items):
        raise SystemExit("未選擇契約，已停止。")
    return items[int(value) - 1]


def on_tick(quote):
    if quote.state == "BASELINE":
        print("已收到初始化資料。")
    elif quote.state == "TRADE_UPDATE":
        # 僅在私人程式使用 quote.price、quote.volume 與 quote.total_volume。
        print("收到成交更新。")
    elif quote.state == "UNKNOWN":
        print("資料不足，暫不列為成交。")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", default="TXF", help="TAIFEX 商品根，預設 TXF")
    p.add_argument("--minutes", type=int, help="回看 1 至 1440 分鐘，預設 60")
    p.add_argument("--start", help="台北時間 YYYY-MM-DD HH:MM，含起點")
    p.add_argument("--end", help="台北時間 YYYY-MM-DD HH:MM，不含終點")
    p.add_argument("--seconds", type=int, default=15, help="即時訂閱 1 至 300 秒")
    p.add_argument("--csv", type=Path, help="新檔路徑，預設放在家目錄的 SOR-Classroom")
    p.add_argument("--history-only", action="store_true", help="只下載分 K，不取快照及訂閱")
    args = p.parse_args()
    if not 1 <= args.seconds <= 300 or (args.minutes is not None and not 1 <= args.minutes <= 1440):
        p.error("請確認訂閱秒數及回看分鐘數。")
    if bool(args.start) != bool(args.end) or (args.start and args.minutes is not None):
        p.error("指定區間請同時使用 --start 與 --end，並移除 --minutes。")
    output = args.csv or Path.home() / "SOR-Classroom" / datetime.now().strftime("bars-%Y%m%d-%H%M%S.csv")
    if output.expanduser().exists():
        p.error("CSV 已存在，請另選檔名。")
    with sormdc.Client() as api:
        api.login("mdc")
        contract = choose(api.mdc.contracts(args.root))
        if not args.history_only:
            quote = api.mdc.snapshot(contract)
            print("快照有成交價" if quote.price is not None else "快照缺少成交價")
        bars = api.mdc.kbars(contract, minutes=args.minutes, start=args.start, end=args.end, csv_path=output)
        if bars:
            gaps = sum((v.start - u.start).total_seconds() != 60 for u, v in zip(bars, bars[1:]))
            print(f"已儲存 {len(bars)} 根收盤一分 K，時間不連續處 {gaps}，檔名 {output.name}")
        else:
            print("未取得已收盤資料，沒有建立 CSV。請核對時段與權限。")
        if not args.history_only:
            result = api.mdc.subscribe(contract, on_tick, seconds=args.seconds)
            print(f"{result.status}　初始化 {result.baselines}　成交更新 {result.trades}　已解除訂閱")


if __name__ == "__main__":
    try:
        main()
    except sormdc.Error as exc:
        raise SystemExit(str(exc)) from None
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("已取消。") from None
    except OSError:
        raise SystemExit("無法建立 CSV，請核對目錄、權限與檔名。") from None
