import ctypes as c
import time
from bars.native import History, request, CANDLE
from live.common import Problem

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
