"""第 11D 課。只開啟本機快照與獨立帳單，不呼叫 SOR 或 MDC。"""

from collections import Counter
from contextlib import ExitStack
from datetime import timedelta
from decimal import localcontext
from pathlib import Path

from live.common import Problem
from live.foreign import calendar_day
from .book import snapshot
from .matching import Entry, partition, summarize
from .report import GROUP
from .statement import read_statement, check_accounts, normal_row


def add_commands(actions):
    for mode, goal in (("inspect", "檢視帳單欄位，不印資料值"), ("preflight", "只檢查本機 QHOIF"),
                       ("audit", "以獨立帳單核對每筆 QHOIF")):
        p = actions.add_parser(mode, help=goal, allow_abbrev=False)
        if mode != "inspect":
            p.add_argument("--out", type=Path, required=True, help="第 11C 課 QHOIF 批次根目錄")
            p.add_argument("--also", type=Path, action="append", default=[], help="同一帳戶不重疊的其他批次，可重複")
            p.add_argument("--basis", choices=("close", "trade"), required=True,
                           help="對帳期間依 OSTRDDT 平倉日或 TRDDT 成交日選取")
            p.add_argument("--start-date", required=True, help="對帳起日 YYYY-MM-DD，含當日")
            p.add_argument("--end-date", required=True, help="對帳迄日 YYYY-MM-DD，含當日")
        if mode == "preflight":
            continue
        p.add_argument("--statement", type=Path, required=True, action="append",
                       help="獨立帳務明細 CSV、TSV 或 XLSX。多檔請重複此參數")
        p.add_argument("--mapping", type=Path, help="本機欄位與代碼 JSON")
        p.add_argument("--header-row", type=int, help="表頭列，從 1 起算，預設檢查前 80 列")
        p.add_argument("--last-row", type=int, help="最後一筆明細列號，含此列")
        p.add_argument("--sheet", help="Excel 工作表完整名稱，多工作表必填")
        p.add_argument("--encoding", choices=("auto", "cp950", "utf-8", "utf-16"), default="auto")
        p.add_argument("--separator", choices=("auto", "comma", "tab", "semicolon"), default="auto")
        if mode == "audit":
            p.add_argument("--confirm-account", action="store_true", required=True,
                           help="已自行確認獨立帳單與 QHOIF 為相同帳戶和子帳")
            p.add_argument("--confirm-coverage", action="store_true",
                           help="已獨立核對期初部位、日期口徑與跨月來源完整性")


def imported(args):
    if (not 1 <= len(args.statement) <= 12 or
            any(v is not None and v < 1 for v in (args.header_row, args.last_row))):
        raise Problem("一次 1 至 12 份帳單，表頭與最後一列需為正整數。")
    found = set()
    items = []
    count = 0
    for n, path in enumerate(args.statement, 1):
        item = read_statement(path, args, n)
        digest = item.metadata["sha256"]
        if digest in found:
            raise Problem("同一份帳單被重複匯入，請移除重複檔案。")
        found.add(digest)
        items.append(item)
        count += len(item.entries) + len(item.issues)
        if count > 50000:
            raise Problem("帳單合計超過 50,000 列，請分開核對。")
    return items


def inspect_files(items):
    review = False
    for i in items:
        m = i.metadata
        print(m["file"], m["format"], "表頭列", m["header"], "工作表序號", m["sheet"] or "—",
              "日期系統", m["epoch"] or "—")
        print(" | ".join(f"{v}={k}" for k, v in m["columns"].items()))
        if m["missing"]:
            print("缺少必要欄", " ".join(m["missing"]))
            review = True
            continue
        print("可讀", m["valid"], "待修正", m["invalid"])
        for row, why in i.issues[:12]:
            print(row, why)
        if not i.entries or i.issues:
            review = True
        incomplete = sorted({k for _, r in i.entries for k in
                             ("TRDPRC", "OSTRDPRC", "OSPRTLOS", "FEE", "TAX", "NETRTLOS") if not r[k]})
        if incomplete:
            print("缺值", " ".join(incomplete))
            review = True
    if len(set().union(*(i.accounts for i in items))) > 1:
        print("帳戶標記不一致，請先分檔。")
        review = True
    print("僅檢視匯入格式，未核對 QHOIF。")
    return 3 if review else 0


def source_rows(books):
    rows, cover, sections, warnings = [], [], [], []
    if len({book.owner for book in books}) != 1 or any(book.remaining or not book.owner for book in books):
        raise Problem("需要同一帳戶且全部完成的批次。")
    for i, book in enumerate(books, 1):
        start, end = book.plan[0][0], book.plan[-1][1]
        cover.append((start, end))
        for j, ((a, b), (stamp, code, values)) in enumerate(zip(book.plan, book.done, strict=True), 1):
            sections.append(dict(BATCH=f"Q{i}", PART=j, START=a, END=b, FETCHED=stamp,
                                 RESULT=code, ROWS=len(values)))
            for line, item in enumerate(values, 1):
                normalized, invalid = normal_row(item)
                if invalid:
                    raise Problem(f"Q{i}:{j}:{line} 無法正規化，請先查核 " + ", ".join(invalid))
                rows.append((f"Q{i}:{j}:{line}", normalized))
                if len(rows) > 50000:
                    raise Problem("QHOIF 合計超過 50,000 列，請分開核對。")
    cover.sort()
    for (_, b), (c, _) in zip(cover, cover[1:]):
        if b >= c:
            raise Problem("QHOIF 批次日期重疊。請先比較整段與分段，僅選其中一份。")
        if calendar_day(c) - calendar_day(b) != timedelta(days=1):
            warnings.append("SEGMENT_GAP")
    return rows, cover, sections, warnings


def compute(args, books, inputs):
    pre = args.mode == "preflight"
    period = (args.start_date, args.end_date)
    if calendar_day(period[0]) > calendar_day(period[1]):
        raise Problem("對帳起日不可晚於迄日。")
    if not pre and (not inputs or not args.confirm_account):
        raise Problem("請先核對獨立帳單上的帳戶與子帳。")
    account = "NOT_IMPORTED" if pre else check_accounts(inputs, books[0])
    qraw, coverage, sections, blocks = source_rows(books)
    for item in inputs:
        if item.metadata["missing"]:
            raise Problem(item.metadata["file"] + " 缺少必要欄 " + ", ".join(item.metadata["missing"])
                          + "。請先執行 inspect。")
    basis = "TRDDT" if args.basis == "trade" else "OSTRDDT"
    if period[0] < coverage[0][0] or period[1] > coverage[-1][1]:
        blocks.append("SHORT_WINDOW")
    if not pre and not args.confirm_coverage:
        blocks.append("UNCONFIRMED_RANGE")
    if not pre and any(not x.entries for x in inputs):
        blocks.append("EMPTY_INPUT")
    issues = [dict(LOC=loc, FIELDS=bad) for x in inputs for loc, bad in x.issues]
    if issues:
        blocks.append("INVALID_ROWS")

    def select(pairs):
        return [Entry(loc, row, period[0] <= row[basis] <= period[1]) for loc, row in pairs]

    left = select(qraw)
    right = select(pair for item in inputs for pair in item.entries)
    if not any(r.inside for r in left) or not pre and not any(r.inside for r in right):
        blocks.append("NO_ROWS")
    records = partition(left, right, coverage, pre)
    counts = Counter(row["STATUS"] for row in records)
    flags = Counter(flag for row in records for key in ("Q_FLAGS", "S_FLAGS")
                    for flag in row.get(key, "").split("|") if flag)
    exceptions = [r for r in records if r["STATUS"] not in ("MATCH", "OUTSIDE") and (
        not pre or set(r.get("Q_FLAGS", "").split("|")) - {"", "CROSS_MONTH"})]
    outcome = "PRECHECK_ONLY" if pre else "REVIEW" if blocks or exceptions else "ROWS_MATCH"
    meta = dict(version=1, status=outcome, account=account, basis=basis, period=period,
                limits=sorted(set(blocks)), segments=sections, inputs=[i.metadata for i in inputs],
                confirmation=bool(not pre and args.confirm_coverage),
                rows={"Q": len(left), "S": len(right)}, in_scope={"Q": sum(r.inside for r in left),
                "S": sum(r.inside for r in right)}, states=dict(counts), flags=dict(flags),
                issues=len(issues), exceptions=len(exceptions))
    return dict(meta=meta, records=records, exceptions=exceptions, invalid=issues,
                products=list(summarize(left, right, GROUP, pre)),
                currencies=list(summarize(left, right, ("CURRENCY",), pre)))


def run_local(args):
    from .audit_output import save
    with localcontext() as context, ExitStack() as stack:
        context.prec = 64
        inputs = [] if args.mode == "preflight" else imported(args)
        if args.mode == "inspect":
            return inspect_files(inputs)
        paths = [p.expanduser().resolve() for p in (args.out, *args.also)]
        if len(paths) > 12 or len(set(paths)) != len(paths):
            raise Problem("最多 12 份不同批次，不得重複。")
        if any(p.expanduser().resolve().is_relative_to(batch / name)
               for p in getattr(args, "statement", []) for batch in paths for name in ("exports", "audits")):
            raise Problem("請使用獨立對帳單，不可使用批次匯出檔。")
        books = [stack.enter_context(snapshot(p)) for p in paths]
        results = compute(args, books, inputs)
        target = save(paths[0], results)
        meta = results["meta"]
        print(meta["status"], "|", target / "report.html")
        print("待查紀錄", meta["exceptions"], "來源格式異常", meta["issues"], "｜本機核對，電文 0 次。")
        if meta["limits"]:
            print("範圍與資料提醒", " ".join(meta["limits"]))
        if args.mode == "preflight":
            print("只核對 QHOIF，尚未匯入獨立帳單。")
        return 3 if meta["status"] == "REVIEW" or meta["limits"] or meta["exceptions"] else 0
