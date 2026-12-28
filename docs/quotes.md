# 07　登入 MDC 並訂閱即時行情

本課使用 TAIFEX 國內期貨的單一商品，示範從當次商品檔選約，取得單次快照，接著辨認訂閱初始化與即時更新。執行前請先完成 [環境與 DLL 測試](connect.md)。

## 1. 從教材根目錄啟動

在 PowerShell 設定兩個路徑。若檔名不同，請改用實際檔名。

```powershell
$py = ".\.venv\Scripts\python.exe"
$sdk = "$HOME\Downloads\PySor.zip"
& $py -m live mdc --sdk $sdk --root TXF --seconds 30
```

`--root` 是當次商品檔的商品根，預設 `TXF`。若已確認具有對應行情權限，可改成 `MXF`。`--seconds` 是訂閱受理後的觀察時間，允許 5 至 300 秒。請挑選有交易的時段驗收。

## 2. 登入並選擇契約

1. 依提示輸入券商提供的 MDC 主機和埠、登入代號及密碼。三項都不回顯。沒有 `https://` 前綴。
2. 等 `MDC Complete (20)`。遇到 `state=30` 或其他連線錯誤時先核對帳戶，不要連續嘗試。
3. 程式以 `TAIFEX` 和指定商品根查詢主檔，按台灣日期排除未上市、已過最後交易日或無法判定日期的契約，列出可選編號。
4. 讀取商品代碼與最後交易日。輸入清單上的**編號**並按 Enter。當天到期的合約仍可能列在清單上，請自行核對是否已結束交易。若不確定可按 Ctrl+C 中止。

## 3. 看懂每一行輸出

下面是合成的終端機示意。實際商品和次數以當次服務回覆為準。

```text
MDC Complete (20) | 已就緒
SNAPSHOT | 單次快照 數值已遮蔽
已受理訂閱，觀察 30 秒。每秒最多顯示一次即時更新。
BASELINE | 訂閱初始化 數值已遮蔽
REALTIME | TRADE_UPDATE 數值已遮蔽
即時回呼 3 次，可信成交更新 1 次。
MDC 已要求解除訂閱，回傳碼 0
MDC 已結束。
```

| 畫面 | 程式實際檢查 |
| --- | --- |
| `SNAPSHOT` | 第 2 號快照的 handle、識別碼、交易所、商品、錯誤碼與筆數符合 |
| `BASELINE` | 訂閱首筆有有效總量，建立比較基準 |
| `REALTIME` | 原生回呼帶有即時旗標。可能同時有批次末筆旗標 |
| `TRADE_UPDATE` | 日期、時間、價格、現量、總量有效，總量有更新且高於基準 |
| `INCOMPLETE` | 只有快照、沒有後續即時更新、缺少必要欄位或總量重設，尚無法證實完整流程 |

程式每秒至多印一筆即時更新，摘要按接收到的事件累計。一次回呼可能涵蓋多筆成交，不能用回呼數推算成交筆數。

## 4. 在自己的終端機看價格

若有權限且需要核對欄位，在**第一次執行時**即可把啟動指令換成下列版本，無須另做一次登入。請勿在螢幕共享、課堂投影或錄影環境使用。

```powershell
& $py -m live mdc --sdk $sdk --root TXF --seconds 60 --show-values
```

`Date`、`Time`、`LastPrice`、`Volume`、`TotalVolume` 保留 SDK 的原始數值。缺少的欄位會標成 `NA`。解讀時間與價格前請核對交易所時區、時段及報價單位。

想把分 K 存到電腦並接續更新，請在這支程式結束後前往[第 12 課](history.md)。該課使用獨立的歷史與即時歷史介面。

## 5. 沿著 Python 原始碼看一次

打開 [live/mdc.py](../live/mdc.py)，依下列順序讀。這支程式透過官方 `PyMdcApiC.py` 宣告呼叫 DLL。

| 函式 | 學習重點 |
| --- | --- |
| `Market.session` | 初始化、關閉 MDC 記錄、保留 listener 並關閉自動重連 |
| `Market.login` | 等待同一 handle 的 `Complete`。登入等待上限 25 秒 |
| `Market.catalog`、`available` | 對應第 1 號主檔請求。在回呼有效期間複製契約代碼與日期 |
| `Market.snapshot` | 獨立配對第 2 號單商品快照 |
| `Market.change`、`quote_values` | 訂閱 `Deal` 類別，依 `Exist` 與 `Update` 取欄位，交給 [第 2 課模型](../lab/model.py) |
| `Market.watch` | 統計事件並分辨是否達到驗收條件。離開工作階段時對有效訂閱提出解訂閱，再關閉連線與釋放元件 |

**沒有即時成交時**　請核對當次主檔、有效交易時段、授權及總量旗標。只有快照時可以繼續學帳務，但請把行情驗收留在待確認狀態。若要調整查詢或訂閱呼叫速率，須符合自己的授權。

[上一課　環境與登入](connect.md)　·　[下一課　查詢 SOR 帳務](ledger.md)　·　[錯誤碼排查](troubleshooting.md)
