"""國外帳務回覆的結構檢查。python -m live.diagnose 只跑合成範例，不讀取 SDK 或帳戶。"""

from dataclasses import dataclass, field
import re

from .common import Problem
from .foreign import Filters
from .records import project, raw_table


GUIDE = {
    "ZERO_ROWS": "單一 records 的兩份 RowCount 都是 0。只確認本次回覆零列，請核對私人報表。",
    "EMPTY_TABLE": "回覆缺少可交叉核對的零列證據。請確認表格、日期和作業權限。",
    "ACCESS_HINT": "回覆有權限相關提示。停止重送，確認該帳戶及作業是否開放。",
    "INPUT_HINT": "回覆有參數相關提示。請核對作業、帳戶、子帳及日期格式。",
    "SERVICE_MESSAGE": "回覆含訊息或錯誤狀態。停止自動處理，向券商核對。",
    "COUNT_MISMATCH": "宣告筆數、SDK 或原始資料列不一致，整批不採用。",
    "SCHEMA_MISMATCH": "表格、表頭或屬性格式不符，請核對 SDK 與作業版本。",
    "ROW_REJECTED": "無法確認作業、帳戶、必要欄位或資料格式，整批不採用。",
    "DATE_MISMATCH": "歷史沖銷的日期和查詢範圍無法核對，或兩種讀法日期不一致。整批不採用。",
    "PARSED": "已收到可解析的資料列，仍須與私人報表比對。",
}
DATES = ("TRDDT", "OSTRDDT", "ORDDT")
MESSAGE = {b"MSG", b"MESSAGE", b"ERRMSG", b"ERROR", b"ERRORMSG", b"ERRORMESSAGE", b"RETMSG"}
CODES = {b"ERRCODE", b"ERRORCODE", b"RETCODE", b"CODE", b"RC", b"STATUS"}


@dataclass(frozen=True)
class Outcome:
    code: str
    sdk_count: int | None = None
    raw_count: int | None = None
    sdk_rows: int | None = None
    raw_rows: int | None = None
    header: bool | None = None
    values: list | None = field(default=None, repr=False)
    scope: tuple[str, ...] = ()

    def date_summary(self):
        return " ".join(f"{k}={state}" for k, state in zip(DATES, self.scope))

    @property
    def review_dates(self):
        return self.code == "PARSED" and bool(self.scope) and self.scope[:2] != ("in", "in")

    def summary(self):
        def label(n):
            return "NA" if n is None else ("0" if n == 0 else "present")
        header = "NA" if self.header is None else ("yes" if self.header else "no")
        return (f"{self.code} | SDK.RowCount={label(self.sdk_count)} RAW.RowCount={label(self.raw_count)} "
                f"SDK.rows={label(self.sdk_rows)} RAW.rows={label(self.raw_rows)} "
                f"RAW.header={header} {self.date_summary()}").rstrip()


class Reject(Exception):
    """只能傳遞固定分類，不帶入原始值。"""


def hint(value):
    """只分類明示的文字線索。錯誤碼不套用猜測的業務語意。"""
    for enc in ("utf-8", "cp950"):
        try:
            s = value.decode(enc).upper()
        except UnicodeError:
            continue
        if any(k in s for k in ("無權限", "權限不足", "未授權", "無查詢權", "拒絕存取",
                                  "ACCESS DENIED", "PERMISSION DENIED", "NOT AUTHORIZED")):
            return "ACCESS_HINT"
        if any(k in s for k in ("參數錯誤", "日期錯誤", "格式錯誤", "日期格式不符", "缺少參數",
                                  "INVALID PARAMETER", "INVALID DATE", "MISSING PARAMETER")):
            return "INPUT_HINT"
    return "SERVICE_MESSAGE"


def flags(items):
    for key, value in items.items():
        if key in MESSAGE and value.strip():
            raise Reject(hint(value))
    for key, value in items.items():
        if key in CODES and value.strip().strip(b"0"):
            raise Reject("SERVICE_MESSAGE")


def properties(data):
    """解析 SDK ToString 與原文表格屬性。欄位屬性不代表表格屬性。"""
    if not isinstance(data, bytes) or len(data) > 8192:
        raise Reject("SCHEMA_MISMATCH")
    pairs = {}
    for token in re.split(rb"[\x01\x04]", data):
        if not token:
            continue
        key, sep, value = token.partition(b"=")
        key = key.upper()
        if not sep or key in pairs or not re.fullmatch(rb"[A-Z_][A-Z_0-9]{0,63}", key):
            raise Reject("SCHEMA_MISMATCH")
        pairs[key] = value
    flags(pairs)
    if pairs.keys() - MESSAGE - CODES - {b"ROWCOUNT"}:
        raise Reject("SCHEMA_MISMATCH")
    if b"ROWCOUNT" not in pairs:
        return None
    count = pairs[b"ROWCOUNT"].strip()
    if not re.fullmatch(rb"[0-9]{1,8}", count) or int(count) > 10000:
        raise Reject("SCHEMA_MISMATCH")
    return int(count)


def inspect_raw(raw):
    """只讀單一 records 的表頭與列數。沒有表頭的資料不得猜測為有效明細。"""
    if not raw:
        return None, None, ()
    if not isinstance(raw, bytes) or len(raw) > 2_000_000:
        raise Reject("SCHEMA_MISMATCH")
    declared, names, rows = None, (), 0
    named = False
    lines = raw.split(b"\n")
    if lines[0].strip().lower() in (b"big5", b"utf8", b"utf-8", b""):
        lines = lines[1:]
    for line in lines:
        line = line.removesuffix(b"\r")
        if not line:
            continue
        if line.startswith(b"\x02"):
            # Socket 範例用 EOT 連接表名與屬性。SDK ToString 則以 SOH 分隔。
            parts = re.split(rb"[\x04\x01]", line[1:], maxsplit=1)
            name, attributes = parts[0], parts[1] if len(parts) == 2 else b""
            if named or names or name.lower() != b"records":
                raise Reject("SCHEMA_MISMATCH")
            named, declared = True, properties(attributes)
        elif line.startswith(b"\x03"):
            cols = line[1:].split(b"\x01")
            if names or not 1 <= len(cols) <= 256:
                raise Reject("SCHEMA_MISMATCH")
            names = tuple(c.partition(b"\x04")[0].upper() for c in cols)
            if len(set(names)) != len(names) or not all(re.fullmatch(rb"[A-Z_][A-Z_0-9]{0,63}", c) for c in names):
                raise Reject("SCHEMA_MISMATCH")
        elif not names:
            raise Reject(hint(line))
        else:
            cells = line.split(b"\x01")
            if (len(cells) != len(names) or rows >= 10000
                    or any(ch in line for ch in (b"\x02", b"\x03", b"\x00"))):
                raise Reject("SCHEMA_MISMATCH")
            flags(dict(zip(names, cells)))
            rows += 1
    if not (names or named):
        raise Reject("SCHEMA_MISMATCH")
    return declared, rows, names


def date_scope(values, filters):
    """只比較經過日期校驗的 YYYY-MM-DD。ORDDT 供參考，絕不用來替代成交日。"""
    def classify(key):
        if any(not r.get(key) for r in values):
            return "NA"
        inside = {filters.start <= r[key] <= filters.end for r in values}
        return "mixed" if len(inside) > 1 else ("in" if True in inside else "out")
    return tuple(classify(key) for key in DATES)


def assess(task, account, filters, *, tables, attributes, columns, records, raw, names=None):
    """SDK 缺表時才允許由單表原文取得資料。明示空表和有資料的原文衝突時停止。"""
    sdk_n = raw_n = raw_rows = None
    sdk_rows = None if records is None else len(records)
    headers = ()
    scope = ()

    def result(code, values=None):
        header = None if raw_rows is None else bool(headers)
        return Outcome(code, sdk_n, raw_n, sdk_rows, raw_rows, header, values, scope)

    try:
        if (tables not in (0, 1) or (tables == 1) != (records is not None)
                or columns < 0 or columns > 256 or (sdk_rows and not columns)):
            raise Reject("SCHEMA_MISMATCH")
        sdk_n = properties(attributes)
        raw_n, raw_rows, headers = inspect_raw(raw)
        if records:
            for row in records:
                flags({k.encode("ascii"): v or b"" for k, v in row.items()})
        counts = {n for n in (sdk_n, raw_n, sdk_rows, raw_rows) if n is not None}
        if len(counts) > 1:
            raise Reject("COUNT_MISMATCH")
        if tables and raw_rows is not None and len(headers) != columns:
            raise Reject("SCHEMA_MISMATCH")
        if tables and headers and names is not None and {k.decode("ascii") for k in headers} != set(names):
            raise Reject("SCHEMA_MISMATCH")
        if raw_rows == 0 and (MESSAGE | CODES).intersection(headers):
            raise Reject("SCHEMA_MISMATCH")
        if sdk_rows == raw_rows == sdk_n == raw_n == 0:
            return result("ZERO_ROWS")
        if not counts or counts == {0}:
            return result("EMPTY_TABLE")
        if not tables:
            records = raw_table(raw, field_properties=True)
        values = project(records, task, account, filters)
        if task == "QHOIF":
            if tables and raw_rows:
                original = raw_table(raw, field_properties=True)
                for left, right in zip(records, original, strict=True):
                    if any((left.get(k) or b"").strip() != (right.get(k) or b"").strip() for k in DATES):
                        return result("DATE_MISMATCH")
            scope = date_scope(values, filters)
            if "in" not in scope[:2]:
                return result("DATE_MISMATCH")
        return result("PARSED", values)
    except Reject as issue:
        return result(issue.args[0])
    except (Problem, UnicodeError):
        return result("ROW_REJECTED")


def examples():
    from .foreign_demo import ACCOUNT, DATES as PERIOD, sample

    def case(props, *, declared=None):
        original = props if declared is None else declared
        return assess("QINVF", ACCOUNT, Filters(), tables=1, attributes=props,
                      columns=0, records=[],
                      raw=b"big5\n\x02records\x04" + original.replace(b"\x01", b"\x04") + b"\n")

    yield case(b"RowCount=0")
    yield case(b"")
    yield case(b"RowCount=0\x01ErrMsg=" + "未授權".encode("cp950"))
    yield case(b"RowCount=0\x01MSG=Invalid date")
    yield case(b"RowCount=0\x01ErrCode=17")
    yield case(b"RowCount=0", declared=b"RowCount=1")
    yield case(b"RowCount=0\x01ROWCOUNT=0")
    for label in ("missing", "outside", "split"):
        task = "QINVF" if label == "missing" else "QHOIF"
        row = sample(task)
        if label == "missing":
            row.pop("ACNO")
        else:
            row.update(OSTRDDT=b"2025/12/31", ORDDT=b"2026/01/08")
            if label == "outside":
                row.update(TRDDT=b"2026/01/01")
        raw = (b"big5\n\x02records\x04RowCount=1\n\x03" + b"\x01".join(k.encode() for k in row)
               + b"\n" + b"\x01".join(row.values()) + b"\n")
        yield assess(task, ACCOUNT, PERIOD if task == "QHOIF" else Filters(), tables=1,
                     attributes=b"\x01RowCount=1", columns=len(row), records=[row], raw=raw)


def main():
    print("OFFLINE | 十組合成回覆。未登入，電文 0 次。")
    for case in examples():
        print(case.summary())
        print("  " + GUIDE[case.code])
        if case.review_dates:
            print("  DATE_REVIEW | 成交日期和平倉成交日範圍不同。")


if __name__ == "__main__":
    main()
