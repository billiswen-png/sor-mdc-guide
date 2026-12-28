# 核對官方套件與唯讀串接流程

找一個名稱或代碼請用[指令速查](reference.md)。需要終端機指令請看[兩平台執行選單](commands.md)。從[覆蓋稽核](coverage.md)核對本版的宣告與限制，再按服務深入閱讀 [MDC](mdcapi.md) 和 [SOR](sorapi.md)。

Windows x64 請依序閱讀 [官方套件與登入](connect.md)、[訂閱即時行情](quotes.md)、[查詢帳務](ledger.md)。Mac 請依序閱讀 [本機容器與元件](mac.md)、[MDC 行情](macquotes.md)、[SOR 帳務](macledger.md)。本頁補充版本與介面的對照。

這一頁供有授權的開發者規劃自己的連線程式。前五課的 `lab` 是離線模型。以下操作分成可以在本機重現的檔案檢查，以及需要券商帳戶和相符元件的驗收步驟。

> 官網 PySor 包裡的 `PySorConsole.py` 含有 `send_order` 呼叫。請只用文字編輯器閱讀。要測試環境，先用下方的 `check-sdk`。它不匯入 PySor，也不要求密碼。

## 1. 選擇下載項目

從 [永豐期貨下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html) 搜尋下列名稱。請向 [永豐期貨](https://www.spf.com.tw/contactUs/list.html) 確認適用的測試環境、帳戶權限、版本、憑證、頻率與測試程序。若只有正式環境，不要用委託來測試連線。

| 網站項目 | 這次核對到的內容 | 用途 |
| --- | --- | --- |
| PySor | Python 範例、`SorApi.dll`、`libMDCApi.dll` 等 Windows x64 元件 | 讀懂 Python 與原生介面的交界 |
| SorAPI-20231208 | 原始 ZIP 目錄包含 C# 文件、Windows 元件、Linux 範例 | 選擇符合平台的 SOR 版本。加密檔案依官方授權取得開啟方式 |
| MDC報價1151109 | 目錄標示 `0.9.14.10`，內有 Windows、Linux、C#、VB.NET 壓縮檔及 `0.9.14.9` 手冊 | 取得 MDC API 文件、適用的標頭及元件 |

把官方原始 ZIP 和解壓後的元件放在本專案**外面**的私人目錄。課堂共用的 GitHub 資料夾只放教學檔。不要拿其他發行包的同名 DLL 覆蓋原檔。

## 2. 比對下載檔，不載入程式

從專案根目錄執行，將引號內的檔名換成自己的下載路徑。一次檢查一份原始 ZIP，不必改名或輸入解壓密碼。

```powershell
.\.venv\Scripts\python.exe -m lab check-sdk "$HOME\Downloads\PySor.zip"
```

```bash
.venv/bin/python -m lab check-sdk "$HOME/Downloads/PySor.zip"
```

| 結果 | 代表的事 | 下一步 |
| --- | --- | --- |
| `MATCH` | 跟本教材取樣 ZIP 的內容指紋及必要檔名相符 | 繼續核對平台和授權 |
| `REVIEW` | 找不到對應版本、檔案更新或重新壓縮 | 回到官網核對版本，查變動後才調整程式 |
| `ERROR` | 路徑、大小或 ZIP 格式不符 | 檢查下載是否完整，確認輸入的是原始 ZIP |

[檢查工具](../lab/sdk.py) 比對 SHA-256 與目錄項目，以 128 MiB 為本機讀取上限。指紋取自本教材下載樣本，並非供應商簽章。相符無法證明你的元件已成功載入或帳戶已開通。

## 3. 確認主機與 Python 架構

```bash
python -c "import platform,struct,sys; print(sys.version.split()[0],platform.system(),platform.machine(),struct.calcsize('P')*8)"
```

- **Windows**　這份 PySor 的 DLL 檔頭為 AMD64。以符合供應商要求的 x64 Python 對應 x64 DLL，並核對相依元件。此版 `PyMdcApiC.py` 在匯入時會依相對路徑載入 DLL。工作目錄要可控，只使用來源可信且相容的檔案。
- **Linux**　選用 Linux 發行包，核對處理器架構、標頭檔與共享函式庫及其相依版本。檢查 `file 路徑/libMDCApi.so` 與 `file 路徑/libSorApi.so`。Windows 的 PySor 範例不會自動改用 Linux 函式庫。
- **macOS**　[MDC 官方平台說明](https://www.x-uc.com/mdc/) 列出 Linux 與 Windows。第 9 至 11 課在 Mac 端使用 Python 啟動本機 Linux x86-64 容器，由容器中的 Python 載入 Linux 程式庫。請先確認個人授權允許這個執行環境。

分別記錄套件標籤、手冊版本、載入的程式庫版本。MDC 原生 `mdca_version` 和 `mdca_file_version` 用途不同。請以實際載入結果填寫，不要直接填壓縮檔名稱。

## 4. 先查介面層，再寫程式

以下 Python 方法只對應本次檢查的官網 PySor 包。`await` 代表等待非同步方法，其他方法的回傳值需另與回呼資料配對。

| 工作 | PySor 樣本 | 底層入口或事件 |
| --- | --- | --- |
| 行情登入 | `await MdcClient.connect(host, user, pwd)`，以物件呼叫 | `mdca_connection_start`、`connection_state` |
| 商品檔 | `commodity_request()` | `mdca_commodity_request`、`commodity_response` |
| 單次快照 | `quotation_request(exchange, commodities)` | `mdca_quotation_request`、`quotation_response` |
| 持續報價 | `quotation_subscribe(exchange, commodities)` | `mdca_quotation_subscribe`、`quotation_change` |
| 結束報價 | 本版高階類別未提供對應的公開方法 | 原生 `mdca_quotation_unsubscribe`、`mdca_connection_close` |
| SOR 登入 | `await SorClient.connect(host, user, pwd)`，以物件呼叫 | `CSorClient_Connect`、`OnSorApReadyEvent` |
| 帳戶 | `get_accounts()` | `CSorClient_SgnResult` 的 `Accs` |
| 作業查詢 | `send_task_request(work_id, args)` | `CSorClient_SendSorRequest` 的查詢類別、`OnSorTaskResultEvent` |

### 這一版封裝有三個值得先看的細節

1. `PyMdcClient.py` 的商品回呼統計筆數，沒有直接回傳可供選約的清單。快照查詢與訂閱初始化也會共用 `on_snapshot_quote`。若要精準配對，須在能取得原生來源和 `rid` 的層次保存資訊。
2. `PySorClient.py` 的登入流程會發起委託回補。等待高階 `connect` 的時間可能包含回補，不可只看一個布林值定位故障。該版作業回呼會印出原始內容，不能直接投影給全班。
3. 原生 API、Python 範例、第三方工作台是不同層。`Feed.change`、`Inquiry.finish` 與 `Order.fill` 只存在於這份教材。其他工具若提供 `get_snapshot` 等名稱，請查該工具自己的文件。

## 5. MDC 唯讀驗收

請在獨立的私人專案中建立接收器。以下是實作順序，保留回呼物件的生命週期，避免原生端還在使用時被回收。

| 步驟 | 實作要點 | 通過條件 |
| --- | --- | --- |
| 初始化 | `mdca_initial` 成功後設定 `mdca_listener`，用 `mdca_connection_create` 建立 handle | 取得有效 handle，記錄連線代次 |
| 登入 | 使用獲配端點與安全輸入的帳密，依版本選擇 `mdca_connection_start` 或 `start2` | 同一 handle 收到 `Complete (20)` |
| 商品 | `mdca_commodity_request(handle, rid, exchange, root, commodity)` | 所選交易所和完整合約確實存在，尚未到期且有權限 |
| 快照 | `mdca_quotation_request(handle, rid, exchange, list)` | 回呼的代次、rid、錯誤碼、商品和有效欄位都符合 |
| 訂閱 | `mdca_quotation_subscribe(handle, exchange, list, type_flag)` | 看見初始化快照，再分開確認有效的即時變動 |
| 結束 | 對有效連線以相同條件解訂閱，關閉，所有工作階段結束後 `mdca_terminal` | 不再消費過期事件，清空未決請求 |

Python 範例接收同一交易所的商品清單。此版 C 介面以 TAB 分隔商品代碼。第一次只用一個有效合約，從主檔選擇，不要照抄舊月份。對 `Mdca_Result`，負值表示失敗，非負值仍需另外看事件。初始化回傳布林值、建立連線回傳 handle，不能混用這套判斷。

### 把欄位轉換接到離線模型

在原生回呼內先驗證指標及傳入資料的生命週期，從該商品的 `Deal` 群組複製旗標與有效欄位。以下用合成數字示範轉換，無需匯入 DLL。

```python
from lab.mapping import deal_fields

values = {"Date": "D1", "Time": "09:00:02", "LastPrice": 52,
          "Volume": 2, "TotalVolume": 102}
data, updated = deal_fields(0x607, 0x400, values)
print(data["TotalVolume"], sorted(updated))
```

輸出應為 `102 ['TotalVolume']`。若資料缺欄，請保留無效狀態，後續處理見 [行情實作](mdc.md)。

### 若授權包含歷史行情

實作請從 [Windows 與 Mac 歷史查詢](history.md)開始，再看 [SQLite、CSV 與分 K](candles.md)及[即時歷史訂閱](follow.md)。[Python 原生介面](../bars/native.py)按版本核對結構大小與欄位位置。一般成交訂閱和分 K 訂閱有不同的回呼及解除方式。

`mdca_history_request` 使用獨立 `RequestId`。先選單一合約、短時段、明確時區、單一類別，將 `Realtime` 設為 0，避免混入後續即時資料。在 `history_response` 依序檢查識別碼、錯誤、資料類別、筆數與資料指標，再檢查排序、交易日、跨午夜和缺口。依該版規格處理分批回覆與取消。單列收盤旗標無法證明整個區間齊全，零筆也無法推論最早可得日期。

## 6. SOR 唯讀驗收

1. 建立獨立接收器並綁定連線、就緒、查詢結果與斷線事件。C 介面由 `CSorClient_Create` 開始，C# 類別用 `SorClient`。依供應商提供的應用程式與登入參數連線，禁止硬編碼帳密。
2. 在應用就緒事件中讀取當次登入結果。若帳戶不符合、查詢權限不足、限流規則無法確認，停止並記錄原因。不要自動選帳戶清單第一筆。
3. 只選一個已核准的唯讀作業，例如 `QBal`。登入結果中的券商與帳戶欄位對應 `bkno`、`ivac`，是否帶 `subac` 及幣別 `MCODE` 依作業與帳戶而定。請依當前文件取值並保留前導零。
4. 原生查詢保留自訂作業識別碼。PySor 的 `send_task_request` 接收作業名稱和鍵值對清單，樣本內部另配序號。若封裝沒有公開所需關聯資料，請在可取得識別碼的層次建立配對，且只保留一筆待處理查詢。
5. 收到 `OnSorTaskResultEvent` 後核對識別碼、查詢結果及對應帳戶。原生層可查 `CSorTaskResult_WorkID`、`CSorTaskResult_TableCount`、`CSorTaskResult_IndexTable`。在回呼內複製必要欄名及資料，轉成交給 [task_rows](../lab/mapping.py) 的清單。原始回覆不得寫入共用日誌。
6. 只在私人環境交叉核對幣別、基準時間及數值。結束後解開回呼相依性，依所用 SDK 版本釋放流控物件、斷線與回收用戶端。記錄個別通過項目，不以一個帳戶的結果推論其他帳戶。

`QBal` 能讀取不代表其他作業已授權。此處未包含簽章、委託傳送或實單驗收程式。驗收紀錄只填環境類別、版本、事件、是否配對、是否通過，不保存帳號、金額或行情。

[查閱常見問題](troubleshooting.md)　·　[資料來源](sources.md)
