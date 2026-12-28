"""可離線閱讀的樣本外比較。公開報告只使用內建合成行情。"""

from html import escape
from itertools import accumulate
from pathlib import Path
from string import Template

from .design import DEMO, synthetic
from .research import ARMS, fit, verify

LABELS = {"base": "原策略", "fixed": "固定首輪", "rolling": "逐輪重選"}


def fmt(v):
    return "—" if v is None else f"{v:,}"


def dates(period):
    return " 至 ".join(period[k][:16].replace("T", " ") for k in ("start", "end"))


def table(header, rows):
    head = "".join(f"<th scope='col'>{x}</th>" for x in header)
    body = []
    for row in rows:
        cells = "".join(f'<td data-label="{k}">{v}</td>' for k, v in zip(header, row, strict=True))
        body.append(f"<tr>{cells}</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def overview(totals, final=False):
    head = ["路徑", "淨損益", "最大回撤", "交易筆數", "手續費", "估稅", "滑價影響"]
    head.extend(["參數", "狀態"] if final else ["獲利輪次", "零交易輪次", "最差一輪"])
    rows = []
    for key, label in LABELS.items():
        m = totals[key]
        row = [label] + [fmt(m[k]) for k in ("net", "max_drawdown", "trades", "fees", "taxes", "slippage_cost")]
        if final:
            row.extend([m["candidate"], m["state"]])
        else:
            row.extend([f'{m["positive"]} / {m["periods"]}', m["idle"], fmt(m["worst"])])
        rows.append(row)
    return table(head, rows)


def chart(folds):
    lines = [list(accumulate([0] + [f["test"][key]["net"] for f in folds])) for key in ARMS]
    high, low = max(map(max, lines)), min(map(min, lines))

    def y(v):
        return 15 + 185 * (high - v) / max(1, high - low)

    def points(line):
        return " ".join(f"{1000 * i / len(folds):.2f},{y(value):.2f}" for i, value in enumerate(line))

    return f"""<div class="scale"><span>最高 {fmt(high)}</span><span>最低 {fmt(low)}</span></div>
    <svg role="img" aria-label="每一輪樣本外期末的累計淨損益，不含訓練和最終段" viewBox="0 0 1000 218"
         preserveAspectRatio="none">
    <path stroke="#57718a" stroke-dasharray="5 5" d="M0 {y(0)}H1000 M0 107H1000 M0 200H1000"/>
    <polyline stroke="#bed0ff" stroke-dasharray="3 4" points="{points(lines[0])}"/>
    <polyline stroke="#ffc281" stroke-dasharray="10 5" points="{points(lines[1])}"/>
    <polyline stroke="#60e0c2" points="{points(lines[2])}"/></svg>
    <div class="scale"><span>起點 0</span><span>第 {len(folds)} 輪結束</span></div>"""


def render(report, final=None, public=False):
    plan = report["plan"]
    folds, refit = report["folds"], report["refit"]
    catalog = {item["candidate"]: item for item in report["candidates"]}
    totals = report["totals"]
    count = len(folds)
    negative = sum((f["pick"]["winner"] or {}).get("score", 0) < 0 for f in folds)
    first = folds[0]["pick"]

    def describe(key):
        if key == "CASH":
            return "無合格組合，維持空手"
        trial = catalog[key]
        line = f'{key}　快慢 {trial["fast"]} / {trial["slow"]}'
        for k, title in (("stop_loss", "停損"), ("take_profit", "停利"), ("trailing_stop", "移動"),
                         ("daily_loss", "日損")):
            if trial[k] is not None:
                line += f'　{title} {fmt(trial[k])}'
        return line

    rows, notes = [], []
    labels = dict(fast="快線", slow="慢線", stop_loss="停損", take_profit="停利",
                  trailing_stop="移動", daily_loss="日損")
    for f in folds + [refit]:
        pick = f["pick"]
        leader = pick["winner"] or {}
        name = f.get("name", "最終預選")
        outcome = [fmt(f["test"][k]["net"]) for k in ARMS] if "test" in f else ["—"] * 3
        rows.append([name, pick["candidate"], fmt(leader.get("net")), fmt(leader.get("score")),
                     fmt(pick["runner_up"]), fmt(pick["median_score"]), *outcome])
        nearby = "　／　".join(
            f'{p["candidate"]} {labels[p["axis"]]}改為 {p["value"] or "off"} → {fmt(p["score"])}'
            for p in pick["neighbors"]) or "無相鄰候選"
        notes.append(f'<details><summary>{name}　{describe(pick["candidate"])}</summary>'
                     f'<p>訓練　{dates(f["train_span"])}　·　合格 {pick["eligible"]} 組</p>'
                     f'<p>只改一項的相鄰訓練分數（— 表示未達門檻）<br>{nearby}</p>'
                     f'<p>評估　{dates(f["test_span"])}　·　起訖欄均不含右端</p></details>')
    head = ["輪次", "選參", "樣本內淨額", "最高分", "第二名", "分數中位", "原策略", "固定首輪", "逐輪重選"]
    out = ("<p>尚未開啟。先核對網格、成本、試驗次數及替代解釋，再用 verify 評估。"
           "開啟後請看 final/report.html。</p>") if final is None else overview(final, True)
    risk = "" if not plan["risk_pct"] else f'每筆 {escape(plan["risk_pct"])}%　'
    units = "每日 " + escape(plan["day_window"]) + " 完整時段" if plan["day_window"] else "分鐘"
    side = "只做多" if plan["long_only"] else "多空"
    tax = plan["tax_rate"] if plan["tax_rate"] is not None else ("0" if plan["product"] == "DEMO" else "0.00002")
    work = "合成練習" if plan["product"] == "DEMO" else "私人行情，請勿散布"
    title = "已開啟最終段" if final is not None else "最終段未評分"
    guide = '<a href="audit.html">第 27 課　如何解讀與查錯 →</a>' if public else "完整設定與候選排名請見實驗目錄。"
    template = Template(Path(__file__).with_name("template.html").read_text(encoding="utf-8"))
    return template.substitute(
        icon='<link rel="icon" href="mark.svg" type="image/svg+xml">' if public else "",
        source=work, symbol=escape(report["symbol"]), state=title, candidates=len(catalog),
        trials=report["trials"], count=count, changes=report["changes"], nchanges=count - 1,
        chart=chart(folds), rows=table(head, rows), notes="".join(notes), totals=overview(totals),
        initial=describe(first["candidate"]), fixed=fmt(totals["fixed"]["net"]),
        rolling=fmt(totals["rolling"]["net"]), base=fmt(totals["base"]["net"]),
        losing=negative, cash=sum(f["pick"]["candidate"] == "CASH" for f in folds),
        final_span=dates(refit["test_span"]), selection=describe(refit["pick"]["candidate"]),
        final=out, train=plan["train"], test=plan["test"], gap=plan["gap"], holdout=plan["holdout"],
        minimum=plan["min_trades"], units=units, n=report["units"], skip=report["unused"],
        excluded=report["excluded"], warm=report["warm"], mode=side, cap=fmt(plan["capital"]),
        fee=plan["fee"], slip=plan["slippage"], tax=escape(tax), risk=risk,
        margin=fmt(plan["margin"]), limit=plan["max_contracts"],
        objective="淨損益減最大回撤" if plan["objective"] == "net-dd" else "淨損益",
        guide=guide,
    )


def sample():
    rows = synthetic()
    report, _ = fit("SIM.01", rows, DEMO)
    test, _ = verify("SIM.01", rows, DEMO, report)
    return render(report, test, public=True)
