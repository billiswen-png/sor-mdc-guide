"""唯讀作業的建立與回覆轉換。禁止把外部輸入拼成任意 SOR 訊息。"""

from dataclasses import dataclass
import re

from .common import Problem
from .usage import MAX_SEGMENTS
from .foreign import COLUMNS, FOREIGN, Filters, parameters, select, subaccount

DOMESTIC = {"QBal": "MCODE=NTX", "QINV": "QSUM=Y"}
TASKS = frozenset(DOMESTIC) | frozenset(FOREIGN)
_COLUMNS = {"ACNO", "BKNO", "IVAC", "SUBAC", "MCODE", "SYMB", "SIDE", "BALN",
            "OQTY", "TASKID", "MSG", "ERRMSG", "ERRCODE", "ERRORCODE"} | COLUMNS
_UNKNOWN = "UNKNOWN | 帳務回覆未通過檢查，請向券商核對。"


@dataclass(frozen=True, repr=False)
class Account:
    broker: str
    number: str
    sub: str

    def __repr__(self):
        return "<Account redacted>"

    def masked(self):
        suffix = " / 子帳末兩碼 " + self.sub[-2:] if self.sub else ""
        return "帳號末三碼 " + self.number[-3:] + suffix


def read_account(text):
    # 帳戶只能來自該次 Accs，禁止 SOH、換行、萬用字元和額外參數。
    if not re.fullmatch(r"[A-Za-z0-9]{1,16}-[A-Za-z0-9]{4,24}(?:-[A-Za-z0-9]{0,16})?", text):
        raise Problem("無法辨識登入帳戶格式。")
    return Account(*(text.split("-") + [""])[:3])


def request(account, task, seq, filters=Filters(), *, session=False):
    limit = MAX_SEGMENTS if task == "QHOIF" else (len(FOREIGN) if task in FOREIGN else 2)
    if session:
        limit = MAX_SEGMENTS  # 同一個唯讀工作階段每筆查詢使用不同 WorkID。
    if task not in TASKS or type(seq) is not int or not 1 <= seq <= limit:
        raise Problem("不支援此作業。")
    if read_account(f"{account.broker}-{account.number}-{account.sub}") != account:
        raise Problem("帳戶欄位不符。")
    parts = [f"-----{seq}", task]
    if task in FOREIGN:
        parts.extend(parameters(account, task, filters))
    else:
        filters.validate(task)
        parts.extend([f"bkno={account.broker}", f"ivac={account.number}",
                      f"subac={account.sub}", DOMESTIC[task]])
    return "\x01".join(parts).encode("ascii")


def raw_table(raw, *, field_properties=False):
    """部分封裝只提供 OrigResult。只辨認單一 ETX 表頭及等寬 SOH 欄位。"""
    if not raw or len(raw) > 2_000_000:
        raise Problem(_UNKNOWN)
    headers = None
    rows = []
    for line in raw.split(b"\n"):
        line = line.rstrip(b"\r")
        if not line:
            continue
        chunks = [cell.strip(b"\x02\x03") for cell in line.split(b"\x01")]
        if headers is None:
            if b"\x03" not in line or len(chunks) < 2:
                continue
            if field_properties:
                chunks = [name.partition(b"\x04")[0] for name in chunks]
            if not all(re.fullmatch(rb"[A-Za-z_][A-Za-z0-9_]{0,63}", s) for s in chunks):
                raise Problem(_UNKNOWN)
            headers = [s.decode("ascii").upper() for s in chunks]
            if len(set(headers)) != len(headers) or len(headers) > 256:
                raise Problem(_UNKNOWN)
            continue
        if len(chunks) != len(headers) or len(rows) >= 10000:
            raise Problem(_UNKNOWN)
        if any(b"\x02" in value or b"\x03" in value for value in chunks):
            raise Problem(_UNKNOWN)
        rows.append({k: v for k, v in zip(headers, chunks) if k in _COLUMNS})
    if not rows:
        raise Problem(_UNKNOWN)
    return rows


def project(records, task, account, filters=Filters()):
    """配對 WorkID 後再檢查作業、帳戶、欄位。只傳回可展示的白名單欄位。"""
    if not records or task not in TASKS:
        raise Problem(_UNKNOWN)
    filters.validate(task)
    sub = subaccount(account.sub) if task in FOREIGN else account.sub
    result = []
    for record in records:
        row = {key: (value or b"").strip().decode("ascii", errors="replace")
               for key, value in record.items() if key in _COLUMNS}
        # V1R6 的 QINV 可能在仍有合法部位列時，透過 MSG 告知已達回覆筆數限制。
        if row.get("MSG"):
            raise Problem("UNKNOWN | 回覆含 MSG，無法確定資料完整，未顯示帳務。")
        if row.get("ERRMSG") or any(row.get(k, "").strip("0") for k in ("ERRCODE", "ERRORCODE")):
            raise Problem("UNKNOWN | 券商回覆錯誤，未顯示帳務。")
        if row.get("TASKID", task) != task:
            raise Problem(_UNKNOWN)
        if task in FOREIGN and (not row.get("BKNO") or not (row.get("ACNO") or row.get("IVAC"))):
            raise Problem(_UNKNOWN)
        if "BKNO" in row and row["BKNO"] != account.broker:
            raise Problem(_UNKNOWN)
        for key in ("IVAC", "ACNO"):
            if key in row and row[key] not in (account.number, f"{account.broker}-{account.number}",
                                                f"{account.broker}-{account.number}-{sub}"):
                raise Problem(_UNKNOWN)
        if "SUBAC" in row and row["SUBAC"] != sub:
            raise Problem(_UNKNOWN)
        if task in FOREIGN:
            if sub and row.get("SUBAC") != sub and row.get("ACNO") != f"{account.broker}-{account.number}-{sub}":
                raise Problem(_UNKNOWN)
            result.append(select(row, task, filters))
        elif task == "QBal":
            if (len(records) != 1 or row.get("MCODE") != "NTX"
                    or not re.fullmatch(r"[+-]?[0-9]{1,25}(?:\.[0-9]{1,12})?", row.get("BALN", ""))):
                raise Problem(_UNKNOWN)
            result.append({"MCODE": "NTX", "BALN": row["BALN"]})
        else:
            if (not re.fullmatch(r"[A-Za-z0-9._/+-]{1,48}", row.get("SYMB", ""))
                    or row.get("SIDE") not in ("B", "S")
                    or not re.fullmatch(r"[0-9]{1,12}", row.get("OQTY", ""))):
                raise Problem(_UNKNOWN)
            result.append({k: row[k] for k in ("SYMB", "SIDE", "OQTY")})
    return result
