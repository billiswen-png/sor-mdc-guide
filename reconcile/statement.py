"""本機對帳單欄位辨識與逐列正規化。不以金額或帳號猜欄位。"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
import hmac
import json
import re
import unicodedata

from live.common import Problem
from live.foreign import clean
from .reader import MAX_FILE, BAD, letter, number, read_grid
from .report import MONEY

ALIASES = {
    "TRDDT": "成交日期 成交日 原成交日期 原成交日 開倉日 開倉日期 新倉日期",
    "OSTRDDT": "平倉成交日 平倉成交日期 平倉日 平倉日期 沖銷日期 沖銷日",
    "EXH": "交易所 交易所代碼 EXG",
    "COMNO": "商品代碼 商品代號 商品編號",
    "COMTYPE": "商品類別 商品種類 商品別",
    "COMYM": "商品月份 商品年月 合約月份 合約年月 契約月份 契約年月 到期月份",
    "CURRENCY": "幣別 原幣別 幣別代碼 交易幣別",
    "BS": "買賣別 買賣 原買賣別 原成交買賣別 開倉買賣別",
    "OSQTY": "平倉口數 沖銷口數 沖銷量 平倉數量 平倉量",
    "TRDPRC": "成交價 成交價格 原成交價 開倉價 開倉成交價",
    "OSTRDPRC": "平倉成交價 平倉價 平倉價格 沖銷價",
    "OSPRTLOS": "平倉損益 沖銷損益 毛損益 已實現毛損益",
    "FEE": "手續費 手續費合計 交易手續費",
    "TAX": "稅額 交易稅 期交稅 期貨交易稅",
    "NETRTLOS": "淨損益 已實現淨損益 平倉淨損益 沖銷淨損益 稅後損益",
    "CALLPUT": "買賣權 買賣權別 CP",
    "STKPRC": "履約價 履約價格",
    "ACNO": "帳號 帳戶號碼 期貨帳號 交易帳號 IVAC",
    "BKNO": "期貨商代號 券商代碼",
    "SUBAC": "子帳 子帳號 子帳戶",
}
IDENTITY = ("EXH", "COMNO", "COMTYPE", "COMYM", "CALLPUT", "STKPRC", "CURRENCY", "BS")
DATES = ("TRDDT", "OSTRDDT")
PRICES = ("TRDPRC", "OSTRDPRC")
ECON = (*IDENTITY, *DATES, "OSQTY", *PRICES, *MONEY)
REQUIRED = set(IDENTITY + DATES + ("OSQTY", "FEE", "TAX", "NETRTLOS")) - {"CALLPUT", "STKPRC"}
PRIVATE = ("BKNO", "ACNO", "SUBAC")
ENUMS = {
    "BS": {"買": "B", "買進": "B", "買入": "B", "賣": "S", "賣出": "S", "BUY": "B", "SELL": "S"},
    "COMTYPE": {"期貨": "0", "選擇權": "1", "F": "0", "O": "1"},
    "CALLPUT": {"買權": "C", "賣權": "P", "CALL": "C", "PUT": "P"},
    "CURRENCY": {"美元": "USD", "美金": "USD", "日圓": "JPY", "日元": "JPY",
                 "港幣": "HKD", "歐元": "EUR", "英鎊": "GBP", "澳幣": "AUD"},
}
MISSING = {"", "--", "—", "-", "N/A"}


def text(raw):
    return unicodedata.normalize("NFKC", raw).strip()


def label(s):
    return re.sub(r"[\s_]+", "", text(s)).upper()


LOOKUP = {label(a): k for k, names in ALIASES.items() for a in (k, *names.split())}


@dataclass
class Import:
    columns: dict
    entries: list
    issues: list
    metadata: dict
    accounts: set


def config(path):
    def unique(items):
        if len(dict(items)) != len(items):
            raise Problem("對應檔有重複的欄位設定。")
        return dict(items)
    if not path:
        return {}, {}, []
    path = path.expanduser()
    if path.stat().st_size > 64000:
        raise Problem("欄位對應檔過大。")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    except ValueError:
        raise Problem("對應檔須為 UTF-8 JSON。") from None
    if not isinstance(data, dict) or set(data) - {"columns", "values", "negate"}:
        raise Problem("對應檔只支援 columns、values、negate。")
    cols, mapping, invert = data.get("columns", {}), data.get("values", {}), data.get("negate", [])
    if (not isinstance(cols, dict) or set(cols) - ALIASES.keys() or
            not isinstance(mapping, dict) or set(mapping) - set(IDENTITY) or
            not isinstance(invert, list) or any(k not in ("FEE", "TAX") for k in invert)):
        raise Problem("對應檔欄位或型別無效。")
    for rules in mapping.values():
        if not isinstance(rules, dict) or any(not isinstance(v, str) or not text(k) or not text(v)
                                              for k, v in rules.items()):
            raise Problem("請以非空文字設定代碼對照。")
    return {k: number(v) for k, v in cols.items()}, mapping, invert


def columns(grid, args, explicit):
    choices = []
    for n, row in grid.rows:
        if args.header_row and n != args.header_row:
            continue
        if not args.header_row and n > 80:
            break
        names = [label(x) for x in row]
        if ({"PART", "LINE", "FLAGS"} <= set(names) or
                {"CALCNET", "NETDIFF"} <= set(names) or {"QLOC", "SLOC", "STATUS"} <= set(names)):
            raise Problem("偵測到教材匯出檔。請使用獨立取得的對帳單，勿以 QHOIF 自我核對。")
        guessed, conflicts = {}, set()
        for i, name in enumerate(names, 1):
            k = LOOKUP.get(name)
            if k and k not in explicit:
                if k in guessed:
                    conflicts.add(k)
                guessed[k] = i
        if args.header_row or len(guessed) >= 3:
            choices.append((len(guessed), n, guessed, conflicts, row))
    if not choices:
        raise Problem("無法確定表頭。請指定 --header-row 並檢查工作表、分隔符和欄位對應。")
    if len(choices) > 1:
        raise Problem("偵測到多個可能的表頭。請先確認明細區，使用 --header-row 和 --last-row 指定範圍。")
    _, n, cols, conflicts, header = choices[0]
    if conflicts:
        raise Problem("多欄對應到 " + ", ".join(sorted(conflicts)) + "，請用 --mapping 明確指定欄號。")
    cols.update(explicit)
    if (len(set(cols.values())) != len(cols) or any(v > len(header) for v in cols.values())
            or not cols or not any(text(value) for value in header)):
        raise Problem("對應的欄號重複、超過表頭寬度或未選到表頭。")
    if args.last_row is not None and args.last_row <= n:
        raise Problem("最後資料列需晚於表頭。")
    return n, cols, len(header)


def day(raw, epoch, numeric):
    # 只在日期欄解讀 Excel 序號，時間小數不偷偷捨去。
    if numeric and epoch and re.fullmatch(r"\d{1,5}(?:\.0+)?", raw):
        serial = int(Decimal(raw))
        if epoch == 1900 and serial == 60:
            raise ValueError
        origin = date(1904, 1, 1) if epoch == 1904 else date(1899, 12, 31 if serial < 60 else 30)
        result = origin + timedelta(days=serial)
    else:
        raw = re.sub(r"(?:T| )00:00:00(?:\.0+)?$", "", raw)
        raw = raw.replace("年", "/").replace("月", "/").removesuffix("日").removeprefix("民國")
        match = re.fullmatch(r"(\d{3,4})[-/.](\d{1,2})[-/.](\d{1,2})", raw)
        if not match:
            match = re.fullmatch(r"(\d{3,4})(\d\d)(\d\d)", raw)
        if not match:
            raise ValueError
        y, m, d = match.groups()
        result = date(int(y) + (1911 if len(y) == 3 else 0), int(m), int(d))
    if not 1900 <= result.year <= 2100:
        raise ValueError
    return result.isoformat()


def amount(raw, numeric):
    if raw.startswith("(") and raw.endswith(")"):
        if raw[1:2] in ("+", "-"):
            raise ValueError
        raw = "-" + raw[1:-1]
    if numeric and re.fullmatch(r"[+-]?\d{1,25}(?:\.\d{1,24})?[Ee][+-]?\d{1,2}", raw):
        raw = format(Decimal(raw), "f")
    if not re.fullmatch(r"[+-]?(?:\d{1,25}|\d{1,3}(?:,\d{3}){1,8})(?:\.\d{1,12})?", raw):
        raise ValueError
    val = Decimal(raw.replace(",", ""))
    digits = format(val, "f")
    return "0" if not val else digits.rstrip("0").rstrip(".") if "." in digits else digits


def normalize(key, raw, epoch, mapping, negate):
    if raw == BAD:
        raise ValueError
    numeric = raw.startswith("\x00N")
    value = text(raw[2:] if numeric else raw)
    if len(value) > 128:
        raise ValueError
    value = text(mapping.get(key, {}).get(value, value))
    if value.upper() in MISSING:
        if key in (*PRICES, *MONEY, "CALLPUT", "STKPRC", "COMTYPE"):
            return ""
        raise ValueError
    if key in DATES:
        return day(re.sub(r"\.0+$", "", value) if numeric else value, epoch, numeric)
    if key in (*PRICES, *MONEY, "OSQTY", "STKPRC"):
        value = amount(value, numeric)
        if key in negate and Decimal(value):
            value = value[1:] if value.startswith("-") else "-" + value
        if key == "OSQTY" and (not value.isdecimal() or int(value) <= 0):
            raise ValueError
    elif key == "COMYM":
        value = re.sub(r"\.0+$", "", value) if numeric else value
        value = re.sub(r"^(\d{4})[-/]?(\d{2})$", r"\1\2", value)
    elif key in ("EXH", "COMNO"):
        if numeric or value[0] in "=+-@":
            raise ValueError
    else:
        if numeric and key == "COMTYPE":
            value = re.sub(r"\.0+$", "", value)
        value = ENUMS.get(key, {}).get(value.upper(), value.upper())
    return clean(key, value)


def normal_row(row, epoch=0, mapping=None, negate=()):
    values, invalid = {}, []
    for k in ECON:
        try:
            values[k] = normalize(k, row.get(k, ""), epoch, mapping or {}, negate)
            if k in ("CALLPUT", "STKPRC") and values.get("COMTYPE") == "0":
                # 期貨可有空白或零履約價。若有買賣權別或非零履約價，先回查商品類別。
                if values[k] not in ("", "0"):
                    raise ValueError
                values[k] = ""
            if (k == "COMTYPE" and not values[k]) or (
                    k in ("CALLPUT", "STKPRC") and values.get("COMTYPE") == "1" and not values[k]):
                raise ValueError
        except (ValueError, Problem):
            invalid.append(k)
    return values, invalid


def account(row):
    parts = []
    for key in PRIVATE:
        part = text(row.get(key, ""))
        if part.startswith("\x00") or len(part) > 96:
            raise Problem("帳戶欄含公式、數值或異常內容。請確認完整代碼及前導零，以文字匯入。")
        parts.append(part)
    return tuple(parts)


def read_statement(path, args, seq):
    path = path.expanduser()
    if not path.is_file() or path.stat().st_size > MAX_FILE:
        raise Problem("查無對帳單檔案或超過 16 MiB。")
    raw = path.read_bytes()
    grid = read_grid(path, raw, args)
    setup = config(args.mapping)
    explicit, mapping, invert = setup
    n, cols, width = columns(grid, args, explicit)
    missing = sorted(REQUIRED - cols.keys())
    meta = dict(file=f"S{seq}", sha256=sha256(raw).hexdigest(), format=grid.kind,
                sheet=grid.sheet, epoch=grid.epoch, header=n, last=args.last_row,
                columns={k: letter(i) for k, i in cols.items()}, missing=missing,
                mapping=sha256(json.dumps(setup, sort_keys=True).encode()).hexdigest(), negate=list(invert))
    entries, issues, accounts = [], [], set()
    if not missing:
        for line, cells in grid.rows:
            if line <= n or (args.last_row is not None and line > args.last_row) or not any(map(text, cells)):
                continue
            loc = f"S{seq}:{line}"
            if ((grid.kind.startswith("CSV/") and len(cells) != width)
                    or (len(cells) > width and any(map(text, cells[width:])))):
                issues.append((loc, "WIDTH"))
                continue
            row = {k: cells[i-1] if i <= len(cells) else "" for k, i in cols.items()}
            values, invalid = normal_row(row, grid.epoch, mapping, invert)
            if invalid:
                issues.append((loc, "|".join(invalid)))
            else:
                accounts.add(account(row))
                entries.append((loc, values))
    meta.update(valid=len(entries), invalid=len(issues))
    return Import(cols, entries, issues, meta, accounts)


def check_accounts(imports, book):
    """能比對完整欄位時才用本機帳戶指紋。報表不寫入任何識別值。"""
    signatures = set().union(*(item.accounts for item in imports))
    if len(signatures) > 1:
        raise Problem("帳單含不同帳戶標記，請先依同一帳戶及子帳分檔。")
    if not signatures:
        return "UNVERIFIED"
    broker, number_, sub = signatures.pop()
    if broker and number_ and all(re.fullmatch("[A-Za-z0-9]+", x) for x in (broker, number_)):
        data = b"account\0" + b"\0".join(v.encode() for v in (broker, number_, sub))
        if not hmac.compare_digest(hmac.new(book.key, data, "sha256").hexdigest(), book.owner):
            raise Problem("帳單完整帳戶欄與 QHOIF 批次不符。請核對券商代碼、帳號和子帳。")
        return "LOCAL_KEY"
    return "USER_CONFIRMED"
