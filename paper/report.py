"""完全本機的 HTML、CSV 和 JSON。公開範例只從記憶體中的合成棒產生。"""

import csv
from datetime import datetime
from html import escape
import json
from pathlib import Path
from string import Template

from bars.model import TZ
from .data import example
from .engine import Model, Portfolio
from .stream import simulate

REASONS = {"STOP_LOSS": "停損", "TAKE_PROFIT": "停利", "TRAIL": "移動停損",
           "DAILY_LOSS": "日損出場", "STRATEGY": "策略"}


TABLES = {
    "signals": "bar eligible close position target result",
    "fills": "signal minute event side action reference price slippage fee tax volume_before volume_now contracts reason",
    "trades": "entry exit position entry_price exit_price gross fees tax net reason",
    "equity": "minute event mark position floating equity drawdown drawdown_pct",
}
MODES = {"backtest": "歷史回測", "replay": "離線事件重播", "live": "即時行情模擬"}
METHODS = {
    "backtest": "收盤後判斷，以下一分鐘的開盤價加計不利滑價。",
    "replay": "從歷史棒人工安排更新，使用下一分鐘的模擬末價加計滑價，無法還原逐筆成交。",
    "live": "只採次分後續批次中累計量增加的即時更新，模擬成交價另計不利滑價。",
}
STATUS = {"COMPLETE": "已跑完所選區間", "OBSERVED": "已結束觀察，僅涵蓋收到的事件",
          "WARMUP": "收盤樣本不足，無法判讀績效", "PARTIAL": "資料不完整，僅供查錯"}


def fmt(value, unit=""):
    if value is None:
        return "—"
    return f"{value:,}{unit}"


def rules_text(r):
    fields = [("停損", r.stop_loss, "點"), ("停利", r.take_profit, "點"),
              ("移動停損", r.trailing_stop, "點"), ("每筆預算", r.risk_pct, "%"),
              ("最多", r.max_contracts, "口"), ("每口保證金假設", r.margin, "元"),
              ("單日虧損門檻", r.daily_loss, "元")]
    return "　·　".join(f"{k} {fmt(v, unit)}" for k, v, unit in fields if v is not None)


def chart(p):
    if not p.equity:
        return "<p>本次尚無可估值的事件。</p>"
    values = [p.model.capital] + [e["equity"] for e in p.equity]
    dd = [0] + [e["drawdown"] for e in p.equity]
    low, high = min(values), max(values)
    scale, fall = max(1, high - low), max(1, max(dd))

    def points(series, y):
        return " ".join(f"{i * 1000 / (len(series) - 1):.2f},{y(v):.2f}" for i, v in enumerate(series))

    line = points(values, lambda x: 15 + (high - x) / scale * 170)
    dips = points(dd, lambda x: 225 + 65 * x / fall)
    return f"""<div class="range"><span>最高 {high:,}</span><span>最低 {low:,}</span></div>
    <svg role="img" aria-label="依估值事件排列的權益與回撤" viewBox="0 0 1000 304" preserveAspectRatio="none">
    <defs><linearGradient id="wash" x2="0" y2="1"><stop stop-color="#70e1c4" stop-opacity=".33"/>
    <stop offset="1" stop-color="#70e1c4" stop-opacity=".02"/></linearGradient></defs>
    <path d="M0 15H1000 M0 100H1000 M0 185H1000 M0 225H1000" stroke="#38516a" stroke-dasharray="6 6"/>
    <polygon fill="url(#wash)" points="0,198 {line} 1000,198"/>
    <polyline stroke="#70e1c4" points="{line}"/>
    <polygon fill="#f3b274" opacity=".25" points="0,225 {dips} 1000,225"/>
    <polyline stroke="#f3b274" points="{dips}"/></svg>
    <div class="range"><span>起始 {values[0]:,}</span><span>期末 {values[-1]:,}</span></div>"""


def render(p, partial=False, public=False):
    s = p.summary(partial)
    config = p.model
    info = [
        ("初始本金", fmt(s["capital"])), ("平倉價差損益", fmt(s["gross"])),
        ("未平倉價差損益", fmt(s["floating"])), ("手續費合計", fmt(-s["fees"])),
        ("估計交易稅", fmt(-s["taxes"])), ("期末權益", fmt(s["equity"])),
        ("滑價影響（已計入）", fmt(-s["slippage_cost"])),
    ]
    stats = [
        ("已平倉淨損益", fmt(s["realized_net"])), ("平倉筆數", fmt(s["trades"])),
        ("勝率", fmt(s["win_rate_pct"], "%")), ("獲利因子", fmt(s["profit_factor"])),
        ("收盤棒／暖機前置棒", f'{p.seen} / {p.warm}'), ("排除尾棒", str(p.skipped)),
        ("策略判斷／成交腿", f'{s["signals"]} / {s["fills"]}'),
        ("過期／待成交", f'{s["expired"]} / {int(s["pending"])}'),
    ]
    rule = "只做多" if config.long_only else "多空"
    method = METHODS[p.mode]
    if "rules" in s:
        rule += "，" + rules_text(p.rules)
        method += " 風控版依已生效的保護線優先出場。"
        stats.extend([("單日損益（含前段）", fmt(s["day_pnl"])), ("日損鎖定次數", str(s["locks"])),
                      ("預算不足次數", str(s["rejected"])), ("同棒雙觸次數", str(s["ambiguous"])),
                      ("待出場原因", REASONS.get(s["waiting"], "—"))])
    else:
        rule += "，最多一口"

    def listing(items):
        return "".join(f"<div><dt>{label}</dt><dd>{val}</dd></div>" for label, val in items)

    def row(t):
        cells = [t["entry"][5:16].replace("T", " "), t["exit"][5:16].replace("T", " "),
                 f'{"多" if t["position"] > 0 else "空"} {abs(t["position"])} 口 · {REASONS[t["reason"]]}',
                 t["entry_price"], t["exit_price"],
                 t["gross"], t["fees"], t["tax"], t["net"]]
        labels = ("進場", "出場", "方向", "進價", "出價", "價差損益", "手續費", "估稅", "淨額")
        return "<tr>" + "".join(f'<td data-label="{k}">{v}</td>' for k, v in zip(labels, cells, strict=True)) + "</tr>"

    def local(ts):
        return ts[:16].replace("T", " ") if ts else "—"

    template = Template(Path(__file__).with_name("template.html").read_text(encoding="utf-8"))
    return template.substitute(
        icon='<link rel="icon" href="mark.svg" type="image/svg+xml">' if public else "",
        method=method,
        mode=MODES[p.mode], product=config.product, symbol=escape(p.symbol), state=s["status"],
        note=STATUS[s["status"]], fees=listing(info), stats=listing(stats), plot=chart(p),
        start=local(s["start"]), end=local(s["end"]), net=fmt(s["net"]), rate=fmt(s["return_pct"], "%"),
        dd=fmt(s["max_drawdown"]), dd_pct=fmt(s["max_drawdown_pct"], "%"), position=p.position,
        label="合成案例" if config.product == "DEMO" else "私人行情 · 請勿散布",
        fast=config.fast, slow=config.slow, rule=rule,
        fee=config.fee, slip=config.slippage, tax=config.tax_rate, point=config.point,
        rows="".join(map(row, p.trades[-100:])) or '<tr><td colspan="9">尚無已平倉交易</td></tr>',
        guide='<a href="performance.html">第 19 課　逐項核對報告 →</a>' if public else
              "完整明細請見同目錄的 CSV 與 summary.json。",
    )


def sample():
    account = simulate(Portfolio(Model(), "SIM.01", "backtest"), example())
    return render(account, public=True)


def save(p, parent, partial=False, name=None):
    folder = parent.expanduser() / (name or datetime.now(TZ).strftime("%Y%m%d-%H%M%S-%f") + "-" + p.mode)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    s = p.summary(partial)
    tables = TABLES.copy()
    if "rules" in s:
        tables["events"] = "minute day code reference position day_pnl level contracts per_lot budget"
    for key, fields in tables.items():
        with (folder / (key + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields.split())
            writer.writeheader()
            writer.writerows(getattr(p, key))
    (folder / "summary.json").write_text(json.dumps(s, indent=2, allow_nan=False), encoding="utf-8")
    path = folder / "report.html"
    path.write_text(render(p, partial), encoding="utf-8")
    print(f'PAPER | {p.label} | {s["status"]} | 收盤 {p.seen} | 模擬成交 {len(p.fills)} | 平倉 {len(p.trades)}'
          f' | 期末部位 {p.position} | 淨損益 {s["net"]:,} 元')
    print("本機報告", path.resolve())
    return folder
