"""SOR 國外期權的七種唯讀查詢。只接受固定作業及參數，無連線或 SDK 相依。"""

from dataclasses import dataclass
from datetime import date, datetime
import re

from .common import Problem

FOREIGN = {
    "QBalF": "國外權益", "QINVF": "未平倉餘額", "QOpnPosF": "未平倉明細",
    "QYINVF": "昨日部位", "QYOpnPosF": "昨日明細", "QOIF": "當日沖銷", "QHOIF": "歷史沖銷",
}
CURRENCIES = ("USD", "NTD", "JPY", "HKD", "ALL")
ERROR = "UNKNOWN | 國外帳務回覆不完整或資料格式不符，未顯示帳務。"


def calendar_day(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise Problem("請用 YYYY-MM-DD 填寫查詢日期。")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise Problem("日期不存在，請確認月份、天數與閏年。") from None


@dataclass(frozen=True)
class Filters:
    currency: str = ""
    start: str = ""
    end: str = ""

    def validate(self, task, login_only=False):
        if self.currency and (task != "QBalF" or login_only):
            raise Problem("--currency 只適用於 QBalF 實際查詢。")
        if (self.start or self.end) and (task != "QHOIF" or login_only):
            raise Problem("--start-date 與 --end-date 只適用於 QHOIF 實際查詢。")
        if login_only:
            return
        if task == "QBalF" and self.currency not in CURRENCIES:
            raise Problem("QBalF 請明選 --currency USD、NTD、JPY、HKD 或 ALL。")
        if task == "QHOIF":
            if not self.start or not self.end:
                raise Problem("QHOIF 必須同時指定 --start-date 和 --end-date。")
            if calendar_day(self.start) > calendar_day(self.end):
                raise Problem("歷史沖銷起日不可晚於迄日。")

    def argv(self):
        return [self.currency, self.start, self.end]


def add_options(parser):
    parser.add_argument("--diagnose", action="store_true", help="國外單項查詢加印去識別化結構診斷，不額外送出請求")
    parser.add_argument("--task", choices=("QBal", "QINV", "both", *FOREIGN), default="both",
                        help="both 只查兩項國內帳務。國外作業限 sor 模式，明選一項。")
    parser.add_argument("--currency", choices=CURRENCIES, default="", help="QBalF 必填，ALL 含約當值")
    parser.add_argument("--start-date", default="", help="QHOIF 起日 YYYY-MM-DD")
    parser.add_argument("--end-date", default="", help="QHOIF 迄日 YYYY-MM-DD")


def check_options(parser, args):
    if args.diagnose and (args.task not in FOREIGN or args.login_only or args.show_values):
        parser.error("--diagnose 限國外單項查詢，不能合用 --login-only 或 --show-values。")
    if args.task in FOREIGN and args.mode != "sor":
        parser.error("國外帳務請使用 sor 模式，一次選一個作業。")
    args.filters = Filters(args.currency, args.start_date, args.end_date)
    try:
        args.filters.validate(args.task, args.login_only)
    except Problem as error:
        parser.error(str(error))


def display_mode(args):
    return "diagnose" if getattr(args, "diagnose", False) else str(int(args.show_values))


def subaccount(value):
    if not value:
        return ""
    if not re.fullmatch(r"[0-9]{1,7}", value):
        raise Problem("國外子帳格式未確認，請向券商核對。")
    return value.zfill(7)


def parameters(account, task, filters):
    """由 request 檢查當次帳戶格式。V1R6 七個輸入表的鍵名大小寫各自保留。"""
    if task not in FOREIGN:
        raise Problem("不支援此國外作業。")
    filters.validate(task)
    keys = ("bkno", "ivac", "subac") if task in {"QBalF", "QINVF", "QOpnPosF"} else ("Bkno", "Ivac", "Subac")
    pairs = [f"{keys[0]}={account.broker}", f"{keys[1]}={account.number}"]
    if account.sub:
        pairs.append(f"{keys[2]}={subaccount(account.sub)}")
    if task == "QBalF":
        pairs.append("CURRENCY=" + filters.currency)
    if task == "QHOIF":
        pairs.extend(["SDATE=" + filters.start.replace("-", "/"), "EDATE=" + filters.end.replace("-", "/")])
    return pairs


# 只保留核對這些作業所需的欄。選擇權還要保留履約價和買賣權，不能只看商品月。
_CONTRACT = "EXG CURRENCY COMNO COMYM"
_CLOSE = "EXH CURRENCY COMNO COMYM TRDDT OSTRDDT BS OSQTY NETRTLOS"
REQUIRED = {
    "QBalF": "CURRENCY DBALN DBALNE",
    "QINVF": _CONTRACT + " BCOPTQTY SCOPTQTY",
    "QOpnPosF": _CONTRACT + " TRDDT BS OTQTY",
    "QYINVF": _CONTRACT + " BSOPTQTY SSOPTQTY",
    "QYOpnPosF": _CONTRACT + " TDATE TTIME BS TRDQTY",
    "QOIF": _CLOSE, "QHOIF": _CLOSE,
}
EXTRA = {
    "QBalF": "DBALNC DLBALN",
    "QINVF": "PRTLOS PDATE",
    "QOpnPosF": "PRTLOS PDATE",
    "QYINVF": "BCOPTQTY SCOPTQTY PDATE",
    "QYOpnPosF": "PRICE SPREAD",
    "QOIF": "FEE TAX OSPRTLOS PDATE",
    "QHOIF": "FEE TAX OSPRTLOS PDATE ORDDT TRDPRC OSTRDPRC",
}
OPTION = "COMTYPE STKPRC CALLPUT"
COLUMNS = set((" ".join([*REQUIRED.values(), *EXTRA.values(), OPTION, "QTIME"])).split())


def clean(key, value):
    if key in {"TDATE", "TRDDT", "OSTRDDT", "PDATE", "ORDDT"}:
        if re.fullmatch("[0-9]{8}", value):
            value = value[:4] + "-" + value[4:6] + "-" + value[6:]
        try:
            return calendar_day(value.replace("/", "-")).isoformat()
        except Problem:
            raise Problem(ERROR) from None
    if key in {"TTIME", "QTIME"}:
        if not re.fullmatch(r"(?:[0-9]{6}|[0-9]{2}:[0-9]{2}:[0-9]{2})", value):
            raise Problem(ERROR)
        try:
            return datetime.strptime(value.replace(":", ""), "%H%M%S").time().isoformat()
        except ValueError:
            raise Problem(ERROR) from None
    if key == "COMYM":
        pattern = r"[0-9]{4}(?:0[1-9]|1[0-2])"
    elif key in {"EXG", "EXH", "COMNO"}:
        pattern = r"[A-Za-z0-9._/+-]{1,24}"
    elif key == "CURRENCY":
        pattern = r"[A-Z]{3}"
    elif key == "BS":
        pattern = "[BS]"
    elif key == "COMTYPE":
        pattern = "[01]"
    elif key == "SPREAD":
        pattern = "[YN]"
    elif key == "CALLPUT":
        pattern = "(?:C|P|CALL|PUT)"
    elif key.endswith("QTY"):
        pattern = r"[0-9]{1,12}"
    else:
        pattern = r"[+-]?[0-9]{1,25}(?:\.[0-9]{1,12})?"
    if not re.fullmatch(pattern, value):
        raise Problem(ERROR)
    return value


def select(row, task, filters):
    """先完成帳戶和錯誤檢查。每列獨立辨識，禁止跨幣別加總或把缺值補 0。"""
    required = REQUIRED[task].split()
    optional = EXTRA[task].split() + ["QTIME"]
    if task != "QBalF":
        optional += OPTION.split()
        if row.get("COMTYPE") == "1":
            required += ["STKPRC", "CALLPUT"]
    if task == "QBalF" and filters.currency != "ALL" and row.get("CURRENCY") != filters.currency:
        raise Problem(ERROR)
    if any(not row.get(k) for k in required):
        raise Problem(ERROR)
    result = {}
    for key in required + optional:
        value = row.get(key)
        if not value:
            continue
        if key == "PDATE" and value == "00000000":
            # 選填的到期日沒有可辨認日期，不能拿報表日或商品月份代填。
            result[key] = "UNKNOWN"
        elif task == "QYOpnPosF" and key == "COMTYPE" and value == "F":
            result[key] = value  # 保留回覆原碼，不擅自轉成 V1R6 的數字列舉。
        elif task == "QYOpnPosF" and key == "TTIME" and re.fullmatch("[0-9]{8}", value):
            result["TTIME_RAW"] = value  # 精度未確認，不猜測時、分、秒及小數位。
        else:
            result[key] = clean(key, value)
    return result
