# 04　讀懂委託與成交回報

查作業鍵名、回報事件和欄位來源，可對照 [SOR 作業與動態表格](sorapi.md)及[指令速查](reference.md)。

這一課只重播合成事件。假設已有一筆 2 口委託，先收到確認，後來斷線又回補。你要判斷哪些事件會改變已確認的成交數。

## 1. 先預測，再重播

```bash
python -m lab reports
```

| 順序 | 教材狀態 | 事件 | 已確認成交 |
| --- | --- | --- | ---: |
| 1 | `PENDING` | 等待回覆 | 0 |
| 2 | `ACKED` | 此例收到正向請求確認 | 0 |
| 3 | `WORKING` | 新單回報已判讀為有效委託 | 0 |
| 4 | `PARTIAL` | 收到 F1，成交 1 口 | 1 |
| 5 | `DUPLICATE` | 回補再次出現 F1，忽略重複事件 | 1 |
| 6 | `FILLED` | 新的 F2 再成交 1 口 | 2 |

`DUPLICATE` 是這次事件的處理結果。第 5 步之後，委託本身仍是 `PARTIAL`。以上字串屬於教學模型，券商實際狀態請核對 `OrderSt`、`ReqStep` 和對應訊息。

## 2. 分開看確認、回報與回補

| 原生項目 | 用途 | 監看程式應採取的動作 |
| --- | --- | --- |
| `0x80` | 送出查詢作業 | 等待 `OnSorTaskResultEvent` |
| `0x81` | 帶請求確認的委託要求 | `OnSorRequestAckEvent` 中分辨接受或拒絕，保留 `ReqSeqNo` 與 `SorRID` 的關係 |
| `0x83` | 申請委託及成交回補 | 在 `OnSorReportEvent` 合併回補內容，另辨識回補完成通知 |
| `0x84` | 沒有請求確認的委託要求 | 此教材不使用，也不將其當成重試方式 |

委託確認可能帶拒絕訊息。正向確認只說明該層接收請求，成交要看對應的成交回報。逾時時請先回補並對帳，原請求有可能已被處理，切勿因等待過久自動重送。

## 3. 讀懂表格名稱

登入後用當次回傳的表名、ID、欄位順序及市場判讀。下列是 [原生文件](sources.md) 的典型名稱，不能把表 ID 固定寫進程式。

| 用途 | 國內期權 | 國外期權 |
| --- | --- | --- |
| 新單要求 | `REQ:TwfNew` | `REQ:FrfNew` |
| 改量與改價要求 | `REQ:TwfChgQty`、`REQ:TwfChgPri` | `REQ:FrfChgQty`、`REQ:FrfChgPri` |
| 新單和異動回報 | `RPT:TwfNew`、`RPT:TwfChg` | `RPT:FrfNew`、`RPT:FrfChg` |
| 成交回報 | `RPT:TwfDeal` | `RPT:FrfDeal` |
| 委託回補 | `ORD:TwfOrd` | `ORD:FrfOrd` |
| 成交明細回補 | `DDS:TwfOrd` | `DDS:FrfOrd` |

判讀國內成交時，`DealQty` 表示這次成交量，`CumQty` 是累計量，`LeavesQty` 是剩餘量。不可把每次的累計量相加。刪改委託也可能改變剩餘量，不能用剩餘量歸零直接推斷全部成交。

## 4. 注入一筆衝突

```python
from lab.model import Order

order = Order("SIM-A", 2)
order.ack(True)
print(order.state, order.filled)
order.confirm()
print(order.fill("SIM-A", "F1", 1))
print(order.fill("SIM-A", "F1", 1))
print(order.fill("SIM-A", "F1", 2))
print(order.filled)
```

預期為 `ACKED 0`、`PARTIAL`、`DUPLICATE`、`RECONCILE`、`1`。相同識別碼帶入矛盾數量時，先保留最後能證實的成交，等待核對。

教材中的 `F1` 只在單筆模擬委託內唯一。真實環境需確認成交識別碼的唯一範圍。例如國內回報可檢查 `DealUniKey`，並連同市場、帳戶、交易日與原委託關聯鍵核對。若由不同來源收到的欄位無法穩定配對，應停止累加並對帳。

## 5. 練習斷線處理

記錄最後確認的事件，標記未確認狀態。重新登入後，先讀回當次表格，再按授權回補，將回補和主動回報合併去重，最後用券商委託、成交及未平倉查詢交叉核對。回補結束通知只能說明該次回補流程結束，仍要檢查資料是否一致。

**範圍**　本課省略跨日、複式腿別、成交更正、撤銷與完整拒單狀態。模型遇到不支援的順序會轉向對帳，不應作為正式交易引擎。

[上一課　SOR 帳務](sor.md)　·　[下一課　整合驗收](integration.md)
