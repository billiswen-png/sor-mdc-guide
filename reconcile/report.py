"""只能從一個通過驗證的完整批次產生報表。CSV 永遠不追加。"""

from collections import Counter, defaultdict
import csv
from decimal import Decimal, localcontext
from hashlib import sha256
from io import StringIO
from pathlib import Path
import shutil
import tempfile

from live.common import Problem
from live.foreign import clean
from .book import COLUMNS

GROUP = ("EXH", "COMNO", "COMTYPE", "CURRENCY")
MONEY = ("OSPRTLOS", "FEE", "TAX", "NETRTLOS")
TOTALS = ("OSQTY", *MONEY)
PERIOD = ("START", "END")
STATEMENT = (*PERIOD, *GROUP, *TOTALS)
CHECK = ("CALC_NET", "NET_DIFF")
WARN = {"MISSING_COST", "NET_DIFF", "CHECK_REPEAT"}
HEAD = ("PART", *PERIOD, "LINE", *COLUMNS, *CHECK, "FLAGS")


def money(values):
    if any(values.get(k, "") == "" for k in MONEY):
        return {}, "MISSING_COST"
    gross, fee, tax, net = (Decimal(values[k]) for k in MONEY)
    calc = gross - fee - tax
    return {"CALC_NET": format(calc, "f"), "NET_DIFF": format(net - calc, "f")}, (
        "NET_DIFF" if net != calc else "")


def identify(row):
    # 不使用顯示順序、資料日或查詢時間。委託指紋也不能單獨代表一次成交。
    return tuple(row.get(k, "") for k in (*COLUMNS, "REF") if k not in ("ORDDT", "QTIME"))


def details(book):
    repeats = Counter(identify(r) for _, _, rows in book.done for r in rows)
    for index, ((start, end), (_, _, rows)) in enumerate(zip(book.plan, book.done, strict=True), 1):
        for line, row in enumerate(rows, 1):
            fields = {k: row.get(k, "") for k in COLUMNS}
            computed, issue = money(fields)
            flags = [issue] if issue else []
            if repeats[identify(row)] > 1:
                flags.append("CHECK_REPEAT")
            if not start <= row["OSTRDDT"] <= end:
                flags.append("CLOSE_OUTSIDE")
            if row["OSTRDDT"] < row["TRDDT"]:
                flags.append("DATE_ORDER")
            if not row.get("ORDDT"):
                flags.append("NO_ORDDT")
            elif not start <= row["ORDDT"] <= end:
                flags.append("DATA_OUTSIDE")
            yield dict(PART=index, START=start, END=end, LINE=line,
                       **fields, **computed, FLAGS="|".join(flags) or "OK")


def group(rows, keys):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in keys)].append(row)
    for key, members in sorted(groups.items()):
        flags = {f for r in members for f in r["FLAGS"].split("|")} - {"OK"}
        result = dict(zip(keys, key), ROWS=len(members), FLAGS="|".join(sorted(flags)) or "OK")
        if "CHECK_REPEAT" not in flags:
            for k in TOTALS:
                if all(r[k] != "" for r in members):
                    result[k] = format(sum(Decimal(r[k]) for r in members), "f")
            result.update(money(result)[0])
        yield result


def parse_statement(file, period):
    """只接受本人已核對帳戶及基準日後整理的彙總，不猜測券商檔案格式。"""
    provided = {}
    with file.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        if reader.fieldnames != list(STATEMENT):
            raise Problem("請依 statement-template.csv 欄位與順序整理私人對帳單。")
        for n, row in enumerate(reader, 2):
            if (n > 10001 or None in row or None in row.values() or
                    (row["START"], row["END"]) != period):
                raise Problem("對帳單日期範圍、列長或列數不符。")
            key = tuple(row[k] for k in GROUP)
            for k in GROUP:
                if k == "COMTYPE" and not row[k]:
                    continue
                if not row[k] or row[k][0] in "=+-@" or clean(k, row[k]) != row[k]:
                    raise Problem("對帳單商品欄不符。")
            if key in provided:
                raise Problem("對帳單有重複分組，請先依同一商品及幣別彙整。")
            provided[key] = {k: clean(k, row[k]) for k in TOTALS}
    if not provided:
        raise Problem("對帳單沒有資料，不能以空白檔確認無交易。")
    return provided


def compare(products, provided):
    actual = {tuple(r[k] for k in GROUP): r for r in products}
    for key in sorted(actual.keys() | provided.keys()):
        a, b = actual.get(key), provided.get(key)
        result = dict(zip(GROUP, key))
        for k in TOTALS:
            if a and k in a:
                result["SOR_" + k] = a[k]
            if b:
                result["STATEMENT_" + k] = b[k]
        if not a or not b:
            state = "ONLY_STATEMENT" if not a else "ONLY_SOR"
        elif any(k not in a for k in TOTALS) or set(a["FLAGS"].split("|")) & WARN:
            state = "REVIEW"
        else:
            diff = {f"DIFF_{k}": Decimal(a[k]) - Decimal(b[k]) for k in TOTALS}
            state = "MISMATCH" if any(diff.values()) else "MATCH"
            result.update({k: format(v, "f") for k, v in diff.items()})
        yield dict(result, STATUS=state)


def as_csv(header, rows):
    content = StringIO(newline="")
    writer = csv.DictWriter(content, fieldnames=header)
    writer.writeheader()
    writer.writerows(rows)
    return content.getvalue().encode("utf-8-sig")


def build(book, statement=None):
    if book.remaining:
        raise Problem("仍有分段未完成，拒絕產生整期合計。請核對後續傳。")
    period = (book.plan[0][0], book.plan[-1][1])
    parts = [dict(PART=i, START=a, END=b, FETCHED=stamp, RESULT=status, ROWS=len(rows))
             for i, ((a, b), (stamp, status, rows)) in enumerate(zip(book.plan, book.done, strict=True), 1)]
    rows = list(details(book))
    products = list(group(rows, GROUP))
    files = {
        "segments.csv": as_csv(("PART", *PERIOD, "FETCHED", "RESULT", "ROWS"), parts),
        "details.csv": as_csv(HEAD, rows),
        "statement-template.csv": as_csv(STATEMENT, []),
    }
    for name, keys, data in (("products", GROUP, products), ("currencies", ("CURRENCY",), group(rows, ("CURRENCY",)))):
        files[name + ".csv"] = as_csv((*PERIOD, *keys, "ROWS", *TOTALS, *CHECK, "FLAGS"),
                                      (dict(r, START=period[0], END=period[1]) for r in data))
    status = "NO_RECORDS" if not rows else "ARITHMETIC_OK"
    if any(set(row["FLAGS"].split("|")) & WARN for row in rows):
        status = "REVIEW"
    if statement is not None:
        if statement.resolve().is_relative_to((book.path / "exports").resolve()):
            raise Problem("請在輸出目錄外整理獨立對帳單，不要回填程式自己的彙總。")
        comparison = list(compare(products, parse_statement(statement, period)))
        cols = [prefix + k for k in TOTALS for prefix in ("SOR_", "STATEMENT_", "DIFF_")]
        files["comparison.csv"] = as_csv((*PERIOD, *GROUP, *cols, "STATUS"),
                                         (dict(r, START=period[0], END=period[1]) for r in comparison))
        status = "TOTALS_MATCH" if all(r["STATUS"] == "MATCH" for r in comparison) else "REVIEW"
    return files, status, any("CLOSE_OUTSIDE" in r["FLAGS"] or "DATE_ORDER" in r["FLAGS"] for r in rows)


def export(book, statement=None):
    # SDK 允許的每欄最長 25 位整數與 12 位小數，另留批次加總進位空間。
    with localcontext() as ctx:
        ctx.prec = 64
        files, status, dates = build(book, statement)
    root = book.path / "exports"
    root.mkdir(mode=0o700, exist_ok=True)
    version = sha256()
    for name, data in sorted(files.items()):
        version.update(name.encode())
        version.update(sha256(data).digest())
    path = root / version.hexdigest()[:20]
    if path.is_symlink():
        raise Problem("輸出路徑異常。")
    if path.exists():
        if any((path / name).is_symlink() or (path / name).read_bytes() != data for name, data in files.items()):
            raise Problem("既有 CSV 與批次不符。先移走改動過的輸出目錄再重新產生。")
    else:
        temp = Path(tempfile.mkdtemp(dir=root))
        try:
            for name, data in files.items():
                (temp / name).write_bytes(data)
            temp.rename(path)
        finally:
            if temp.exists():
                shutil.rmtree(temp)
    print(status, "| CSV", path)
    if dates:
        print("DATE_REVIEW | 成交與平倉日期有跨段或次序差異。保留原欄位，請核對報表日。")
    if any(s == "ZERO_ROWS" for _, s, _ in book.done):
        print("ZERO_ROWS | 有明示零列的區間，請另核對。合計只涵蓋已回傳的明細。")
    if statement is None:
        print("尚未核對獨立對帳單。")
    return 0 if status in {"TOTALS_MATCH", "ARITHMETIC_OK"} else 3
