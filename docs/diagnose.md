# 11B　SOR 國外帳務空表排查

**收到零列，能確認的只有這次查詢回了幾列。** 別把空表寫成零部位或零損益。從這裡學會看回覆、辨別日期、核對帳戶，最後決定該查程式、查私人報表，還是請券商協助。

[完整教材 ZIP](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)　·　[七項指令產生器](foreign.md)　·　[診斷程式](../live/diagnose.py)　·　[每日用量](usage.md)

<!-- reply-example -->

## 1. 先辨認手上這張表

假設一筆海外期貨上週開倉，今天才平倉。同一個商品可能出現在昨日部位和當日沖銷，卻不再出現在目前未平倉。若只看到成交紀錄，還要確認開平倉、對應數量與券商報表日期。

| 你的問題 | 只選這一項 | 私下如何比對 |
| --- | --- | --- |
| 現在還有多少留倉 | `QINVF` 未平倉餘額 | 同一時間、帳戶、交易所、商品、月份及買賣別。讀 `BCOPTQTY`、`SCOPTQTY`，委託量不能代替留倉量 |
| 留倉來自哪些成交 | `QOpnPosF` 未平倉明細 | 核對 `TRDDT`、`BS`、`OTQTY`。只把相同合約、方向、履約價與買賣權的明細加總，對回餘額 |
| 券商當日報表有沒有沖銷 | `QOIF` 當日沖銷 | 查「國外已沖銷」及 `OSQTY`。只有開倉、掛單或撤單，不能預期一定出現沖銷 |
| 某段期間有沒有沖銷 | `QHOIF` 歷史沖銷 | 同看 `TRDDT`、`OSTRDDT`、`ORDDT`。先看第 3 節，再用相同帳戶、日期口徑和報表比對 |

`QYINVF` 與 `QYOpnPosF` 是昨日報表。既有結果若能讀出資料，表示那次連線可取得特定國外資料，仍不能證明今天有部位、已發生沖銷，或其他作業全數開放。海外跨夜、假日、結算與入帳可能使日期不同，先確認券商定義。

## 2. 不用帳密，重播十種回覆

解壓 ZIP，在看得到 `live` 和 `maclab` 的教材根目錄開啟終端機。安裝 [Python 3.11 以上](setup.md)，只用標準函式庫。以下指令都不連線，電文 0 次。

### Windows PowerShell

```powershell
py -3.13 -m live.diagnose
py -3.13 -m unittest discover -s tests -p test_diagnose.py
py -3.13 -m live.usage
```

### Mac 終端機

```bash
python3 -m live.diagnose
python3 -m unittest discover -s tests -p test_diagnose.py
python3 -m live.usage
```

第一個合成案例應顯示下列結構。把 SDK 欄位和原始回覆分開讀，兩者都來自**同一次回呼**。這能檢查解析過程，無法獨立證實券商資料庫的內容。

```text
ZERO_ROWS | SDK.RowCount=0 RAW.RowCount=0 SDK.rows=0 RAW.rows=0 RAW.header=no
```

- `RowCount` 是表格屬性宣告的筆數，`rows` 是實際讀到的資料列數。`SDK` 來自原生表格，`RAW` 來自 `OrigResult`。`RAW.header` 專指欄名列。
- `0` 代表明確零筆，`present` 代表有筆數，`NA` 代表缺少證據或檢查已中止。程式用確切筆數比對後才遮蔽。遇到警告時不繼續猜其餘欄位。
- 第六個案例故意讓兩個筆數不一致。最後一個案例可解析，但兩個成交日期分屬不同區間。

試把下列內容存為根目錄的 `check_reply.py`。Windows 用 `py -3.13 check_reply.py`，Mac 用 `python3 check_reply.py`。你應該看到前兩項都是 `UNKNOWN`，最後一項 `PARSED CHECK` 表示可以進入對帳步驟。

```python
from live.diagnose import examples

for reply in examples():
    if reply.code in {"ZERO_ROWS", "COUNT_MISMATCH", "PARSED"}:
        action = "CHECK" if reply.code == "PARSED" else "UNKNOWN"
        print(reply.code, action)
```

## 3. 先分清歷史沖銷的三種日期

V1R6 列出 `SDATE`、`EDATE` 作為起訖日期。只憑欄位名稱，無法確定某一環境按哪個回覆欄位篩選。以下為合成練習，查詢期間設為 1 月 2 日至 5 日。

| 日期欄位 | 規格名稱 | 合成值 | 診斷結果 |
| --- | --- | --- | --- |
| `TRDDT` | 成交日期 | 2026-01-02 | `in` |
| `OSTRDDT` | 平倉成交日 | 2025-12-31 | `out` |
| `ORDDT` | 資料日期 | 2026-01-08 | `out` |

這組日期故意讓平倉欄較早，練習遇見和直覺不同的欄位排列。請保留原欄名，不要對調日期，也不要用 `ORDDT` 補成交日期。`in` 表示整批該欄都在含首尾的區間內，`out` 表示都在區間外，`mixed` 表示部分落在區間內，`NA` 表示該欄有缺值。

**如何驗證篩選依據**　先使用已有的私人結果，不必重查。若已經有同一期間的整段和兩份分段報表，核對分段合併後的列與重複筆數。再找一筆兩個成交日期不同的沖銷，核對它出現在哪張單日表。兩天都可能有其他紀錄，只看「是否空表」會得出錯誤結論。

若同一筆只出現在 `TRDDT` 那天，而且整段資料的 `TRDDT` 都在區間內，這支持該次查詢按 `TRDDT` 篩選。仍需向券商核對服務版本、報表日與沖銷配對規則，別把此觀察推廣到所有帳戶或 `QOIF`。

- `DATE_REVIEW` 表示可解析，但只有一種成交日期整批落在範圍內。先核對每筆，避免把跨期資料直接相加。
- `DATE_MISMATCH` 表示兩種成交日期都無法完整涵蓋這批資料，或原文和 SDK 的日期欄不一致。這是教材的保守檢查，整批停止採用。
- `ORDDT` 只供比對。資料日期可能是查詢當天。相同沖銷可能同時出現在 `QOIF` 與 `QHOIF`，以及重疊的歷史區間。不要重複計入損益。

## 4. 連線前先確認用量與帳戶

已有足夠的私人報表可以跳到第 6 節。需要實際操作時，依[第 11A 課](foreign.md)從[永豐期貨下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)取得相符的 SOR 套件。帳務只用 SOR。這裡不需要 MDC 行情連線、下單憑證或私人 App 的密碼檔。

1. 先查 `live.usage`，合併其他主機、程式及本人已用次數。[教材上限](usage.md)暫定台北日期每日 1,000 次，實際規範以券商為準。每個連線查詢指令預留 2 次，含登入和單一查詢。`--diagnose` 只分析原來的回覆，不另送電文。四項各做一次共 8 次。重跑另計，失敗也不退回預留。
2. 完成下面其中一個平台的載入檢查。看到 `MATCH` 和 `PROBE OK` 後再選一項。`check` 與 `probe` 沒有登入，請勿把四行實際查詢一起貼上。
3. 在私人終端機操作。Mac 按提示輸入核發的 `AppName`、`AppVersion`、`SysId`，兩平台再依提示輸入 SOR 主機與埠、登入代號、密碼。登入後確認 `SOR ApReady`，再從當次清單選本人有國外期權資格的帳戶。
4. `Mkt & 0x08` 代表可辨識國外期權帳戶，明示禁止 API 的列會排除。國內清單和國外清單可能順序不同。比對同一券商、帳號及子帳，不能只看選單第一列。清單顯示帳號末三碼、子帳末兩碼，無法辨認就按 Ctrl+C。
5. 在第 5 節只選符合需求的一行。`QHOIF` 的日期是語法示例，請自行改成可查且有對帳證據的短區間。若只用既有對帳單比對，跳過這個指令。教材不會自動掃描日期或輪詢。

### Windows x64 的 PowerShell

先依[第 6 課](connect.md)安裝 64 位元 Python。已有虛擬環境可略過第一行。替換檔案路徑後在同一個視窗操作。

```powershell
py -3.13 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
$sdk = "$HOME\Downloads\PySor.zip"
& $py -m live check --sdk $sdk
& $py -m live probe --sdk $sdk
```

### Mac Intel 或 Apple Silicon 的終端機

先依[第 9 課](mac.md)準備本機 Docker Desktop 或 Colima。下面用 Linux amd64 的 SOR 元件。Colima 請把 `CTX` 改為自己的本機 context。`SOR` 也可指向合法解壓的 Linux C++-64 元件目錄。

```bash
CTX=desktop-linux
SOR="$HOME/sor-mdc-sdk/SorAPI.zip"
python3 -m maclab prepare --context "$CTX"
python3 -m maclab doctor --context "$CTX"
python3 -m maclab check --sor-sdk "$SOR"
python3 -m maclab probe --context "$CTX" --sor-sdk "$SOR"
```

## 5. 單項診斷指令

兩個平台共用[接收器](../live/sor.py)、[查詢鍵名](../live/foreign.py)與[診斷規則](../live/diagnose.py)。只允許唯讀帳務，使用 `0x80` 及限定作業。`--diagnose` 適用七項國外查詢，不能和 `--show-values` 或 `--login-only` 合用。可回[指令產生器](foreign.md)勾「加印空表診斷」。

### Windows PowerShell，四選一

```powershell
& $py -m live sor --sdk $sdk --task QINVF --diagnose
& $py -m live sor --sdk $sdk --task QOpnPosF --diagnose
& $py -m live sor --sdk $sdk --task QOIF --diagnose
& $py -m live sor --sdk $sdk --task QHOIF --start-date 2026-01-02 --end-date 2026-01-05 --diagnose
```

### Mac 終端機，四選一

```bash
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QINVF --diagnose
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QOpnPosF --diagnose
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QOIF --diagnose
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QHOIF --start-date 2026-01-02 --end-date 2026-01-05 --diagnose
```

回覆配對成功才會印出 `DIAG` 和 `WorkID=matched`。主程式仍顯示可選帳戶數、遮蔽尾碼及解析成功的筆數。診斷列不列出實際帳號、商品、金額、查詢日期或原始訊息。查退出碼用 Windows 的 `$LASTEXITCODE` 或 Mac 的 `echo $?`。連線查詢回傳 0 表示步驟完成，3 表示結果不完整。離線練習則是跑完全部案例就成功。

## 6. 從訊息決定下一步

下表是教材的診斷分類。文字提示只是線索，沒有替券商的數字錯誤碼自行定義業務含義。

| 看到什麼 | 如何排查 |
| --- | --- |
| 沒有 `ApReady` 或沒有可選帳戶 | 先核對環境、網路、應用識別及國外 API 資格。清單缺帳戶時，不能自行改帳號補查 |
| 逾時或沒有配對的 `WorkID` | 無法確認是哪次回覆。停止操作，核對連線及版本。不要套用前一筆結果 |
| `ZERO_ROWS` | SDK 與原文均明示零列。若本人同一範圍報表也空，結果相符。若有應出現的留倉或沖銷，確認報表日、子帳及服務權限 |
| `EMPTY_TABLE` | 空表缺少可交叉核對的筆數或原文。保留未知，無法分辨無資料與回覆缺漏 |
| `ACCESS_HINT` | 有明示未授權、權限不足等文字。向券商查該環境、帳戶與單一作業資格。只登入成功不夠 |
| `INPUT_HINT` | 有參數、格式或日期提示。先回頭核對作業、大小寫、前導零與日期，別試送任意鍵名 |
| `SERVICE_MESSAGE` | 有其他訊息或異常代碼，可能涉及限制或截斷。停止重送，先查服務狀態 |
| `COUNT_MISMATCH` | 表格屬性、SDK 列數和原文列數互相矛盾。檢查截斷、回呼生命週期與版本 |
| `SCHEMA_MISMATCH` | 找到多張表、異常表名、重複欄名、未知屬性或欄位形狀不同。依下一節檢查格式 |
| `ROW_REJECTED` | 收到列卻無法核對作業、帳戶、必要欄位或格式。不能略過出錯那一列 |
| `DATE_MISMATCH` | 依第 3 節核對兩種成交日期。不要將資料日期當成篩選日，也別把異常列強制留在報告 |
| `PARSED` | 允許的欄位通過。若同時有 `DATE_REVIEW`，先確認報表期間。即使通過也不能推論資料已完整入帳 |

**私人對帳流程**　先在本人終端核對相同環境、帳戶和子帳。再核對報表種類、交易日、入帳時間與契約。如本人對帳單有明確交易而回覆仍空，可透過[永豐期貨官方管道](https://www.spf.com.tw/contactUs/list.html)詢問下列問題，敏感資料只在官方身分驗證後按需要提供。

> 使用 SOR 的〔作業名稱〕，已確認國外期權帳戶及子帳，回覆已配對，分類為〔診斷代碼〕。請協助確認這個作業的查詢權限、無資料與無權限的回覆差異、報表切日、可查期間及入帳時間。若為 QHOIF，請確認 SDATE 與 EDATE 實際依據哪個欄位。

請勿在 GitHub、班級群組或公開截圖張貼登入資料、清單尾碼、服務位址、真實電文或私人對帳單。公開討論可以用第 2 節的合成案例編號。

## 7. 給要維護 Python 的學員

1. [請求組裝](../live/records.py)保留前導零。`QINVF`、`QOpnPosF` 按輸入表使用 `bkno/ivac/subac`，`QOIF`、`QHOIF` 使用 `Bkno/Ivac/Subac`。無子帳省略，有子帳才補足七碼。`QHOIF` 的 CLI 日期 `YYYY-MM-DD` 轉成 `SDATE/EDATE` 的 `YYYY/MM/DD`。同日起迄也要兩個欄位。
2. 對照 [V1R6、查詢使用範例及 Socket 文件](sources.md)。不同示例有小寫帳戶鍵及空白子帳的寫法。要判斷差異，先看同一範圍有資料的對照，兩次都空的證據有限。公開程式只採固定規格，無自動替換參數或重查功能。
3. 回呼內先配對 client 與 `WorkID`。用 `CSorTaskResult_TableCount` 核對表數，再以 `CSorTaskResult_NameTable` 找 `records`。用 `CSorTable_Properties` 和 `CSorProperties_ToString` 讀出 `RowCount`，分別核對 `CSorFields_Count` 與 `CSorTable_RecordsCount`。
4. 只在回呼有效期間讀 `CSorTaskResult_OrigResult`。原文按換行分段，首行可標示編碼。`0x02` 開頭是表名行，表名與屬性可用 `0x04` 分隔。`0x03` 開頭是欄名行，`0x01` 分隔各欄，欄名後也可能有 `0x04` 附帶的屬性。SDK 屬性字串另用 `0x01`。若只找欄名行，就會漏掉「明示零列」的資訊。
5. 原文與 SDK 衝突時停止。SDK 完全沒有表格時才允許從受支援的單張原文表讀取資料。每一列必須再核對身分、作業與必要欄位。歷史沖銷同時有兩份資料時也逐列比對三個日期。可看[分類測試](../tests/test_diagnose.py)和[原生回呼重播](../tests/binding_replay.py)。

[回到七項查詢](foreign.md)　·　[查閱 SOR 介面](sorapi.md)　·　[一般故障排除](troubleshooting.md)
