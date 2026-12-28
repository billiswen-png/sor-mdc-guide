"""相同分 K、策略與成本，一份並列報告。只在本機寫入個人明細。"""

from collections import Counter
import csv
from datetime import datetime
from html import escape
import json
from pathlib import Path
from string import Template

from bars.model import TZ
from .data import example
from .engine import Model, Portfolio
from .report import MODES, REASONS, fmt, rules_text, save
from .risk import Managed, demo_rules
from .stream import simulate


METRICS = {
    "net": "淨損益（含浮動）", "max_drawdown": "最大回撤金額", "return_pct": "報酬率 %",
    "max_drawdown_pct": "最大回撤 %", "trades": "已平倉筆數", "max_position": "最大持倉口數",
    "contracts": "累計單邊口數", "fees": "手續費", "taxes": "估稅", "slippage_cost": "已計入的滑價",
    "win_rate_pct": "勝率 %", "profit_factor": "獲利因子", "position": "期末口數",
}


def results(base, managed, partial=False):
    a, b = base.summary(partial), managed.summary(partial)
    delta = {k: round(b[k] - a[k], 4) if a[k] is not None and b[k] is not None else None for k in METRICS}
    counts = Counter(t["reason"] for t in managed.trades)
    return dict(baseline=a, managed=b, delta=delta, exits=dict(counts))


def curves(base, managed):
    # 只比較兩邊都有的已收盤分鐘。不同時點的成交不會被誤當成同時刻。
    tables = [{e["minute"]: e["equity"] for e in p.equity if e["event"] == "CLOSE"}
              for p in (base, managed)]
    times = sorted(tables[0].keys() & tables[1].keys())
    if not times:
        return "<p>沒有共同收盤分鐘。</p>"
    lines = [[base.model.capital] + [series[t] for t in times] for series in tables]
    low, high = min(map(min, lines)), max(map(max, lines))

    def points(values):
        return " ".join(f"{i * 1000 / len(times):.2f},{12 + (high - v) * 195 / max(1, high-low):.2f}"
                        for i, v in enumerate(values))

    return f"""<div class="balance"><span>最高 {high:,}</span><span>最低 {low:,}</span></div>
    <svg role="img" aria-label="同一縱軸上兩份模擬的收盤權益" viewBox="0 0 1000 220" preserveAspectRatio="none">
    <path d="M0 12H1000 M0 77H1000 M0 142H1000 M0 207H1000" stroke="#44586a" stroke-dasharray="3 5"/>
    <polyline points="{points(lines[0])}" stroke="#fac088" stroke-dasharray="7 4"/>
    <polyline points="{points(lines[1])}" stroke="#6ee4ce"/></svg>
    <div class="balance"><span>{times[0][:16].replace('T', ' ')}</span><span>{len(times)} 根</span>
    <span>{times[-1][:16].replace('T', ' ')}</span></div>"""


def render_pair(base, managed, result, public=False):
    a, b, delta = (result[k] for k in ("baseline", "managed", "delta"))
    status = "完整樣本" if b["status"] == "COMPLETE" else "本次觀察"
    if a["status"] in ("PARTIAL", "WARMUP") or b["status"] in ("PARTIAL", "WARMUP"):
        status = "未完成或暖機不足，僅供查錯"
    rows = "".join(f"<tr><th>{label}</th><td>{fmt(a[k])}</td><td>{fmt(b[k])}</td>"
                   f"<td>{fmt(delta[k])}</td></tr>" for k, label in METRICS.items())
    counts = "　".join(f"{label} {result['exits'].get(code, 0)} 筆" for code, label in REASONS.items())
    entries = [e for e in managed.events if e["code"] in REASONS or e["code"] == "LOCK"]
    events = "".join(f'<li><time>{e["minute"][5:16].replace("T", " ")}</time>'
                     f'<strong>{REASONS.get(e["code"], "日損鎖定")}</strong>'
                     f'<span>參考 {e["reference"]:,} 點</span><span>日損益 {e["day_pnl"]:,} 元</span></li>'
                     for e in entries[-20:])
    links = ('<a href="compare.html">第 23 課　核對兩份報告 →</a>' if public else
             '<a href="baseline/report.html">原策略完整報告</a>　<a href="managed/report.html">風控版完整報告</a>')
    page = Template(Path(__file__).with_name("pair.html").read_text(encoding="utf-8"))
    return page.substitute(
        icon='<link rel="icon" href="mark.svg" type="image/svg+xml">' if public else "",
        title=MODES[base.mode], symbol=escape(base.symbol), status=status, state=b["status"],
        source="合成資料" if base.model.product == "DEMO" else "私人資料，請勿散布",
        before=fmt(a["net"]), after=fmt(b["net"]), change=fmt(delta["net"]), dd=fmt(delta["max_drawdown"]),
        plot=curves(base, managed), rows=rows, counts=counts, rules=rules_text(managed.rules),
        blocked=b["rejected"], locks=b["locks"], both=b["ambiguous"], prior=fmt(b["prior_day_pnl"]),
        waiting=REASONS.get(b["waiting"], "無"), day=fmt(b["day_pnl"]),
        events=events or "<li>沒有保護性出場或鎖定紀錄。</li>", links=links,
        product=a["product"], fast=a["fast"], slow=a["slow"], capital=fmt(a["capital"]),
        fee=a["fee"], slip=a["slippage"], tax=a["tax_rate"], point=a["point"],
        side="只做多" if a["long_only"] else "多空",
    )


def sample_pair():
    rows, m = example(), Model()
    a = simulate(Portfolio(m, "SIM.01", "backtest"), rows)
    b = simulate(Managed(m, "SIM.01", "backtest", demo_rules()), rows)
    return render_pair(a, b, results(a, b), public=True)


def save_pair(base, managed, parent, partial=False):
    folder = parent.expanduser() / (datetime.now(TZ).strftime("%Y%m%d-%H%M%S-%f") + "-" + base.mode + "-compare")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    save(base, folder, partial, "baseline")
    save(managed, folder, partial, "managed")
    r = results(base, managed, partial)
    with (folder / "comparison.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["metric", "baseline", "managed", "delta"])
        for key in METRICS:
            writer.writerow([key] + [r[section][key] for section in ("baseline", "managed", "delta")])
    (folder / "comparison.json").write_text(json.dumps(r, indent=2, allow_nan=False), encoding="utf-8")
    path = folder / "comparison.html"
    path.write_text(render_pair(base, managed, r), encoding="utf-8")
    print("風控比較報告", path.resolve())
    return folder
