"""命令列、網頁和離線手冊共用同一份索引。和券商送出路徑完全分離。"""

from collections import Counter
from dataclasses import dataclass

from . import mdc, sor
from .signatures import SIGNATURES
from .topics import MESSAGES, TABLES, TASKS

KINDS = {"call": "C 介面", "event": "事件回呼", "python": "PySor 方法",
         "task": "查詢作業", "result": "結果格式", "message": "訊息類別",
         "table": "登入表格", "state": "連線狀態", "code": "函式結果"}
LEVELS = {"used": "教材有使用", "info": "文件參考", "off": "不執行"}
MDC_SRC = "MDC 技術文件 §9、mdcapi.h"
SOR_SRC = "SorApi.h"
V16 = "SOR C# V1R6"
PAGES = {"mdcapi": "MDC 指令讀法", "sorapi": "SOR 指令讀法", "history": "歷史行情", "foreign": "國外帳務實作",
         "follow": "即時分 K", "ledger": "國內帳務", "reports": "回報與對帳", "sdk": "套件與版本"}

USED = frozenset("""
mdca_initial mdca_terminal mdca_file_version mdca_log_flag
mdca_connection_create mdca_connection_start mdca_connection_close
mdca_commodity_request mdca_quotation_request mdca_quotation_subscribe mdca_quotation_unsubscribe
mdca_history_request mdca_history_unsubscribe
mdcal_connection_state mdcal_commodity_response mdcal_quotation_response mdcal_quotation_change
mdcal_history_response
CSorClient_Create CSorClient_Delete CSorClient_Connect CSorClient_Disconnect CSorClient_State
CSorClient_SgnResult CSorClient_SendSorRequest CSorField_Properties CSorFields_Count
CSorFields_IndexField CSorProperties_Name CSorTable_Fields CSorTable_RecordIndexField CSorTable_RecordsCount
CSorTaskResult_NameTable CSorTaskResult_OrigResult CSorTaskResult_WorkID
CSorTaskResult_TableCount CSorTable_Properties CSorProperties_ToString
OnSorConnectEvent OnSorApReadyEvent OnSorTaskResultEvent QBal QINV 0x80
QBalF QINVF QOpnPosF QYINVF QYOpnPosF QOIF QHOIF
""".split())

DISABLED = frozenset("""
CSorClient_ChgPass CSorClient_EncPacket CSorClient_SendPk CSorFlowCtrl_Clear
CSorFlowCtrlSender_SendSorRequest CSorFlowCtrlSender_SendSorRequests
SorClient.send_order SorClient.send_orders 0x81 0x83 0x84
""".split())


@dataclass(frozen=True)
class Entry:
    api: str
    kind: str
    name: str
    args: str
    result: str
    note: str
    source: str
    page: str

    @property
    def level(self):
        if self.name in DISABLED or self.name.startswith("REQ:"):
            return "off"
        return "used" if self.name in USED else "info"

    @property
    def labels(self):
        if self.kind in {"table", "message"}:
            return "用途", "辨識欄位" if self.kind == "table" else "事件"
        if self.kind in {"code", "state"}:
            return "來源", "數值"
        if self.kind in {"task", "result"}:
            return "文件鍵名", "回覆欄位舉例"
        return "參數順序", "回傳"

    @property
    def description(self):
        return " ".join((self.api, KINDS[self.kind], LEVELS[self.level], self.name, self.args, self.result,
                         self.note, self.source))

    @property
    def anchor(self):
        return "api-" + self.name.replace(":", "-").replace(".", "-")


def build():
    for group, entries in SIGNATURES.items():
        for key, (args, result) in entries.items():
            api = ("MDC" if key.startswith("Mdc") else "SOR") if group == "PYSOR" else group
            note = (mdc if api == "MDC" else sor).NOTES[key]
            source = MDC_SRC if api == "MDC" else SOR_SRC
            page = "mdcapi" if api == "MDC" else "sorapi"
            kind = "event" if key.startswith(("OnSor", "mdcal_")) else "call"
            if group == "PYSOR":
                kind, source = "python", "PySor / Py" + key.split(".")[0] + ".py"
                result = "await → bool" if result == "async" else ("list" if key.endswith("get_accounts") else "bool")
            elif "history" in key:
                page = "follow" if key.endswith("unsubscribe") else "history"
            elif key in {"OnSorReportEvent", "OnSorRequestAckEvent"}:
                page = "reports"
            yield Entry(api, kind, key, args or "無", result, note, source, page)
    for key, (args, fields, text) in TASKS.items():
        yield Entry("SOR", "task", key, args, fields, text, V16 + " 查詢作業",
                    "foreign" if key.endswith("F") else "ledger")
    yield Entry("SOR", "result", "QmgCommInfo", "僅核對到結果表", "EXG / COMNO / COMMNAME / ISEXISTT1",
                "國外商品參考資訊。V1R6 此節只有結果欄位，無法推定請求鍵名或本次授權，不列入九個查詢。",
                V16 + " 商品資訊結果", "sorapi")
    for key, (title, event, text) in MESSAGES.items():
        yield Entry("SOR", "message", key, title, event, text, V16 + " 訊息類別", "sorapi")
    for key, (title, fields, text) in TABLES.items():
        yield Entry("SOR", "table", key, title, fields, text, V16 + " 國內外期權表格", "sorapi")
    for n, (name, text) in mdc.RESULTS.items():
        yield Entry("MDC", "code", "Mdca_R_" + name, "Mdca_Result", str(n), text,
                    "mdcapi.h / MDC §7.3", "mdcapi")
    for n, (name, text) in mdc.STATES.items():
        yield Entry("MDC", "state", "Mdca_CS_" + name, "mdcal_connection_state", str(n), text,
                    "mdcapi.h / MDC §7.2", "mdcapi")
    for n, (name, text) in sor.STATES.items():
        yield Entry("SOR", "state", "SorClientState_" + name, "CSorClient_State", str(n), text,
                    SOR_SRC + " / ESorClientState", "sorapi")


ENTRIES = tuple(build())


def find(query="", api=None, kind=None, level=None):
    term = query.strip().casefold().replace("−", "-").replace("－", "-")
    items = [item for item in ENTRIES if (not api or item.api == api) and (not kind or item.kind == kind)
             and (not level or item.level == level)]
    exact = [item for item in items if item.name.casefold() == term]
    if term.lstrip("-").isdecimal():
        return [item for item in items if item.kind in {"state", "code"} and item.result == term]
    return exact or [item for item in items if all(t in item.description.casefold() for t in term.split())]


def summary():
    for api in ("MDC", "SOR"):
        counts = Counter(v.kind for v in ENTRIES if v.api == api)
        yield api + "　" + "　".join(f"{title} {counts[k]}" for k, title in KINDS.items() if counts[k])
