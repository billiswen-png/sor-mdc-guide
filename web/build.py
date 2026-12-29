"""從明確的教材清單建立 site/，不複製工作目錄或任何券商檔案。"""

import re
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import urlsplit
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import markdown

from live.usage import LIMIT
from web.reference import directory

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
OUT = ROOT / "site"
REPO = "https://github.com/billiswen-png/sor-mdc-guide"
ZIP = "sor-mdc-guide.zip"
PREVIEW = "assets/sor-mdc-guide.png"
CHECK = "assets/qhoif-review.png"
PAGES = "https://billiswen-png.github.io/sor-mdc-guide/"
CHAPTERS = {
    "index": "互動導覽",
    "start": "00　選擇學習路線",
    "application": "Shioaji 申請與測試",
    "usage": "每日用量試算",
    "setup": "01　Python 與工作目錄",
    "install": "01A　pip 安裝與試載",
    "terminal": "01B　使用 sormdc 指令",
    "pythonapi": "01C　Python 唯讀 API",
    "mdc": "02　MDC 行情",
    "sor": "03　SOR 帳務",
    "reports": "04　委託與回報",
    "integration": "05　整合驗收",
    "connect": "06　環境與登入",
    "quotes": "07　訂閱即時行情",
    "ledger": "08　查詢帳務",
    "rosetta": "09R　Rosetta 安裝",
    "verification": "09S　行情與帳務實測",
    "reconnect": "09T　MDC 斷線與恢復訂閱",
    "day": "09U　日盤監測與分 K 回補",
    "timing": "09V　Mac 效能與驗證",
    "postclose": "09W　收盤後核對 300 根分 K",
    "memory": "09X　Mac 記憶體用量",
    "mac": "09　Mac 容器環境",
    "macquotes": "10　Mac 即時行情",
    "macledger": "11　Mac 帳務查詢",
    "foreign": "11A　國外帳務七項查詢",
    "diagnose": "11B　國外帳務空表排查",
    "reconcile": "11C　歷史沖銷下載與對帳",
    "statement": "11D　匯入對帳單與逐筆核對",
    "exceptions": "11E　對帳報告與差異排查",
    "history": "12　下載歷史行情",
    "taifex": "12A　期交所逐筆交叉驗證",
    "night": "12B　夜盤逐筆與重連回補",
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
        if slug == "rosetta":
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
    body = body.replace(f'href="{PAGES}reference.html"', 'href="reference.html"')
    for asset in (PREVIEW, CHECK):
        body = body.replace(f'src="../{asset}"', f'src="{asset}"')
    body = body.replace("<table>", '<div class="scroll" tabindex="0"><table>')
    body = body.replace("</table>", "</table></div>")
    if slug == "install":
        body = body.replace("<!-- setup-picker -->", (WEB / "install.html").read_text(encoding="utf-8"))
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
    if slug == "statement":
        body = body.replace("<!-- statement-picker -->", (WEB / "statement.html").read_text(encoding="utf-8"))
    if slug == "reconcile":
        body = body.replace("<!-- reconcile-picker -->", (WEB / "reconcile.html").read_text(encoding="utf-8"))
    return '<article>' + body + '</article>'


def classroom_zip():
    """只打包清單中的教學檔，讓學生直接用瀏覽器開啟離線網站。"""
    files = [
        "pyproject.toml", "sormdc/__init__.py", "sormdc/__main__.py", "sormdc/_run.py",
        "sormdc/profile.py", "sormdc/configure.py", "sormdc/cli.py", "sormdc/_runtime/__init__.py",
        "README.md", "CONTRIBUTING.md", "monitor.py", "lab/monitor.py", "lab/__init__.py", "lab/__main__.py",
        "sormdc/client.py", "sormdc/models.py", "sormdc/channel.py", "sormdc/bridge.py", "sormdc/verify.py",
        "sormdc/recovery.py", "sormdc/watch.py", "sormdc/day.py", "sormdc/daybook.py",
        "sormdc/recheck.py", "sormdc/postclose.py",
        "sormdc/taifex.py", "sormdc/taifex_feed.py", "sormdc/exchange.py",
        "sormdc/night.py", "sormdc/nightdata.py", "sormdc/nightcheck.py", "sormdc/tape.py",
        "tools/check_macos_pages.py", "tools/elfuse-sparse-pages.patch",
        "tools/check_day.py", "tools/check_pipe.py", "tools/check_macos_wait.py", "tools/elfuse-wait-clock.patch",
        "examples/market.py", "examples/accounts.py", "examples/__init__.py",
        "live/api_worker.py",
        "lab/mapping.py", "lab/model.py", "lab/sdk.py",
        "lab/review.py", "live/usage.py",
        "live/__init__.py", "live/__main__.py", "live/common.py", "live/sdk.py",
        "live/worker.py", "live/mdc.py", "live/sor.py", "live/records.py",
        "live/foreign.py",
        "live/diagnose.py",
        "maclab/__init__.py", "maclab/__main__.py", "maclab/container.py",
        "maclab/rosetta.py", "maclab/guest.py",
        "maclab/sdk.py", "maclab/worker.py", "maclab/abi.py",
        "bars/__init__.py", "bars/__main__.py", "bars/link.py", "bars/model.py",
        "bars/native.py", "bars/output.py", "bars/store.py", "bars/viewer.html", "bars/worker.py",
        "paper/__init__.py", "paper/__main__.py", "paper/data.py", "paper/strategy.py",
        "paper/engine.py", "paper/stream.py", "paper/report.py", "paper/template.html",
        "paper/risk.py", "paper/daily.py", "paper/compare.py", "paper/pair.html",
        "study/__init__.py", "study/__main__.py", "study/design.py", "study/research.py",
        "study/files.py", "study/report.py", "study/template.html",
        "reference/__init__.py", "reference/__main__.py", "reference/catalog.py", "reference/check.py",
        "reference/mdc.py", "reference/sor.py", "reference/signatures.py", "reference/topics.py",
        PREVIEW, CHECK,
        "reconcile/reader.py", "reconcile/statement.py", "reconcile/matching.py",
        "reconcile/audit.py", "reconcile/audit_output.py",
        "reconcile/__init__.py", "reconcile/__main__.py", "reconcile/worker.py",
        "reconcile/book.py", "reconcile/link.py", "reconcile/report.py",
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
        for name in ("style.css", "guide.js", "mark.svg"):
            add("handbook/" + name, (OUT / name).read_bytes())
        for slug in CHAPTERS:
            html = (OUT / f"{slug}.html").read_text(encoding="utf-8")
            html = html.replace(f'href="{REPO}/blob/main/', 'href="../')
            for asset in (PREVIEW, CHECK):
                html = html.replace(f'src="{asset}"', f'src="../{asset}"')
            html = html.replace(f'href="{ZIP}"', f'href="{PAGES}{ZIP}"')
            add(f"handbook/{slug}.html", html.encode("utf-8"))


def build():
    OUT.mkdir(exist_ok=True)
    (OUT / PREVIEW).parent.mkdir(exist_ok=True)
    for asset in (PREVIEW, CHECK):
        (OUT / asset).write_bytes((ROOT / asset).read_bytes())
    # Remove obsolete generated chapters when rebuilding an existing handbook.
    for old in OUT.glob("*.html"):
        if old.stem not in CHAPTERS and old.is_file() and not old.is_symlink():
            if "SOR / MDC" in old.read_text(encoding="utf-8", errors="replace"):
                old.unlink()
    template = Template((WEB / "page.html").read_text(encoding="utf-8"))
    home = (WEB / "index.html").read_text(encoding="utf-8")
    for slug, label in CHAPTERS.items():
        page = template.substitute(
            label=escape(label), repo=REPO, nav=navigation(slug),
            content=home if slug == "index" else article(slug),
        )
        for href in re.findall(r'href="([^"]+)"', page):
            if urlsplit(href).scheme == "https" or href in {"#main", "style.css", "mark.svg", ZIP}:
                continue
            if href not in {f"{name}.html" for name in CHAPTERS}:
                raise ValueError(f"{slug} 無效連結 {href}")
        (OUT / f"{slug}.html").write_text(page, encoding="utf-8")
    for filename in ("style.css", "guide.js", "mark.svg"):
        (OUT / filename).write_bytes((WEB / filename).read_bytes())
    classroom_zip()
    print(f"Built {len(CHAPTERS)} pages")


if __name__ == "__main__":
    build()
