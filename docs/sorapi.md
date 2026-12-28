# SOR 作業與動態表格

**先決定要查的是權益、部位還是事件。** `QBal` 查權益，`QINV` 查未平倉，`OnSorReportEvent` 屬於回報。查到金額為 0，不能推論沒有部位。收到要求確認，也不能推論已成交。

[查函式和表格](reference.md)　·　[兩平台執行指令](commands.md)　·　[Windows 帳務](ledger.md)　·　[Mac 帳務](macledger.md)

## 1. 從應用就緒到離線核對

| 階段 | 介面和使用方法 | 驗收 |
| --- | --- | --- |
| 建立 | `CSorClient_Create` 綁定處理器及上下文。Windows 訊息迴圈版本另有 `Create_OnMessageLoop` | 取得有效物件，保留處理器和回呼 |
| 登入 | `CSorClient_Connect` 帶端點、應用程式名稱與版本、系統識別和互動輸入的憑證資料 | 檢查 `OnSorConnectEvent` 與 `CSorClient_State`，2 只到 Connected。須等 `OnSorApReadyEvent` 和 3 |
| 選帳戶 | `CSorClient_SgnResult` 取得當次結果，`CSorTaskResult_NameTable` 找 `Accs` | 以 `Mkt`、`AcNo` 及適用的 API 資格欄檢查，保留前導零，由本人選擇 |
| 查詢 | `CSorClient_SendSorRequest` 在教材內只用 `0x80`，一次一筆，先記待回覆的 client 與序號 | 送出回傳 true 後還要等 `OnSorTaskResultEvent`。20 秒逾時就保留未知，不重送 |
| 解析 | `CSorTaskResult_WorkID` 配對。國外 `records` 與 `OrigResult` [交叉比對](diagnose.md)表頭、筆數與歷史沖銷日期，僅在 SDK 缺表時由受支援的單張原文表取值 | 拒絕不符的身分、重複欄、非空錯誤或不完整資料。不可把空回覆當作 0 |
| 清理 | `CSorClient_Disconnect`、`CSorClient_Delete` | 結束舊的請求和物件。下次登入重建欄位與帳戶對照 |

[實際接收器](../live/sor.py)只處理連線、就緒、作業結果三個事件。其他事件在此接收器沒有交易處理邏輯。`SorClient.connect` 是 PySor 高階範例，可能另外啟動回補。教材直接使用原生唯讀流程，`--login-only` 到登入及帳戶辨識就結束。

## 2. 一筆查詢的三種識別

假設你只在終端機選了 `--task QINV`。即使它是未平倉查詢，當次也可能用序號 1。不要用序號猜測業務種類。

| 名稱 | 這一層代表什麼 | 常犯錯誤 |
| --- | --- | --- |
| `--task` 或高階 `send_task_request(work_id, args)` 的第一個參數 | 業務名稱，例如 QINV。高階封裝的 args 為鍵值對清單 | 把這個 work_id 當作回呼序號 |
| `CSorTaskResult_WorkID` | 應用在本次連線分配的自訂關聯碼。PySor 會另配流水號 | 只按到達順序配對，或接受前一次登入的回覆 |
| `TASKID` | 作業結果可能另附的業務名稱欄，如 QINV | 只看到 TASKID 就略過 client、序號、帳戶與錯誤檢查 |

若回覆帶有 `TASKID`、`BKNO`、`IVAC`、`ACNO` 或 `SUBAC`，[解析器](../live/records.py)會驗證其一致性。缺少身分欄時，程式只能靠會話、請求序號與其餘欄位確認。`PARSED` 表示符合本課解析條件，仍要在私人環境與本人券商畫面核對。

## 3. 九項帳務作業和一份結果表

本節依 SOR C# V1R6 的作業表整理。表中「帳戶」指登入結果對應的券商、帳號及適用時的子帳。原文件部分國外表寫作 `Bkno / Ivac / Subac`，其他表為 `bkno / ivac / subac`。不要假設大小寫可互換。國內教材沿用原有的空子帳鍵。國外依 V1R6 在無子帳時省略，有子帳時用七碼數字並補前導零。若兩者不一致，先向券商核對。

| 作業 | 目的與輸入 | 先看這些回覆欄 | 教材連線 |
| --- | --- | --- | --- |
| `QBal` | 國內權益。帳戶與 `MCODE`，本課固定 NTX | `MCODE`、`BALN` 權益，`EXAMT` 為可動用餘額 | 支援 |
| `QINV` | 國內未平倉。帳戶與 `QSUM`，本課固定 Y 彙整 | `SYMB`、`SIDE`、`OQTY`。`MSG` 可能提示筆數限制 | 支援 |
| `QBalF` | 國外權益。帳戶與 `CURRENCY` | `DBALN` 權益、`DBALNE` 可委託額。ALL 可能含約當值，避免重複加總 | [國外查詢](foreign.md) |
| `QINVF` | 國外未平倉餘額。帳戶 | 商品、到期與買賣留倉量 `BCOPTQTY / SCOPTQTY` | [國外查詢](foreign.md) |
| `QOpnPosF` | 國外未平倉明細。帳戶 | `TRDDT`、`BS`、`OTQTY`，以逐筆明細對餘額 | [國外查詢](foreign.md) |
| `QYINVF` | 昨日國外部位狀況。帳戶 | `BSOPTQTY / SSOPTQTY` 為昨日買留與賣留 | [國外查詢](foreign.md) |
| `QYOpnPosF` | 昨日國外部位明細。帳戶 | `TDATE`、`TTIME`、`TRDQTY` | [國外查詢](foreign.md) |
| `QOIF` | 國外當日沖銷。帳戶 | `TRDDT`、`OSTRDDT`、`OSQTY`、`NETRTLOS` | [國外查詢](foreign.md) |
| `QHOIF` | 國外歷史沖銷。帳戶、`SDATE`、`EDATE`，日期 yyyy/mm/dd | 同看 `TRDDT`、`OSTRDDT`、`ORDDT` 及口數、費稅、淨損益，另核對[篩選日](diagnose.md) | [國外查詢](foreign.md) |

`QmgCommInfo` 在此版查到商品資訊**結果欄**，如 `EXG`、`COMNO` 與 `COMMNAME`，沒有足夠的請求定義。單列為結果格式，不能由此推定第十個可執行作業。若要使用未實作的作業，請先取得當期核准規格與帳戶資格。公開程式的 `--task` 接受表列九項。`both` 僅查國內兩項。請到[第 11A 課](foreign.md)選一項國外作業，確認帳戶市場位元、幣別及歷史日期。

### 用合成資料驗證截斷保護

```python
from live.common import Problem
from live.records import read_account, project

account = read_account("DEMO-00001")
row = {"TASKID": b"QINV", "SYMB": b"SIM.01", "SIDE": b"B", "OQTY": b"3"}
print(project([row], "QINV", account)[0]["OQTY"])
try:
    project([row, dict(row, MSG=b"incomplete")], "QINV", account)
except Problem:
    print("UNKNOWN")
```

應先印出 3，再印出 `UNKNOWN`。V1R6 的 `QINV` 結果表提到筆數限制可能透過 `MSG` 告知。教材採保守處理，任何非空 `MSG` 都不顯示該批帳務。這不表示所有訊息都是錯誤，請由本人核對。禁止把 `DQTY` 代替 `OQTY`、將錯誤文字當數字，或因為只看到部分列就自行推算剩餘部位。

## 4. 讀懂登入表和事件分工

`SgnResult` 是這一次登入帶回的資料。開發者可按 `TableCount → IndexTable → Table_Properties → Properties_Name` 找出表，再用 `Table_Fields → Fields_Count → Fields_IndexField → Field_Properties → Properties_Name` 建立欄名和位置對照。表的 ID、欄序、欄數都應在當次確認。`Accs` 與 `FlowCtrl` 等控制資訊和下列四族表格分開看。

| 族別 | 可能見到的名稱 | 如何讀 |
| --- | --- | --- |
| `REQ` | `TwfNew / TwfChgQty / TwfChgPri` 及對應 Frf 名稱 | 新單、改量和改價的定義。看到定義無法證明交易權限 |
| `RPT` | `TwfNew / TwfChg / TwfDeal` 和 Frf 對應表 | 區分原始要求、變更與成交。須把多次成交及重複回報分開 |
| `ORD` | `TwfOrd / FrfOrd` | 回補的委託狀態，不能直接當新增成交 |
| `DDS` | `TwfOrd / FrfOrd` | 回補的成交明細。先關聯委託再與即時回報去重 |

`Twf` 與 `Frf` 分別為這批資料的國內外期權表。到[速查頁](reference.md)選「登入表格」，可逐一查看 16 個表名及辨識欄位。索引不保存帳戶的表 ID 或實際資料。每次登入可見範圍可能不同。

## 5. 為什麼確認回覆不能代表成交

V1R6 將 `0x80` 列為指定作業，`0x83` 用於回補，另列有確認回覆的 `0x81` 和不回一般 ACK 的 `0x84` 委託訊息。教材不執行後三者。`OnSorRequestAckEvent`、`OnSorReportEvent` 和 `OnSorTaskResultEvent` 是三條不同事件路徑。用[第 4 課離線案例](reports.md)練習部分成交、重複回報和中斷後對帳。

也要辨識同名函式的不同語意。`CSorClient_SendSorRequest` 的布林值表示當次傳送結果。`CSorFlowCtrlSender_SendSorRequest` 的 false 可能表示已排入佇列，批次函式的數字也只代表立即送出的筆數。不得因此重送。`OnSorFlowCtrlFree` 是流控物件的事件，與 `CSorClientHandler` 的八個回呼分開。短時流控和[每日 1,000 次](usage.md)需分別遵守。

[閱讀 MDC 技術頁](mdcapi.md)　·　[驗證範圍和限制](coverage.md)　·　[查看原始依據](sources.md)
