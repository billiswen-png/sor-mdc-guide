"""SQLite 為主檔。CSV 與自含式 K 線圖都是可重新產生的檢視。"""

from contextlib import contextmanager
import csv
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import time

from .model import aggregate, iso, PERIODS


@contextmanager
def replace(path, encoding="utf-8"):
    with NamedTemporaryFile(mode="w", dir=path.parent, encoding=encoding, newline="",
                            delete=False) as stream:
        tmp = Path(stream.name)
        try:
            yield stream
            stream.close()
            os.replace(tmp, path)
        finally:
            stream.close()
            tmp.unlink(missing_ok=True)


def frame(rows, title, note):
    series = {}
    for period in PERIODS:
        series[str(period)] = [[iso(b.start), *b.ohlcv(), b.state, b.count]
                               for b in list(aggregate(rows, period))[-120:]]
    return {"title": title, "note": note, "series": series}


def html(symbol, demo, frames, watching=False):
    payload = {"symbol": symbol, "demo": demo, "frames": frames, "watching": watching,
               "generated": int(time.time()) if watching else 0}
    template = Path(__file__).with_name("viewer.html").read_text(encoding="utf-8")
    return template.replace("__BARS_DATA__", json.dumps(payload, ensure_ascii=False,
                            allow_nan=False, separators=(",", ":")).replace("<", r"\u003c"))


def chart(book, active=False, frames=None):
    if frames is None:
        note = ("每次接收資料後更新圖檔，畫面會定時重讀。" if active else
                "這是已儲存的本機快照。最後一根未確認收盤時會標記待核對。")
        frames = [frame(book.rows(1815), "觀察中" if active else "已停止", note)]
    with replace(book.folder / "chart.html") as f:
        f.write(html(book.symbol, book.source == "demo", frames, active))


def export(book, frames=None):
    rows = book.rows()
    if not rows:
        print("沒有可匯出的分 K，請查詢 requests 表或核對權限。")
        return
    chart(book, frames=frames)
    for period in PERIODS:
        with replace(book.folder / f"bars-{period}m.csv", "utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["source", "exchange", "symbol", "period_min", "start", "end",
                             "open", "high", "low", "close", "volume", "state", "minutes"])
            for bar in aggregate(rows, period):
                writer.writerow([book.source, "TAIFEX", book.symbol, period, iso(bar.start),
                                 iso(bar.start + period * 60), *bar.ohlcv(), bar.state, bar.count])
    print(f"已匯出 {len(rows)} 根 1 分 K、5 分與 15 分檢視。請開啟 chart.html。")
    print("本機資料夾", book.folder)
