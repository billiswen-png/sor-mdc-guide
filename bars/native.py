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
        if req.RequestId != RID:
            return
        if (req.ExchangeAbbr != EXCHANGE or req.CommodityCode != self.symbol
                or req.DataType != MINUTE or req.Realtime != self.active.Realtime):
            raise Problem("歷史行情回覆的商品或請求類型不符。")
        if result.ErrorCode:
            raise Problem(f"MDC history ErrorCode={result.ErrorCode}，請核對權限、日期和商品。")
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
        self.events.put_nowait(("bars", rows))

    def catalog_for(self, login):
        self.allowance.take()
        self.result(self.api.mdca_connection_start(self.handle, *login), "登入")
        self.receive("ready")
        self.expected = ("catalog", 1)
        self.allowance.take()
        self.result(self.api.mdca_commodity_request(self.handle, 1, EXCHANGE, self.root, b""), "查商品檔")
        return [(day, code.decode("ascii")) for day, code in self.receive("catalog")[1]]

    def stream(self, symbol, left, end, seconds, emit, stopped):
        self.check()
        self.symbol = symbol
        self.active = request(self.argument, symbol, left, end)
        follow = end is None
        accepted = False
        try:
            self.allowance.take()
            rc = self.api.mdca_history_request(self.handle, c.byref(self.active))
            accepted = rc >= 0
            self.result(rc, "歷史查詢")
            emit("accepted", RID)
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
                emit("rows", event[1])
                last_send = time.monotonic()
                received = True
                if not follow:
                    # 有限查詢以一次回覆為主，短暫併收同序號的其餘批次。
                    deadline = min(time.monotonic() + 1.5, deadline)
            self.check()
        finally:
            self.active = None
            if follow and accepted and not self.released:
                result = self.api.mdca_history_unsubscribe(self.handle, RID)
                if result < 0:
                    raise Problem(f"MDC 解訂閱未受理，回傳碼 {result}，將關閉連線。")
                emit("unsubscribe", RID)


def replay(module):
    """以未註冊的測試 listener 驗證當前平台宣告。沒有連線或原生查詢。"""
    market = History(module, b"TXF")
    market.handle, market.symbol = 9, b"SIM.01"
    market.active = request(market.argument, market.symbol, 1767225600, None)
    data = (market.candle * 2)()
    for i, item in enumerate(data):
        item.Date, item.Time = 20260101, 80100000 + i * 100000
        item.OpenPrice, item.HighestPrice, item.LowestPrice, item.ClosePrice = 100, 103, 98, 102
        item.TotalVolume, item.Status = 5 + i, (0x25, 0x21)[i]
    reply = market.reply(RespDataType=CANDLE, pData=c.addressof(data), Count=2)
    market.listener.history_response(9, c.byref(market.active), c.byref(reply))
    data[1].TotalVolume = 99
    event = market.wait(time.monotonic() + 1, "合成分 K")
    if event[0] != "bars" or event[1][1] != [20260101, 80200000, 100, 103, 98, 102, 6, 0x21]:
        raise Problem("合成分 K 與預期不符。")
    return c.sizeof(market.argument), c.sizeof(market.candle)
