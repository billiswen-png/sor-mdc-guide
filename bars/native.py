"""只處理 TAIFEX 標準分 K。所有 C 指標都在回呼內解參考。"""

import ctypes as c
from datetime import datetime
import math
import time

from live.common import Problem, Timeout
from live.mdc import Market, EXCHANGE, TAIPEI

RID = 101
MINUTE = 4
CANDLE = 3
TICK = 1
MAX_TICKS = 30000


class Trade(c.Structure):
    """Mdcs_Tick 共用欄位。保留未讀欄位的空間，不解析委買賣。"""
    _pack_ = 4
    _fields_ = [("Date", c.c_int32), ("Time", c.c_int32), ("Price", c.c_double),
                ("Volume", c.c_uint64), ("_unused", c.c_ubyte * 36), ("Status", c.c_int32)]


def trades(result):
    if (c.sizeof(Trade) != 64 or Trade.Status.offset != 60 or result.RespDataType != TICK
            or not result.pData or not 0 < result.Count <= MAX_TICKS):
        raise Problem("逐筆回覆類型、指標或筆數無法確認。")
    array = c.cast(result.pData, c.POINTER(Trade))
    rows = []
    for i in range(result.Count):
        item = array[i]
        if not math.isfinite(item.Price) or not 0 < item.Price < 1e12 or not item.Volume:
            raise Problem("逐筆成交資料無效。")
        rows.append([item.Date, item.Time, item.Price, item.Volume, item.Status])
    return rows


def stamp(second):
    value = datetime.fromtimestamp(second, TAIPEI)
    return int(value.strftime("%Y%m%d")), int(value.strftime("%H%M%S")) * 1000


def request(cls, symbol, left, end):
    """開盤區間 [left, end)，end=None 代表回補後保持訂閱。"""
    req = cls()
    req.RequestId, req.ExchangeAbbr, req.CommodityCode = RID, EXCHANGE, symbol
    req.DataType, req.DockMode, req.DockValue = MINUTE, 0, 1
    req.TimeZone, req.Condition, req.Realtime = 0, 0, int(end is None)
    req.StartDate, req.StartTime = stamp(left)
    if end is not None:
        req.EndDate, req.EndTime = stamp(end)
        # 右端包含最後一根的收盤標籤。容許伺服器採用不含尾端的區間。
        req.EndTime += 1
    return req


class History(Market):
    def __init__(self, module, root):
        super().__init__(module, root)
        self.argument = module["MdcsRequestArgument"]
        self.reply = module["MdcsHistoryResponse"]
        self.candle = module["MdcsCandlestick"]
        self.active = None
        if (c.sizeof(self.argument) != (104 if self.linux_version else 100)
                or self.argument.TimeZone.offset != 96 or self.argument.Realtime.offset != 68
                or c.sizeof(self.reply) != 28 or self.reply.pData.offset != 16
                or self.reply.Count.offset != 24 or c.sizeof(self.candle) != 100
                or self.candle.TotalVolume.offset != 40 or self.candle.Status.offset != 96):
            raise Problem("歷史行情 ABI 與本課不符。")

    def history_response(self, handle, argument, response):
        if handle != self.handle or self.active is None:
            return
        if not argument or not response:
            raise Problem("歷史行情回呼缺少必要指標。")
        req, result = argument[0], response[0]
        if req.RequestId != self.active.RequestId:
            return
        if (req.ExchangeAbbr != EXCHANGE or req.CommodityCode != self.symbol
                or req.DataType != self.active.DataType or req.DataType not in (MINUTE, TICK)
                or req.Realtime != self.active.Realtime):
            raise Problem("歷史行情回覆的商品或請求類型不符。")
        if result.ErrorCode:
            raise Problem(f"MDC history ErrorCode={result.ErrorCode}，請核對權限、日期和商品。")
        review = getattr(self, "_review_id", None) == req.RequestId
        if review and (req.Realtime or req.TimeZone or req.DockMode or req.Condition
                       or req.DockValue != self.active.DockValue or not result.Count):
            raise Problem("收盤查核回覆空白或歸線設定不符。")
        if req.DataType == TICK:
            if not review:
                raise Problem("非預期的逐筆資料。")
            self.events.put_nowait(("review", req.RequestId, trades(result)))
            return
        if result.Count == 0:
            self.events.put_nowait(("bars", []))
            return
        if result.RespDataType != CANDLE or not result.pData or result.Count > 4096:
            raise Problem("分 K 回覆類型、指標或筆數超出本課範圍。")
        array = c.cast(result.pData, c.POINTER(self.candle))
        rows = []
        for i in range(result.Count):
            item = array[i]
            prices = (item.OpenPrice, item.HighestPrice, item.LowestPrice, item.ClosePrice)
            if not all(math.isfinite(p) and 0 < p < 1e12 for p in prices):
                raise Problem("分 K 價格無效，本批未採用。")
            rows.append([item.Date, item.Time, *prices, item.TotalVolume, item.Status])
        self.events.put_nowait(("review", req.RequestId, rows) if review else ("bars", rows))

    def postclose(self, start, kind, rid):
        """One bounded request. Preserve the last label and all SDK status bits."""
        if (type(start) is not int or start % 60 or not 0 < start < time.time()
                or self.active is not None or self.root != b"TXF" or self.subscribed):
            raise Problem("請先停止訂閱，核對日期和 TXF 契約。")
        when = datetime.fromtimestamp(start, TAIPEI)
        opening = int(when.replace(hour=8, minute=45).timestamp())
        closing = opening + 300 * 60
        if kind in ("night", "night_plus"):
            closing = start + 840 * 60
            if (when.weekday() > 4 or when.hour != 15 or when.minute
                    or time.time() <= closing + 60):
                raise Problem("夜盤查核限收盤一分鐘後，請指定夜盤起始日。")
            req = request(self.argument, self.symbol, start, closing + 60 * (kind == "night_plus"))
        elif kind == "prints":
            # Adjacent requests overlap by ten seconds. The host assigns each
            # execution to exactly one half-open 15-minute interval.
            if (when.minute % 15 or 5 <= when.hour < 15
                    or start + 905 >= time.time()):
                raise Problem("請指定已結束的夜盤 15 分鐘區間。")
            req = request(self.argument, self.symbol, start - 5, start + 905)
            req.DataType, req.DockValue = TICK, 0
        elif when.weekday() > 4 or time.time() <= closing + 60:
            raise Problem("收盤查核限日盤結束一分鐘後。")
        elif kind in ("session", "extended") and start == opening:
            req = request(self.argument, self.symbol, start, closing + 60 * (kind == "extended"))
        elif kind == "ticks" and opening <= start < closing:
            req = request(self.argument, self.symbol, start - 10, start + 70)
            req.DataType, req.DockValue = TICK, 0
        else:
            raise Problem("超出日盤查核範圍。")
        req.RequestId = self._review_id = rid
        self.active = req
        try:
            self.allowance.take()
            self.result(self.api.mdca_history_request(self.handle, c.byref(req)), "收盤查核")
            limit = time.monotonic() + 30
            deadline = limit
            rows = []
            while True:
                try:
                    event = self.wait(deadline, "收盤查核")
                except Timeout:
                    if not rows or deadline == limit:
                        raise Problem("收盤查核未完整收到回覆。") from None
                    break
                if event[:2] != ("review", rid):
                    continue
                rows.extend(event[2])
                cap = 842 if kind in ("night", "night_plus") else 301
                if len(rows) > (MAX_TICKS if kind in ("ticks", "prints") else cap):
                    raise Problem("收盤查核資料過多。")
                deadline = min(time.monotonic() + 2.5, limit)
            self.check()
            return rows
        finally:
            self.active = self._review_id = None

    def catalog_for(self, login):
        self.allowance.take()
        self.result(self.api.mdca_connection_start(self.handle, *login), "登入")
        self.receive("ready")
        self.expected = ("catalog", 1)
        self.allowance.take()
        self.result(self.api.mdca_commodity_request(self.handle, 1, EXCHANGE, self.root, b""), "查商品檔")
        return [(day, code.decode("ascii")) for day, code in self.receive("catalog")[1]]

    def stream(self, symbol, left, end, seconds, emit, stopped, *, request_id=RID):
        self.check()
        self.symbol = symbol
        follow = end is None
        # 有些版本把最後一列標為 History|Open。只在右側還有已過去的一分鐘
        # 時多取一個標籤；同一請求完成，額外標籤與未收盤尾列不交給資料庫。
        edge = end
        if not follow and end + 60 < time.time() and end - left < 86400:
            edge = end + 60
        self.active = request(self.argument, symbol, left, edge)
        self.active.RequestId = request_id
        accepted = False
        try:
            self.allowance.take()
            rc = self.api.mdca_history_request(self.handle, c.byref(self.active))
            accepted = rc >= 0
            self.result(rc, "歷史查詢")
            emit("accepted", request_id)
            deadline = time.monotonic() + (seconds if follow else 30)
            last_send = time.monotonic()
            received = False
            while not stopped.is_set():
                now = time.monotonic()
                if now >= deadline:
                    if not follow and not received:
                        raise Problem("歷史查詢逾時，請核對授權與範圍。")
                    break
                try:
                    event = self.wait(min(deadline, now + .25), "分 K")
                except Timeout:
                    if follow and time.monotonic() - last_send >= 3:
                        emit("pulse", None)
                        last_send = time.monotonic()
                    continue
                if event[0] != "bars":
                    continue
                rows = event[1] if follow else closed_window(event[1], end, edge)
                emit("rows", rows)
                last_send = time.monotonic()
                received = True
                if not follow:
                    # 有限查詢以一次回覆為主，短暫併收同序號的其餘批次。
                    deadline = min(time.monotonic() + 1.5, deadline)
            self.check()
        finally:
            self.active = None
            if follow and accepted and not self.released:
                result = self.api.mdca_history_unsubscribe(self.handle, request_id)
                if result < 0:
                    raise Problem(f"MDC 解訂閱未受理，回傳碼 {result}，將關閉連線。")
                emit("unsubscribe", request_id)


def closed_window(rows, end, edge):
    """只排除有明確依據的歷史尾端。中間未收盤、混入即時或越界仍由 decode 拒絕。"""
    result = []
    last, extra = stamp(end), stamp(edge) if edge != end else None
    for row in rows:
        label = tuple(row[:2])
        if label == extra and row[-1] in (0x21, 0x22, 0x24, 0x25, 0x26, 0x27):
            continue
        if label == last and row[-1] in (0x21, 0x22):
            continue
        result.append(row)
    return result
