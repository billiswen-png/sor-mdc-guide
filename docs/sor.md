# 03　查詢 SOR 帳務

查作業鍵名、回報事件和欄位來源，可對照 [SOR 作業與動態表格](sorapi.md)及[指令速查](reference.md)。

這一課先練習回答「有沒有收到屬於這次查詢的有效資料」。如果資料表沒回來，畫面應顯示未知。只有明確回傳的數值零，才能顯示成零。

## 1. 看一次交錯回覆

```bash
python -m lab sor
```

1. `OnSorConnectEvent` 通知連線狀況。請先判斷錯誤訊息。
2. `OnSorApReadyEvent` 到達後，讀取本次 `SgnResult` 的帳戶與表格資訊，核對權限和流量限制。
3. 追蹤第 7 號 `QBal` 查詢。狀態為 `PENDING`。
4. 第 6 號回覆晚到，判為 `UNMATCHED`。第 7 號仍在等。
5. 第 7 號回覆有 `MCODE=NTX` 與 `BALN=0`，判為 `PARSED`。
6. 第 8 號 `QINV` 查詢只有狀態訊息，缺少可解析的表格，判為 `UNKNOWN`。

本課使用的序號是模擬的關聯鍵。原生介面須保留自訂作業識別碼及其對應的工作階段、作業、帳戶和送出時間。不能把回呼抵達順序當作識別碼。

## 2. 選擇要問的問題

| 業務問題 | 作業名稱 | 第一個要檢查的差異 |
| --- | --- | --- |
| 國內權益數 | `QBal` | 幣別 `MCODE` 與權益欄 `BALN`。勿把可動用餘額當成權益 |
| 國內未平倉 | `QINV` | `QSUM` 的彙整或明細模式，以及 `OQTY` 未平倉口數 |
| 國外權益數 | `QBalF` | 回覆可能有多個幣別。勿直接跨幣別相加 |
| 國外未平倉餘額 | `QINVF` | 看餘額，逐筆明細另查 |
| 國外未平倉明細 | `QOpnPosF` | 核對商品、方向和交易日 |
| 國外昨日狀態、昨日明細 | `QYINVF`、`QYOpnPosF` | 核對報表基準日 |
| 國外當日、歷史沖銷 | `QOIF`、`QHOIF` | 歷史查詢另查日期範圍與授權 |

以上名稱來自 [SOR V1R6 查詢作業表](sources.md)。實際可用範圍依環境與帳戶而定。本課的離線模型示範 `QBal` 和 `QINV`。[第 11A 課](foreign.md)有國外七項的離線練習及實際查詢。

## 3. 依欄名取值

以下程式先給一張欄序刻意調換的表，再把缺欄的表送進同一個模型。存成 `practice.py` 後執行 `python practice.py`。

```python
from lab.mapping import task_rows
from lab.model import Inquiry

q = Inquiry(ready=True)
q.begin(7, "QBal")
rows = task_rows("QBal", ["BALN", "MCODE"], [["0", "NTX"]])
print(q.finish(7, "QBal", ok=True, rows=rows))

q.begin(8, "QINV")
rows = task_rows("QINV", ["DQTY"], [["3"]])
print(q.finish(8, "QINV", ok=True, rows=rows))
```

你應該看到 `PARSED`、`UNKNOWN`。把 `DQTY` 換成 `OQTY`，第二行才會成為 `PARSED`。這兩欄分別表示成交口數及未平倉口數，不能互換。

`PARSED` 只表示通過這個小練習的格式檢查。實務上還需核對帳戶、商品、方向、幣別、資料日期、回覆是否完整，並以券商提供的對帳畫面驗證。教材只保留最小投影，不能拿來計算可用資金。

## 4. 接到自己的唯讀程式時

- 使用單一待處理查詢。先登記查詢識別碼，再送出。收到拒絕或逾時就將這次結果標為失敗或未知，避免舊數值繼續顯示成最新。
- 原生 `0x80` 是作業查詢。接收 `OnSorTaskResultEvent`，先驗證作業與結果狀態，才讀表頭和資料列。將表格轉成 `task_rows` 的輸入前，先檢查是否屬於本次工作階段及指定帳戶。
- `TaskResult` 有內容，封裝的表格卻是空的時候，請檢查編碼和解析器。不能用空字串或預設值 0 填補。不要在公開畫面印出原始封包。
- 若連線中斷，使所有未決查詢失效。重新登入時重新讀取帳號表，不能沿用舊的表格物件或回呼指標。

**自我檢查**　如果 `QBal` 顯示 0，能否推斷沒有持倉？不能。部位要看對應的未平倉查詢，權益與部位是兩種不同的資料。

[上一課　MDC 行情](mdc.md)　·　[下一課　委託與回報](reports.md)
