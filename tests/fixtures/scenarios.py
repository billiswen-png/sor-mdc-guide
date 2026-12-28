"""網頁逐步示範與命令列共用的三段合成事件。"""

from lab.model import Feed, Inquiry, Order, LAST_RECORD, REALTIME, SNAPSHOT

PRODUCT = ("DEMO", "FUT.TEST")


def mdc():
    feed = Feed(*PRODUCT)
    feed.connection(3)
    yield "Connected (3)", "連線已建立，等待登入與資源同步。"
    feed.connection(5)
    yield "LogonOK (5)", "登入成功，仍需等待 Complete 才能查詢。"
    feed.connection(20)
    feed.request(41)
    yield "Complete (20)", "已選定模擬商品 FUT.TEST，送出第 41 號快照請求。"
    status = feed.response(41, *PRODUCT, error=0, count=1)
    yield status, "收到第 41 號快照。這是單次查詢，接著另行訂閱。"
    feed.subscribe()
    status = feed.change(*PRODUCT, SNAPSHOT | LAST_RECORD, {"TotalVolume": 100}, set())
    yield status, "訂閱首筆快照的累計量為 100，建立基準，新增成交更新 0 次。"
    deal = {"Date": "D1", "Time": "09:00:01", "LastPrice": 52,
            "Volume": 2, "TotalVolume": 102}
    status = feed.change(*PRODUCT, REALTIME | LAST_RECORD, deal, {"TotalVolume"})
    feed.unsubscribe()
    yield status, f"累計量從 100 增至 102，記下 {feed.updates} 次成交更新，再解除訂閱。"


def sor():
    query = Inquiry()
    yield "OnSorConnectEvent", "收到連線通知，先等伺服器備妥帳戶和可用表格。"
    query.ready = True
    yield "OnSorApReadyEvent", "讀取本次登入的帳戶與流量限制。練習只使用模擬資料。"
    query.begin(7, "QBal")
    yield "QBal · PENDING", "查詢第 7 號已送出，仍在等帳務回覆。"
    status = query.finish(6, "QBal", ok=True, rows=[])
    yield status, "第 6 號回覆不能結束第 7 號查詢，繼續等候。"
    status = query.finish(7, "QBal", ok=True, rows=[{"MCODE": "NTX", "BALN": "0"}])
    yield status, "第 7 號回覆具備幣別與權益欄，明確回傳的 0 可以保留。"
    query.begin(8, "QINV")
    status = query.finish(8, "QINV", ok=True, rows=None)
    yield status, "第 8 號未平倉查詢缺少可解析的表格，不能判定部位為零。"


def reports():
    order = Order("SIM-A", 2)
    yield order.state, "重播一筆 2 口模擬委託。程式沒有連線或送單功能。"
    order.ack(True)
    yield order.state, "收到請求確認，還沒有成交證據。"
    order.confirm()
    yield order.state, "模擬新單回報顯示委託有效，等待後續成交回報。"
    result = order.fill("SIM-A", "F1", 1)
    yield result, f"收到成交 F1，累計 {order.filled} 口，仍有 1 口未成交。"
    result = order.fill("SIM-A", "F1", 1)
    yield result, f"回補又出現 F1，只計一次，累計仍為 {order.filled} 口。"
    result = order.fill("SIM-A", "F2", 1)
    yield result, f"收到不同的成交 F2，累計 {order.filled} 口，這筆模擬委託已全數成交。"


TRACKS = {"mdc": mdc, "sor": sor, "reports": reports}
