"""Linux x86-64 最小介面。只宣告教學程式會讀取的欄位，其他資料以保留空間跳過。"""

import ctypes as c

from live.common import Problem

I, U, V, S, P = c.c_int32, c.c_uint32, c.c_void_p, c.c_char_p, c.POINTER
CALL = c.CFUNCTYPE
Buf = c.c_ubyte


class Packed(c.Structure):
    # Linux 這版行情 SDK 以 4 位元組對齊結構，沒有使用位元欄位。
    _layout_ = "ms"
    _pack_ = 4


class Flags(Packed):
    _fields_ = [("Exist", c.c_uint64), ("Update", c.c_uint64)]


class Deal(Packed):
    _fields_ = [("_flag", Flags), ("Date", I), ("Time", I), ("LastPrice", c.c_double),
                ("_skip", Buf * 40), ("Volume", c.c_uint64), ("TotalVolume", c.c_uint64),
                ("_tail", Buf * 44)]


class Quote(Packed):
    _fields_ = [("Exchange", S), ("Commodity", S), ("_skip", Buf * 12),
                ("Deal", P(Deal)), ("_tail", Buf * 8)]


class Snapshot(Packed):
    _fields_ = [("ErrorCode", I), ("_message", V), ("QuotationCount", I), ("Quotation", P(Quote))]


class Contract(Packed):
    # 商品檔是陣列，必須保留結尾，下一筆的起點才會正確。
    _fields_ = [("ExchangeAbbr", c.c_char * 24), ("Code", c.c_char * 32),
                ("_name", Buf * 96), ("CommRootAbbr", c.c_char * 24),
                ("_dates", Buf * 8), ("CreateDate", I), ("_skip", Buf * 12),
                ("ExpireDate", I), ("LastTradingday", I), ("_tail", Buf * 536)]


class Catalog(Packed):
    _fields_ = [("ErrorCode", I), ("_skip", Buf * 32), ("CommodityCount", I),
                ("Commodity", P(Contract))]


class HistoryRequest(Packed):
    _fields_ = [
        ("RequestId", U), ("ExchangeAbbr", c.c_char * 24), ("CommodityCode", c.c_char * 32),
        ("DataType", c.c_uint16), ("DockMode", I), ("Realtime", I), ("DockValue", I),
        ("Condition", I), ("StartDate", I), ("StartTime", I), ("EndDate", I), ("EndTime", I),
        ("TimeZone", c.c_int16), ("Order", c.c_int16), ("Top", I),
    ]


class HistoryResponse(Packed):
    _fields_ = [("ErrorCode", I), ("_message", V), ("RespDataType", I),
                ("pData", V), ("Count", U)]


class Candle(Packed):
    _fields_ = [("Date", I), ("Time", I), ("OpenPrice", c.c_double),
                ("HighestPrice", c.c_double), ("LowestPrice", c.c_double),
                ("ClosePrice", c.c_double), ("TotalVolume", c.c_uint64),
                ("_other_statistics", Buf * 48), ("Status", I)]


class Listener(c.Structure):
    _fields_ = [
        ("connection_state", CALL(None, I, I, V)),
        ("quotation_change", CALL(None, I, P(Quote), I)),
        ("history_response", CALL(None, I, P(HistoryRequest), P(HistoryResponse))),
        ("quotation_response", CALL(None, I, U, P(Snapshot))),
        ("commodity_response", CALL(None, I, U, P(Catalog))),
        ("commodity_change", CALL(None, I, V, I)),
        ("continuous_change", CALL(None, I, V)),
    ]


class Ref(c.Structure):
    # 這版 SOR 的 client、查詢結果、表格及欄位均以一個不透明指標封裝。
    _fields_ = [("Impl_", V)]


R = P(Ref)


class Handler(c.Structure):
    _fields_ = [
        ("unknown", CALL(None, R, V, I, V, I)),
        ("OnSorConnectEvent", CALL(None, R, V, S)),
        ("OnSorApReadyEvent", CALL(None, R, V)),
        ("OnSorTaskResultEvent", CALL(None, R, V, R)),
        ("pass_result", CALL(None, R, V, V, V)),
        ("ack", CALL(None, R, V, I, V)),
        ("report", CALL(None, R, V, V)),
        ("deleted", CALL(None, R, V)),
    ]


def check_layout():
    sizes = {Deal: 132, Quote: 44, Snapshot: 24, Contract: 744, Catalog: 48,
             HistoryRequest: 104, HistoryResponse: 28, Candle: 100,
             Listener: 56, Handler: 64, Ref: 8}
    offsets = {Deal.Volume: 72, Deal.TotalVolume: 80, Quote.Deal: 28, Snapshot.Quotation: 16,
               Contract.CommRootAbbr: 152, Contract.LastTradingday: 204, Catalog.Commodity: 40,
               Listener.quotation_change: 8, Handler.OnSorTaskResultEvent: 24}
    if (any(c.sizeof(cls) != size for cls, size in sizes.items())
            or any(field.offset != offset for field, offset in offsets.items())):
        raise Problem("Linux x86-64 結構大小或欄位位置不符，停止載入。")


def declare(api, specs):
    for name, result, *args in specs:
        fn = getattr(api, name)
        fn.argtypes = args
        fn.restype = result


def market_api(api):
    check_layout()
    declare(api, [
        ("mdca_file_version", S), ("mdca_initial", c.c_bool), ("mdca_terminal", c.c_bool),
        ("mdca_log_flag", I, I),
        ("mdca_connection_create", I, P(Listener), c.c_bool, c.c_bool),
        ("mdca_connection_start", I, I, S, S, S), ("mdca_connection_close", I, I),
        ("mdca_commodity_request", I, I, U, S, S, S),
        ("mdca_history_request", I, I, P(HistoryRequest)),
        ("mdca_history_unsubscribe", I, I, U),
        ("mdca_quotation_request", I, I, U, S, S),
        ("mdca_quotation_subscribe", I, I, S, S, I),
        ("mdca_quotation_unsubscribe", I, I, S, S, I),
    ])
    return {"mdc_api": api, "linux_version": b"0.9.14.10",
            "MdcaListener": Listener, "MdcsCommodity": Contract,
            "MdcsCommodityResponse": Catalog, "MdcsQuotation": Quote,
            "MdcsQuoteDeal": Deal, "MdcsQuotationResponse": Snapshot,
            "MdcsRequestArgument": HistoryRequest, "MdcsHistoryResponse": HistoryResponse,
            "MdcsCandlestick": Candle}


def ledger_api(api):
    check_layout()
    declare(api, [
        ("CSorClient_Create", Ref, P(Handler), V), ("CSorClient_Delete", None, R),
        ("CSorClient_Connect", c.c_bool, R, S, S, S, S, S, S),
        ("CSorClient_State", I, R), ("CSorClient_SgnResult", Ref, R),
        ("CSorClient_Disconnect", None, R),
        ("CSorClient_SendSorRequest", c.c_bool, R, I, P(c.c_char), U),
        ("CSorTaskResult_WorkID", S, R), ("CSorTaskResult_NameTable", Ref, R, S),
        ("CSorTaskResult_TableCount", U, R), ("CSorTable_Properties", Ref, R),
        ("CSorProperties_ToString", S, R),
        ("CSorTaskResult_OrigResult", S, R), ("CSorTable_Fields", Ref, R),
        ("CSorTable_RecordsCount", I, R), ("CSorFields_Count", I, R),
        ("CSorFields_IndexField", Ref, R, I), ("CSorField_Properties", Ref, R),
        ("CSorProperties_Name", S, R), ("CSorTable_RecordIndexField", S, R, I, I),
    ])
    return {"sor_api": api, "CSorClientHandler": Handler,
            **{name: Ref for name in ("CSorClient", "CSorTaskResult", "CSorTable", "CSorFields",
                                      "CSorField", "CSorProperties")}}
