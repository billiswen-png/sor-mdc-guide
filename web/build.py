"""從明確的教材清單建立 site/，不複製工作目錄或任何券商檔案。"""

import json
import re
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import urlsplit
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import markdown

from lab.scenarios import TRACKS

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
OUT = ROOT / "site"
REPO = "https://github.com/billiswen-png/sor-mdc-guide"
ZIP = "sor-mdc-guide.zip"
PREVIEW = "assets/sor-mdc-guide.png"
PAGES = "https://billiswen-png.github.io/sor-mdc-guide/"
CHAPTERS = {
    "index": "互動導覽",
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
    "sdk": "SDK 介面對照",
    "troubleshooting": "常見問題",
    "teaching": "教學與驗收",
    "sources": "資料來源",
}


def navigation(current):
    links = []
    for slug, name in CHAPTERS.items():
        if slug == "index":
            links.append("<h2>入門實作</h2>")
        if slug == "connect":
            links.append("<hr><h2>Windows 串接</h2>")
        if slug == "mac":
            links.append("<hr><h2>Mac 串接</h2>")
        if slug == "sdk":
            links.append("<hr><h2>技術參考</h2>")
        active = ' aria-current="page"' if current == slug else ""
        links.append(f'<a href="{slug}.html"{active}>{escape(name)}</a>')
    return "\n".join(links)


def article(slug):
    text = (ROOT / "docs" / f"{slug}.md").read_text(encoding="utf-8")
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
    body = re.sub(r'href="([a-z]+)\.md"', r'href="\1.html"', body)
    body = body.replace('href="../', f'href="{REPO}/blob/main/')
    body = body.replace(f'src="../{PREVIEW}"', f'src="{PREVIEW}"')
    body = body.replace("<table>", '<div class="scroll" tabindex="0"><table>')
    body = body.replace("</table>", "</table></div>")
    return '<article>' + body + '</article>'


def classroom_zip():
    """只打包清單中的教學檔，讓學生直接用瀏覽器開啟離線網站。"""
    files = [
        "README.md", "CONTRIBUTING.md", "monitor.py", "lab/__init__.py", "lab/__main__.py",
        "lab/mapping.py", "lab/model.py", "lab/scenarios.py", "lab/sdk.py",
        "live/__init__.py", "live/__main__.py", "live/common.py", "live/sdk.py",
        "live/worker.py", "live/mdc.py", "live/sor.py", "live/records.py",
        "maclab/__init__.py", "maclab/__main__.py", "maclab/container.py",
        "maclab/sdk.py", "maclab/worker.py", "maclab/abi.py", "tests/test_mac.py",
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
        for name in ("style.css", "guide.js", "mark.svg"):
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
            if urlsplit(href).scheme == "https" or href in {"#main", "style.css", "mark.svg", ZIP}:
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
