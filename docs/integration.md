# 05　建置一個唯讀監看程式

現在把前面三個物件接在一起。你要做的畫面只有四欄，分別表示行情更新、帳務可用性、委託狀態與已確認成交口數。任何一條來源失效，都不能由其他來源代填。

## 1. 先完成最小版本

新增 `practice.py`，每次按下 Enter 執行指令前，先猜下一行會顯示什麼。

```python
from lab.model import Feed, Inquiry, Order, SNAPSHOT

feed = Feed("DEMO", "FUT.TEST")
query = Inquiry(ready=True)
order = Order("SIM-A", 2)

feed.connection(20)
feed.subscribe()
market = feed.change("DEMO", "FUT.TEST", SNAPSHOT, {"TotalVolume": 100}, set())
query.begin(1, "QINV")
order.ack(True)
print(market, query.status, order.state, order.filled)

query.finish(1, "QINV", ok=True, rows=None)
order.confirm()
order.fill("SIM-A", "F1", 1)
print(market, query.status, order.state, order.filled)
feed.unsubscribe()
```

執行 `python practice.py`。第一行會是 `BASELINE PENDING ACKED 0`，第二行是 `BASELINE UNKNOWN PARTIAL 1`。行情仍停在初始化快照，帳務資料不足，成交回報卻已確認 1 口。

## 2. 加入斷線與回補情境

先自己試著增加三個動作。加入總量更新事件，把 F1 重播一次，最後模擬斷線。完成後比對 [monitor.py 參考解答](../monitor.py)。

```bash
python monitor.py
```

```text
MDC | SOR | ORDER | FILLED (SIMULATION)
TRADE_UPDATE | UNKNOWN | ACKED | 0
TRADE_UPDATE | PARSED | PARTIAL | 1
STALE | UNKNOWN | RECONCILE | 1
```

最後一行要保留先前確認的 1 口。程式無法得知斷線期間是否有新成交，不能把舊狀態顯示為最新，也不能假設委託已撤銷。

## 3. 把回呼和畫面分開

| 分工 | 教材位置 | 接入實際元件後的責任 |
| --- | --- | --- |
| 接收事件 | [scenarios.py](../lab/scenarios.py) | 將連線代次、來源、接收時間和必要欄位複製成一般資料。模擬來源可換成已獲授權的唯讀來源 |
| 轉換欄位 | [mapping.py](../lab/mapping.py) | 驗證欄位有效性與欄名。先核對帳戶再去識別化 |
| 保存狀態 | [model.py](../lab/model.py) | 每商品、每查詢與每筆委託各自追蹤。逾時、重連、缺欄均有明確處置 |
| 顯示結果 | [monitor.py](../monitor.py) | 只讀已整理的狀態，顯示最後更新時間與有效性，不直接呼叫交易介面 |

實作非同步版本時，在回呼內複製必要值，經有界佇列送往單一狀態處理者。佇列滿了要標示資料缺口，不能丟掉事件後仍宣稱資料完整。將目前連線代次放進每個事件，重連後拒收舊代次的延遲回覆。不要在回呼裡畫圖、等待另一個回呼或大量寫檔。

## 4. 再做一次壓力情境

| 課堂測試 | 期待反應 |
| --- | --- |
| 將總量由 100 改成 99 | 暫停採計，重新建立基準 |
| 將 `OQTY` 改成不存在的欄名 | 帳務欄顯示 `UNKNOWN`，成交欄不受影響 |
| F1 的副本從 1 口變成 2 口 | 轉為 `RECONCILE`，不重複計入 |
| 斷線後收到前一次查詢 | 拒收過期回覆，重新核對新連線 |

```bash
python -m unittest discover -s tests -v
```

**結業標準**　能指出四欄各自的證據，解釋錯誤情境，並讓自動測試通過。離線測試能證明範例邏輯可重現，真實環境仍需依授權分別驗收登入、商品、行情和查詢。

[上一課　委託與回報](reports.md)　·　[Windows 串接](connect.md)　·　[Mac 串接](mac.md)　·　[課堂驗收表](teaching.md)
