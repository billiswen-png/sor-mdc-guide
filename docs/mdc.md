# 02　接收 MDC 行情

查原生參數、回傳碼和事件順序，可對照 [MDC 函式與回呼](mdcapi.md)及[指令速查](reference.md)。

行情來源稱為 Market Data Center，簡稱 MDC。這一課要分清單次快照、訂閱初始化、即時成交更新。三者都可能帶有最新價，意義卻不同。

## 1. 重播六個事件

```bash
python -m lab mdc
```

| 步驟 | 顯示 | 此時可以做什麼 |
| --- | --- | --- |
| 01 | `Connected (3)` | 已連線，等待身分驗證 |
| 02 | `LogonOK (5)` | 已登入，仍需等待資源同步 |
| 03 | `Complete (20)` | 同一連線已就緒。教材用固定模擬商品，實際需先查主檔 |
| 04 | `SNAPSHOT` | 第 41 號請求回覆已配對，單次查詢到此結束 |
| 05 | `BASELINE` | 訂閱的初始化快照建立總量 100 的基準 |
| 06 | `TRADE_UPDATE` | 總量變成 102，記一次有效更新，解除訂閱 |

`Connected` 等名稱來自 MDC 連線狀態。`BASELINE` 和 `TRADE_UPDATE` 是教材自己取的狀態名稱。[手冊章節與版本](sources.md)

## 2. 自己配對一次快照

把這段存為 `practice.py`。這裡的 `rid` 是一次請求的識別碼，回覆有機會交錯抵達。

```python
from lab.model import Feed

feed = Feed("DEMO", "FUT.TEST")
feed.connection(20)
feed.request(41)
print(feed.response(40, "DEMO", "FUT.TEST", error=0, count=1))
print(feed.response(41, "DEMO", "FUT.TEST", error=0, count=1))
```

執行 `python practice.py`，應依序看到 `UNMATCHED` 和 `SNAPSHOT`。將第二筆的 `count=1` 改成 `count=0`，重跑後第二行會變成 `UNKNOWN`。本模型限定單商品、單次一個請求，回覆為空時不能自行補價。

## 3. 判讀一筆即時更新

`Exist` 表示這次資料中哪些欄位有效，`Update` 表示哪些欄位有變動。下例只看 `Deal` 群組。`0x607` 是日期、時間、最新價、現量和總量五個旗標的聯集。`0x400` 代表總量。

```python
from lab.mapping import deal_fields
from lab.model import Feed, LAST_RECORD, REALTIME, SNAPSHOT

feed = Feed("DEMO", "FUT.TEST")
feed.connection(20)
feed.subscribe()
key = ("DEMO", "FUT.TEST")
print(feed.change(*key, SNAPSHOT, {"TotalVolume": 100}, set()))
values = dict(Date="D1", Time="09:00:01", LastPrice=52, Volume=2, TotalVolume=102)
deal, changed = deal_fields(0x607, 0x400, values)
for _ in range(2):
    print(feed.change(*key, REALTIME | LAST_RECORD, deal, changed))
print(feed.updates)
feed.unsubscribe()
```

預期依序為 `BASELINE`、`TRADE_UPDATE`、`DUPLICATE` 和 `1`。總量增量是 2，程式只觀察到一次可採信的更新。僅靠總量差無法還原市場上每一筆撮合。

| 修改一處再執行 | 應看到 | 原因 |
| --- | --- | --- |
| 將 `0x400` 改為 `0` | `NO_TRADE` | 沒有總量變動旗標 |
| 將 `0x607` 改為 `0x603` | `UNKNOWN` | 缺少有效最新價，保守地清除基準 |
| 將 `102` 改為 `3` | `UNKNOWN` | 總量倒退，先核對交易時段、重連或資料重設 |

`LAST_RECORD` 表示這批資料的最後一筆，可與其他位元同時出現。應用位元判斷 `flags & REALTIME`，不能只比對 `flags == REALTIME`。

## 4. 對照實際 SDK

1. 在同一個有效連線上等 `Complete`。收到斷線事件後清空舊快照、未完成請求與基準。
2. 用 `mdca_commodity_request` 查有權限的交易所及商品根。由 `commodity_response` 選出仍有效的完整合約，確認到期日、交易時段和報價單位。`DEMO / FUT.TEST` 只存在於教材。
3. 用全新的 `rid` 呼叫 `mdca_quotation_request`，在 `quotation_response` 核對連線、識別碼、錯誤碼、商品與筆數。
4. 另呼叫 `mdca_quotation_subscribe`。在 `quotation_change` 讀取 `Snapshot` 或 `Realtime` 的位元，並檢查欄位旗標。只在回呼有效期間複製需要的值。
5. 結束時，若連線仍有效，用原訂閱條件解除訂閱，再關閉連線、釋放元件。保留一份僅含結果狀態的驗收紀錄。

封裝可能把單次快照與訂閱首筆交給同一個函式。若收不到原始來源，請分段驗證或改由原生回呼保留來源，避免用抵達的先後順序猜測。

## 延伸練習　訂閱成功後一直沒有成交

先檢查交易時段、商品是否到期、權限與訂閱回傳碼，再核對有沒有收到首筆快照或委託簿變化。只有快照時，顯示「已取得快照，等待即時更新」。歷史資料有量也無法證明即時串流正在運作。

[上一課　環境建置](setup.md)　·　[下一課　SOR 帳務](sor.md)　·　[原生函式對照](sdk.md)
