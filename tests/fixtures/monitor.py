"""開發用隔離測試。把三個來源放在同一個畫面，保留各自的狀態。"""

from lab.model import Feed, Inquiry, Order, REALTIME, SNAPSHOT
from tests.fixtures.scenarios import PRODUCT


def simulate():
    quotes = Feed(*PRODUCT)
    account = Inquiry(ready=True)
    order = Order("SIM-A", 2)
    quotes.connection(20)
    quotes.subscribe()
    quotes.change(*PRODUCT, SNAPSHOT, {"TotalVolume": 100}, set())
    deal = {"Date": "D1", "Time": "09:00:02", "LastPrice": 52,
            "Volume": 2, "TotalVolume": 102}
    market = quotes.change(*PRODUCT, REALTIME, deal, {"TotalVolume"})
    order.ack(True)
    account.begin(1, "QINV")
    account.finish(1, "QINV", ok=True, rows=None)
    yield market, account.status, order.state, order.filled

    # 使用另一個序號，模擬人工核對後的新回覆。
    account.begin(2, "QINV")
    account.finish(2, "QINV", ok=True, rows=[{"OQTY": "1"}])
    order.confirm()
    order.fill("SIM-A", "F1", 1)
    order.fill("SIM-A", "F1", 1)
    yield market, account.status, order.state, order.filled

    quotes.unsubscribe()
    quotes.connection(32)
    account.disconnect()
    # 斷線不會取消委託。保留已核實的成交數，委託現況等待對帳。
    yield "STALE", account.status, "RECONCILE", order.filled


if __name__ == "__main__":
    print("MDC | SOR | ORDER | FILLED (SIMULATION)")
    for row in simulate():
        print(" | ".join(map(str, row)))
