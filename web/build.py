"""從明確的教材清單建立 site/，不複製工作目錄或任何券商檔案。"""

import json
import re
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import urlsplit
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import markdown

from bars.demo import frames, SYMBOL
from bars.output import html as chart_html
from lab.scenarios import TRACKS
from live.usage import LIMIT
from paper.report import sample
from paper.compare import sample_pair
from study.report import sample as study_sample
from web.reference import directory

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
OUT = ROOT / "site"
REPO = "https://github.com/billiswen-png/sor-mdc-guide"
ZIP = "sor-mdc-guide.zip"
PREVIEW = "assets/sor-mdc-guide.png"
PAGES = "https://billiswen-png.github.io/sor-mdc-guide/"
CHAPTERS = {
    "index": "互動導覽",
    "start": "00　選擇學習路線",
    "application": "Shioaji 申請與測試",
    "usage": "每日用量試算",
    "setup": "01　環境建置",
    "mdc": "02　MDC 行情",
    "sor": "03　SOR 帳務",
    "reports": "04　委託與回報",
    "integration": "05　整合驗收",
    "connect": "06　環境與登入",
    "quotes": "07　訂閱即時行情",
    "ledger": "08　查詢帳務",
    "mac": "09　Mac 環境建置",
    "macquotes": "10　Mac 即時行情",
    "macledger": "11　Mac 帳務查詢",
    "foreign": "11A　國外帳務七項查詢",
    "diagnose": "11B　國外帳務空表排查",
    "history": "12　下載歷史行情",
    "candles": "13　儲存與建置 K 線",
    "follow": "14　即時更新 K 線",
    "review": "15　研究報告實作",
    "strategy": "16　寫第一個策略",
    "backtest": "17　回測與交易成本",
    "paper": "18　即時模擬成交",
    "performance": "19　核對績效報告",
    "stops": "20　停損、停利與移動停損",
    "sizing": "21　資金管理與口數",
    "daily": "22　單日虧損與即時模擬",
    "compare": "23　比較風控前後績效",
    "optimize": "24　策略與風控參數搜尋",
    "split": "25　樣本內與樣本外",
    "walk": "26　Walk Forward 滾動驗證",
    "audit": "27　檢查過度擬合與績效",
    "reference": "API 指令速查",
    "commands": "Windows 與 Mac 指令",
    "mdcapi": "MDC 函式與回呼",
    "sorapi": "SOR 作業與動態表格",
    "coverage": "功能覆蓋與版本稽核",
    "sdk": "SDK 介面對照",
    "troubleshooting": "常見問題",
    "teaching": "教學與驗收",
    "sources": "資料來源",
}


def navigation(current):
    links = []
    for slug, name in CHAPTERS.items():
        if slug == "index":
            links.append("<h2>課前準備</h2>")
        if slug == "setup":
            links.append("<hr><h2>入門實作</h2>")
        if slug == "connect":
            links.append("<hr><h2>Windows 串接</h2>")
        if slug == "mac":
            links.append("<hr><h2>Mac 串接</h2>")
        if slug == "foreign":
            links.append("<hr><h2>Windows 與 Mac 共用</h2>")
        if slug == "history":
            links.append("<hr><h2>歷史、K 線與研究</h2>")
        if slug == "strategy":
            links.append("<hr><h2>策略與模擬交易</h2>")
        if slug == "stops":
            links.append("<hr><h2>風控與資金管理</h2>")
        if slug == "optimize":
            links.append("<hr><h2>最佳化與驗證</h2>")
        if slug == "reference":
            links.append("<hr><h2>技術參考</h2>")
        active = ' aria-current="page"' if current == slug else ""
        links.append(f'<a href="{slug}.html"{active}>{escape(name)}</a>')
    return "\n".join(links)


def article(slug):
    text = (ROOT / "docs" / f"{slug}.md").read_text(encoding="utf-8")
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
    body = re.sub(r'href="([a-z]+)\.md"', r'href="\1.html"', body)
    body = body.replace('href="../', f'href="{REPO}/blob/main/')
    body = body.replace(f'href="{PAGES}chart.html"', 'href="chart.html"')
    body = body.replace(f'href="{PAGES}example.html"', 'href="example.html"')
    body = body.replace(f'href="{PAGES}risk-example.html"', 'href="risk-example.html"')
    body = body.replace(f'href="{PAGES}study-example.html"', 'href="study-example.html"')
    body = body.replace(f'href="{PAGES}reference.html"', 'href="reference.html"')
    body = body.replace(f'src="../{PREVIEW}"', f'src="{PREVIEW}"')
    body = body.replace("<table>", '<div class="scroll" tabindex="0"><table>')
    body = body.replace("</table>", "</table></div>")
    if slug == "usage":
        practice = (WEB / "usage.html").read_text(encoding="utf-8").replace("{{limit}}", str(LIMIT))
        body = body.replace("<!-- usage-practice -->", practice)
    if slug == "sizing":
        body = body.replace("<!-- sizing-practice -->", (WEB / "sizing.html").read_text(encoding="utf-8"))
    if slug == "walk":
        body = body.replace("<!-- walk-practice -->", (WEB / "walk.html").read_text(encoding="utf-8"))
    if slug == "reference":
        body = body.replace("<!-- api-directory -->", directory())
    if slug == "foreign":
        from live.foreign import FOREIGN, CURRENCIES
        form = (WEB / "foreign.html").read_text(encoding="utf-8")
        form = form.replace("{{tasks}}", "".join(f'<option value="{k}">{k}　{v}</option>' for k, v in FOREIGN.items()))
        form = form.replace("{{currencies}}", "".join(f"<option>{k}</option>" for k in CURRENCIES))
        body = body.replace("<!-- foreign-picker -->", form)
    if slug == "diagnose":
        from live.diagnose import examples, GUIDE
        prompts = {
            "ZERO_ROWS": "明列零筆，沒有欄名列",
            "EMPTY_TABLE": "空表，未宣告筆數",
            "ACCESS_HINT": "零筆，另有未授權文字",
            "INPUT_HINT": "零筆，另有日期錯誤文字",
            "SERVICE_MESSAGE": "零筆，另有不明錯誤碼",
            "COUNT_MISMATCH": "SDK 零筆，原文一筆",
            "SCHEMA_MISMATCH": "表格筆數屬性重複",
            "ROW_REJECTED": "無法核對帳號",
            "DATE_MISMATCH": "兩種日期都在區間外",
            "PARSED": "可解析，平倉日跨期",
        }
        choices = "".join(
            f'<option value="{case.code}" data-fields="{escape(case.summary().split(" | ")[1])}" '
            f'data-guide="{escape(GUIDE[case.code])}{" DATE_REVIEW，請核對跨期紀錄。" if case.review_dates else ""}">'
            f'{n}　{escape(prompts[case.code])}</option>'
            for n, case in enumerate(examples(), 1))
        widget = ('<section id="diagnostic" class="api-filter" hidden>'
                  '<label for="reply-case">合成回覆練習　·　離線 0 次</label>'
                  f'<select id="reply-case">{choices}</select>'
                  '<output aria-live="polite"><strong></strong><code></code><span></span></output></section>')
        body = body.replace("<!-- reply-example -->", widget)
    return '<article>' + body + '</article>'


def classroom_zip():
    """只打包清單中的教學檔，讓學生直接用瀏覽器開啟離線網站。"""
    files = [
        "README.md", "CONTRIBUTING.md", "monitor.py", "lab/__init__.py", "lab/__main__.py",
        "lab/mapping.py", "lab/model.py", "lab/scenarios.py", "lab/sdk.py",
        "lab/review.py", "live/usage.py", "tests/test_usage.py", "tests/test_review.py", "web/usage.html",
        "live/__init__.py", "live/__main__.py", "live/common.py", "live/sdk.py",
        "live/worker.py", "live/mdc.py", "live/sor.py", "live/records.py",
        "live/foreign.py", "live/foreign_demo.py", "tests/test_foreign.py", "web/foreign.html",
        "live/diagnose.py", "tests/test_diagnose.py",
        "maclab/__init__.py", "maclab/__main__.py", "maclab/container.py",
        "maclab/sdk.py", "maclab/worker.py", "maclab/abi.py", "tests/test_mac.py",
        "bars/__init__.py", "bars/__main__.py", "bars/demo.py", "bars/link.py", "bars/model.py",
        "bars/native.py", "bars/output.py", "bars/store.py", "bars/viewer.html", "bars/worker.py",
        "tests/test_bars.py", "tests/replay_bars.py",
        "paper/__init__.py", "paper/__main__.py", "paper/data.py", "paper/strategy.py",
        "paper/engine.py", "paper/stream.py", "paper/report.py", "paper/template.html", "tests/test_paper.py",
        "paper/risk.py", "paper/daily.py", "paper/compare.py", "paper/pair.html",
        "tests/test_risk.py", "web/sizing.html",
        "study/__init__.py", "study/__main__.py", "study/design.py", "study/research.py",
        "study/files.py", "study/report.py", "study/template.html", "tests/test_study.py", "web/walk.html",
        "reference/__init__.py", "reference/__main__.py", "reference/catalog.py", "reference/check.py",
        "reference/mdc.py", "reference/sor.py", "reference/signatures.py", "reference/topics.py",
        "web/reference.py", "tests/test_reference.py",
        "tests/test_live.py", "tests/binding_replay.py", PREVIEW,
        "tests/test_lab.py", "tests/test_docs.py", "web/__init__.py", "web/requirements.txt",
        "web/build.py", "web/guide.js", "web/page.html", "web/index.html", "web/style.css", "web/mark.svg",
        *(f"docs/{slug}.md" for slug in CHAPTERS if slug != "index"),
    ]
    with ZipFile(OUT / ZIP, "w") as archive:
        def add(name, content):
            info = ZipInfo(f"sor-mdc-guide-main/{name}")
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content, compress_type=ZIP_DEFLATED)

        for name in files:
            add(name, (ROOT / name).read_bytes())
        for name in ("style.css", "guide.js", "mark.svg", "chart.html", "example.html",
                     "risk-example.html", "study-example.html"):
            add("handbook/" + name, (OUT / name).read_bytes())
        for slug in CHAPTERS:
            html = (OUT / f"{slug}.html").read_text(encoding="utf-8")
            html = html.replace(f'href="{REPO}/blob/main/', 'href="../')
            html = html.replace(f'src="{PREVIEW}"', f'src="../{PREVIEW}"')
            html = html.replace(f'href="{ZIP}"', f'href="{PAGES}{ZIP}"')
            add(f"handbook/{slug}.html", html.encode("utf-8"))


def build():
    OUT.mkdir(exist_ok=True)
    (OUT / PREVIEW).parent.mkdir(exist_ok=True)
    (OUT / PREVIEW).write_bytes((ROOT / PREVIEW).read_bytes())
    chart = chart_html(SYMBOL, True, frames()).replace(
        "<span>MDC　/　分 K 實驗室</span>", '<a href="history.html">← 第 12 課　分 K 實驗室</a>')
    (OUT / "chart.html").write_text(chart, encoding="utf-8")
    (OUT / "example.html").write_text(sample(), encoding="utf-8")
    (OUT / "risk-example.html").write_text(sample_pair(), encoding="utf-8")
    (OUT / "study-example.html").write_text(study_sample(), encoding="utf-8")
    template = Template((WEB / "page.html").read_text(encoding="utf-8"))
    cases = {k: list(run()) for k, run in TRACKS.items()}
    data = json.dumps(cases, ensure_ascii=False).replace("<", r"\u003c")
    home = (WEB / "index.html").read_text(encoding="utf-8").replace("{{events}}", data)
    for slug, label in CHAPTERS.items():
        page = template.substitute(
            label=escape(label), repo=REPO, nav=navigation(slug),
            content=home if slug == "index" else article(slug),
        )
        for href in re.findall(r'href="([^"]+)"', page):
            if urlsplit(href).scheme == "https" or href in {"#main", "style.css", "mark.svg", ZIP,
                                                          "chart.html", "example.html", "risk-example.html",
                                                          "study-example.html"}:
                continue
            if href not in {f"{name}.html" for name in CHAPTERS}:
                raise ValueError(f"{slug} 無效連結 {href}")
        (OUT / f"{slug}.html").write_text(page, encoding="utf-8")
    for filename in ("style.css", "guide.js", "mark.svg"):
        (OUT / filename).write_bytes((WEB / filename).read_bytes())
    classroom_zip()
    print(f"Built {len(CHAPTERS)} pages / {sum(map(len, cases.values()))} events")


if __name__ == "__main__":
    build()
