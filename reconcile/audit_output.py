"""產生私人對帳報告。檔名、帳號、原始列與未採用的欄位都不寫入輸出。"""

from hashlib import sha256
from html import escape
import json
from pathlib import Path
import shutil
import tempfile

from live.common import Problem
from .matching import MEASURES
from .report import TOTALS, GROUP, as_csv
from .statement import ECON

LABELS = {
    "PRECHECK_ONLY": "已檢查 QHOIF，尚未匯入對帳單",
    "REVIEW": "有待查項目，請先核對來源",
    "ROWS_MATCH": "所選範圍的逐筆資料相符",
    "ONLY_QHOIF": "僅 QHOIF 有紀錄，查帳單範圍或漏列",
    "ONLY_STATEMENT": "僅帳單有紀錄，查 QHOIF 範圍或漏列",
    "OUT_OF_COVERAGE": "成交日不在已下載區間",
    "AMBIGUOUS": "同組有多筆候選，需查分批沖銷或重複",
    "CHECK_REPEAT": "疑似重複，原列保留",
    "DATE_CANDIDATE": "日期差異候選，尚未確認配對",
    "TERMS_DIFF": "同日候選的價格或口數不同",
    "AMOUNT_DIFF": "金額不一致或單邊缺值",
    "CHECK": "欄位一致，仍有警示",
    "MATCH": "逐欄相符",
    "PRECHECK": "單邊檢查",
    "OUTSIDE": "期間外",
    "SHORT_WINDOW": "查詢範圍未涵蓋完整對帳期間",
    "UNCONFIRMED_RANGE": "尚未確認期初部位、跨月與日期口徑",
    "SEGMENT_GAP": "QHOIF 批次之間有日期缺口",
    "INVALID_ROWS": "有無法採計的原始列，請查 invalid.csv",
    "NO_ROWS": "所選期間有一側沒有可核對的明細",
    "EMPTY_INPUT": "至少一個帳單檔未讀到有效資料",
    "CROSS_MONTH": "跨月成交與平倉",
    "DATE_ORDER": "平倉日早於成交日，請查原始欄位",
    "NET_FORMULA": "毛損益扣費稅與淨額不一致",
    "MISSING_AMOUNT": "金額缺值",
    "MISSING_PRICE": "價格缺值",
    "LOCAL_KEY": "完整帳戶欄與本機批次相符",
    "USER_CONFIRMED": "帳戶由使用者確認，無完整識別欄可核對",
    "UNVERIFIED": "帳單沒有可用列，無法核對帳戶",
    "NOT_IMPORTED": "尚未匯入獨立帳單",
}
SIDES = ("Q", "S")
DETAIL = ("STATUS", "GROUP", "DIFFERENT", "Q_LOC", "S_LOC", "Q_IN_SCOPE", "S_IN_SCOPE",
          "Q_FLAGS", "S_FLAGS", *(s + "_" + k for k in (*ECON, "CALC_NET", "NET_DIFF") for s in SIDES),
          *("DIFF_" + k for k in MEASURES))
AGG = ("Q_ROWS", "S_ROWS", *(s + "_" + k for k in TOTALS for s in ("Q", "S", "DIFF")))


def tagged(row, flag):
    return any(flag in row.get(side + "_FLAGS", "").split("|") for side in SIDES)


def table(head, rows):
    def tr(values, kind):
        return "<tr>" + "".join(f"<{kind}>{escape(str(v))}</{kind}>" for v in values) + "</tr>"
    return ('<div class="table"><table><thead>' + tr(head, "th") + "</thead><tbody>"
            + "".join(tr(r, "td") for r in rows) + "</tbody></table></div>")


def preview(data):
    meta = data["meta"]
    pre = meta["status"] == "PRECHECK_ONLY"
    files = [
        ("lines", "全部逐筆"), ("exceptions", "待查明細"), ("duplicates", "疑似重複"),
        ("cross-month", "跨月明細"), ("outside", "期間外"), ("invalid", "原檔錯誤"),
        ("products", "商品彙總"), ("currencies", "幣別彙總"), ("segments", "查詢範圍"),
    ]
    basis = "平倉日 OSTRDDT" if meta["basis"] == "OSTRDDT" else "成交日 TRDDT"
    title = LABELS[meta["status"]]
    chips = [
        ("區間內 QHOIF", meta["in_scope"]["Q"]),
        ("區間內帳單", "未匯入" if pre else meta["in_scope"]["S"]),
        ("逐筆相符", "未比較" if pre else meta["states"].get("MATCH", 0)),
        ("待查紀錄", meta["exceptions"]), ("無法採計", meta["issues"]),
    ]
    stats = "".join(f"<div>{k}<b>{v}</b></div>" for k, v in chips)
    links = " ".join(f'<a href="{k}.csv">{title_}</a>' for k, title_ in files)
    alerts = [LABELS[c] for c in meta["limits"]]
    if any(x["RESULT"] == "ZERO_ROWS" for x in meta["segments"]):
        alerts.append("部分查詢段明示零列，請對照報表範圍。")
    if pre:
        alerts.append("此頁只呈現 QHOIF 資料品質。沒有獨立帳單，無法判斷漏列或外部金額差異。")
    status = "".join("<li>" + x + "</li>" for x in alerts)
    trace = table(["來源位置", "資料列", "狀態", "範圍或表頭"], [
        [r["BATCH"] + ":" + str(r["PART"]), r["ROWS"], r["RESULT"], r["START"] + " — " + r["END"]]
        for r in meta["segments"]] + [
        [r["file"], r["valid"], r["format"], f'表頭第 {r["header"]} 列，錯誤 {r["invalid"]} 列']
        for r in meta["inputs"]])
    field_names = ["口數", "毛損益", "手續費", "稅額", "已實現淨損益"]
    rows = []
    for item in data["currencies"]:
        for side, desc in (("Q", "QHOIF"), ("S", "帳單"), ("DIFF", "差額")):
            if not pre or side == "Q":
                rows.append([item["CURRENCY"], desc, *[item.get(side + "_" + k, "—") for k in TOTALS]])
    totals = table(["幣別", "來源", *field_names], rows) if rows else "<p>無可用金額。</p>"
    states = table(["紀錄分類", "組數或列數"], [
        [LABELS[k], n] for k, n in sorted(meta["states"].items())])
    flags = "".join(f'<li>{LABELS[k]}　{v} 列</li>' for k, v in sorted(meta["flags"].items()))
    issues = data["exceptions"]
    def issue(r):
        reason = set()
        for side in SIDES:
            reason.update(r.get(side + "_FLAGS", "").split("|"))
        return [r.get("GROUP") or "—", r.get("Q_LOC", "—"), r.get("S_LOC", "—"), LABELS[r["STATUS"]],
                r.get("DIFFERENT") or "—", "、".join(LABELS[f] for f in sorted(reason) if f) or "—",
                *[r.get("DIFF_" + k, "—") for k in ("FEE", "TAX", "NETRTLOS")]]
    detail = table(["組別", "QHOIF", "帳單", "判斷", "差異欄", "提醒", "手續費差", "稅額差", "淨額差"],
                   (issue(r) for r in issues[:100])) if issues else "<p>未發現待查配對。仍須核對範圍與原檔錯誤。</p>"
    bad = table(["未採計位置", "格式異常欄"], ((r["LOC"], r["FIELDS"]) for r in data["invalid"][:100])) if data["invalid"] else ""
    return f"""<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none'">
<title>國外沖銷核對報告</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;color:#10283f;background:#eff3f6;font:16px/1.7 system-ui,sans-serif}}
main{{margin:auto;max-width:1180px;padding:clamp(12px,3vw,36px)}}h1,h2,p{{margin:.5em 0}}h1{{font-size:clamp(23px,3vw,32px)}}h2{{font-size:21px}}
header,section{{border-radius:14px;background:white;padding:clamp(16px,2.5vw,30px);margin-bottom:16px}}
header{{background:#102640;color:white}}header small{{color:#98f0d1;letter-spacing:.12em}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(124px,1fr));gap:8px;margin-top:18px}}
.stats div{{background:#203c5b;border-radius:8px;padding:12px;font-size:13px}}b{{display:block;font-size:22px}}
a{{display:inline-block;color:#0754a9;padding:6px 12px 6px 0}}ul{{border-left:3px solid #db8325;padding-left:28px}}ul:empty{{display:none}}
.table{{overflow:auto}}table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:14px}}
th,td{{white-space:nowrap;text-align:right;padding:10px;border-bottom:1px solid #d8e1eb}}th{{background:#eef4fb}}
th:first-child,td:first-child{{text-align:left}}small{{color:#516276}}
@media print{{main,section,header{{padding:0}}header,header small,.stats div{{color:#000;background:white}}table{{font-size:10px}}th,td{{padding:3px;white-space:normal}}.table{{overflow:visible}}}}
</style></head><body><main>
<header><small>私人帳務　 /　國外歷史沖銷</small><h1>{title}</h1>
<p>{meta["period"][0]} 至 {meta["period"][1]}　｜　按{basis}選取</p>
<div class="stats">{stats}</div></header>
<section><h2>核對範圍</h2><p>{LABELS[meta["account"]]}。本報告不驗證檔案是否由券商簽發。</p>
<ul>{status}</ul>{trace}<p>Q 編號依批次、段次、段內列號定位。S 編號依匯入順序、工作表列號或 CSV 起始行定位。<a href="audit.json">查核欄位、來源摘要與檔案指紋</a></p></section>
<section><h2>先看需要回查的紀錄</h2>{detail}{bad}
<p>各預覽最多 100 列。完整內容請開啟下方檔案。日期候選和條件差異需回到原檔逐筆確認。差額均為 QHOIF 減帳單。</p>{links}</section>
<section><h2>配對結果與日期提醒</h2>{states}<ul>{flags}</ul>
<p>同一筆可帶多個提醒，跨月本身不算錯誤。旗標按兩側來源列分別統計，含期間外。配成一對計一組，多個候選分別列出。請勿將兩種數字相加。</p></section>
<section><h2>各幣別的來源合計</h2>{totals}
<p>各側依自己的日期納入有效原列，包含疑似重複、未配對和待查項目，未擅自刪除或補差。未採計列另見原檔錯誤。缺值或缺一側用「—」，不當成零。不同幣別分開核對。</p></section>
<small>報告含私人交易紀錄。請在本機保管，勿上傳、投影或轉傳。</small>
</main></body></html>""".encode()


def build_files(data):
    rows = data["records"]
    meta = data["meta"]
    files = {
        "lines.csv": as_csv(DETAIL, rows),
        "exceptions.csv": as_csv(DETAIL, data["exceptions"]),
        "cross-month.csv": as_csv(DETAIL, (r for r in rows if tagged(r, "CROSS_MONTH"))),
        "duplicates.csv": as_csv(DETAIL, (r for r in rows if tagged(r, "CHECK_REPEAT"))),
        "outside.csv": as_csv(DETAIL, (r for r in rows if tagged(r, "OUTSIDE"))),
        "invalid.csv": as_csv(("LOC", "FIELDS"), data["invalid"]),
        "segments.csv": as_csv(("BATCH", "PART", "START", "END", "FETCHED", "RESULT", "ROWS"),
                               meta["segments"]),
        "products.csv": as_csv((*GROUP, *AGG), data["products"]),
        "currencies.csv": as_csv(("CURRENCY", *AGG), data["currencies"]),
        "audit.json": (json.dumps(meta, ensure_ascii=False, indent=2) + "\n").encode(),
        "report.html": preview(data),
    }
    return files


def save(root, data):
    files = build_files(data)
    parent = root / "audits"
    if parent.is_symlink():
        raise Problem("請勿使用連結作為報表目錄。")
    parent.mkdir(exist_ok=True, mode=0o700)
    version = sha256()
    for name, payload in sorted(files.items()):
        version.update(name.encode())
        version.update(sha256(payload).digest())
    path = parent / version.hexdigest()[:20]
    if path.is_symlink():
        raise Problem("報告路徑異常。")
    if path.exists():
        if any((path / name).is_symlink() or (path / name).read_bytes() != payload
               for name, payload in files.items()):
            raise Problem("既有報告曾修改，請先移至私人備份目錄。")
        return path
    temp = Path(tempfile.mkdtemp(dir=parent))
    try:
        for name, payload in files.items():
            (temp / name).write_bytes(payload)
        temp.rename(path)
    finally:
        if temp.exists():
            shutil.rmtree(temp)
    return path
