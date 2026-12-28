# 11D　匯入永豐期貨對帳單，逐筆核對國外沖銷

一筆交易可能在上月成交、本月平倉。只查本月成交，月底對帳就可能少一筆。這一課用兩份獨立資料核對同一段期間，一份來自 SOR `QHOIF`，另一份來自永豐期貨對帳單的國外沖銷明細。

完成後開啟 `report.html`，就能從差額回查原始列號、兩個日期、商品、口數、手續費、交易稅和已實現損益。**匯入、配對和報表都在本機執行，電文 0 次。**

![國外歷史沖銷檢查結果。已找到跨月紀錄，淨額核算相符，尚未匯入獨立帳單](../assets/qhoif-review.png)

上圖整理自一次 SOR 登入與歷史查詢，僅顯示檢查狀態。淨額相符指回覆內的毛損益減去費稅後等於回傳淨額。還要匯入券商帳單，才能檢查兩份紀錄是否一致。

## 1. 準備同一帳戶的兩份明細

1. [下載 Python 教材](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)，完整解壓。新學員先做[第 1 課](setup.md)。在看得到 `reconcile` 資料夾的根目錄執行指令。支援 Python 3.11 以上，無須安裝 Excel 外掛。
2. 依[第 11C 課](reconcile.md)下載國外沖銷。記下含 `qhoif.sqlite3` 的批次資料夾。已下載過的完整批次可以直接使用。若另需補查，先看[每日用量](usage.md)，每批預留一次登入加未完成段數，每日合計上限 1,000 次。
3. 從券商寄送的電子對帳單或核准的帳務查詢介面找出同一個國外期權帳戶、子帳與期間的**逐筆沖銷**資料。對照原單的結算口徑。請保留原檔，另存一份工作副本。只有權益、月合計或未平倉餘額時，無法逐筆配對。
4. 在工作副本選取一個明細區，保留每一筆原始沖銷及兩個日期。請勿先依日期刪列、將同一天的成交合併、改成換匯後新臺幣，或把 QHOIF 自己匯出的檔案當作獨立帳單。

### 先確認取得的檔案

| 手上的檔案 | 做法 |
| --- | --- |
| CSV 或 TSV | 保留原始編碼。支援 UTF-8、帶 BOM 的 UTF-16 和 CP950。可指定逗號、分號或 Tab |
| Excel `.xlsx` | 使用純值明細，多張工作表時指定名稱。保留帳號、交易所及商品代碼為文字，避免前導零遺失。隱藏列與篩選掉的列仍會讀取 |
| `.xls`、含巨集或含公式的檔案 | 在本機確認來源，另存為無巨集的 `.xlsx` 純值副本。核對貼上值前後的日期、筆數、金額和小數位數 |
| 加密 PDF、網頁或只有月總數 | 使用券商核准方式開啟原件。若沒有可匯出的逐筆資料，請向[永豐期貨客服](https://www.spf.com.tw/contactUs/list.html)確認取得方式，或依原件逐列整理至 CSV，再逐列複查。不要將 PDF 改副檔名或上傳轉檔網站 |
| 已整理的商品幣別合計 | 用[第 11C 課的彙總核對](reconcile.md)。本課 `audit` 使用逐筆明細 |

永豐的[電子對帳單約定說明](https://www.spf.com.tw/upload/sinopac/spfDownloadContent/17db266b7e500000254e.pdf)包含加密 PDF 寄送方式。不同平台的匯出格式可能不同。以下欄名是程式支援的對應方式，請以手上的原件核對名稱、單位、買賣方向及費用正負號。

## 2. 先決定要核對哪個月

**按平倉月核對**時，選 `--basis close`，日期依 `OSTRDDT`。先從期初未平倉表與本月平倉明細找到相關成交日。下載範圍要涵蓋這些成交日，可能需要向前延伸。若回覆出現成交日晚於平倉日，也需核對是否要向後補查。不要自行交換兩個日期。

**按成交月核對**時，選 `--basis trade`，日期依 `TRDDT`。逐筆核對另一欄的平倉日，即使它落在其他月份也保留。`ORDDT` 是資料日期，`QTIME` 是查詢時間，兩者都不拿來選取對帳月份。

對帳起日和迄日都包含在內。批次可以涵蓋較長的歷史期間。程式先按兩邊各自的日期標記範圍，再檢查跨邊界的候選紀錄。兩側小計各自只採用期內列。

## 3. 在終端機檢查 QHOIF

逐行執行並輸入實際路徑和日期。路徑請填絕對路徑，不要另加引號。Windows 已依第 1 課建立 `.venv`。後續指令沿用同一終端機。以下先用平倉日。

### Windows PowerShell

```powershell
$py = ".\.venv\Scripts\python.exe"
$OUT = Read-Host "含 qhoif.sqlite3 的資料夾"
$FIRST = Read-Host "對帳起日 YYYY-MM-DD"
$LAST = Read-Host "對帳迄日 YYYY-MM-DD"
& $py -m reconcile preflight --out "$OUT" --basis close --start-date "$FIRST" --end-date "$LAST"
```

### Mac 終端機

```bash
printf '含 qhoif.sqlite3 的資料夾 ' && read -r OUT
printf '對帳起日 YYYY-MM-DD ' && read -r FIRST
printf '對帳迄日 YYYY-MM-DD ' && read -r LAST
python3 -m reconcile preflight --out "$OUT" --basis close --start-date "$FIRST" --end-date "$LAST"
```

`PRECHECK_ONLY` 表示還沒匯入帳單。先看 `segments.csv` 是否缺段，再看 `cross-month.csv`、`duplicates.csv` 與 `exceptions.csv`。若批次未完成，請回第 11C 課操作續傳。多個 QHOIF 批次使用 `--also`，方式見第 7 節。

## 4. 檢查 CSV 或 Excel 欄位

### Windows PowerShell

```powershell
$BILL = Read-Host "逐筆對帳單 CSV 或 XLSX 完整路徑"
& $py -m reconcile inspect --statement "$BILL"
```

### Mac 終端機

```bash
printf '逐筆對帳單 CSV 或 XLSX 完整路徑 ' && read -r BILL
python3 -m reconcile inspect --statement "$BILL"
```

這一步會印出表頭列、欄號對應、日期系統、可讀筆數與待修正列號，不列出帳號與金額。逐項對照下表。程式預設在前 80 列尋找表頭。若出現多個表頭，請指定明細區的起訖列。遇到同名欄位、欄位不足或多張工作表時，依下方指引選取。

| 欄位 | 在原始對帳單找什麼 | 核對方法 |
| --- | --- | --- |
| `TRDDT`、`OSTRDDT` | 成交日期、平倉成交日 | 分別保留。支援西元年月日、三位民國年與 Excel 日期序號。月日順序不明的縮寫請先改成 YYYY-MM-DD |
| `EXH`、`COMNO`、`COMYM` | 交易所、商品代碼、契約月份 | 機碼要與 QHOIF 一致。月份使用 YYYYMM 或 YYYY/MM，不用平倉月份代替 |
| `COMTYPE`、`CALLPUT`、`STKPRC` | 商品類別、買賣權、履約價 | 期貨為 0、選擇權為 1。選擇權兩個附加欄都要有值。期貨的買賣權留白，履約價留白或填原檔的零值 |
| `CURRENCY`、`BS` | 原幣、買賣別 | B 買、S 賣。確認與 QHOIF 同一側，避免把平倉方向當成原成交方向 |
| `OSQTY`、`TRDPRC`、`OSTRDPRC` | 平倉口數、成交價、平倉成交價 | 口數為正整數。缺價格只能列為待查 |
| `OSPRTLOS`、`FEE`、`TAX`、`NETRTLOS` | 毛損益、手續費、交易稅、已實現淨損益 | 兩側分別驗算毛額減費稅。淨額不能再扣一次。未列稅額保留缺值，不能當零 |
| `BKNO`、`ACNO`、`SUBAC` | 券商代碼、帳號、子帳 | 有完整資訊時在本機核對帳戶指紋。若只有遮蔽帳號，請在原帳務系統自行確認同一戶。報告不匯出這三欄 |

成對日期、交易所、商品、類別、月份、幣別、買賣別、口數、手續費、稅額及淨額需有對應欄。缺毛額或價格仍可產生差異清單，不能判定逐筆全部相符。

### Excel 有多個工作表，或表尾含小計

在本機開啟 Excel，確認明細工作表的完整名稱、表頭所在列、最後一筆明細列。標題、頁尾和小計不算明細。表頭及列號從 1 起算。以下為 Excel 指令，CSV 可略過工作表名稱與 `--sheet`。

### Windows PowerShell

```powershell
$SHEET = Read-Host "工作表名稱"
$H = Read-Host "表頭列號"
$L = Read-Host "最後一筆明細列號"
& $py -m reconcile inspect --statement "$BILL" --sheet "$SHEET" --header-row "$H" --last-row "$L"
```

### Mac 終端機

```bash
printf '工作表名稱 ' && read -r SHEET
printf '表頭列號 ' && read -r H
printf '最後一筆明細列號 ' && read -r L
python3 -m reconcile inspect --statement "$BILL" --sheet "$SHEET" --header-row "$H" --last-row "$L"
```

程式依活頁簿辨別 1900 或 1904 日期系統。跨檔複製後若日期差約四年，先對照[Microsoft 日期系統說明](https://support.microsoft.com/zh-tw/excel/change-the-date-system-format-or-two-digit-year-interpretation)。帳務欄有公式或儲存格錯誤時，先依 `inspect` 的提示核對原始列。執行 `audit` 後也可以查看 `invalid.csv`。無法解析的列不會補零。

## 5. 處理欄名、商品代碼與正負號

若 `inspect` 已對應正確，可跳到第 6 節。遇到「已實現損益」這類不能單看名稱辨識毛額或淨額的欄，先向券商確認。**只有在該欄位確為淨額時**，才把它對應到 `NETRTLOS`。

用純文字編輯器建立 UTF-8 的 `mapping.json`，保存在私人帳單資料夾。下面只示範欄號語法。把 O 改成核實的實際欄號，沒有符號或代碼調整時保留空設定。

```json
{
  "columns": {"NETRTLOS": "O"},
  "values": {},
  "negate": []
}
```

- `columns` 用「QHOIF 欄位代碼」對應 Excel 欄號。CSV 第一欄是 A。這項設定優先於自動辨識。請勿把同一欄同時指定為毛額和淨額。
- `values` 只供商品、交易所、到期月、買賣權、履約價、類別、幣別和買賣別代碼對照。格式為 `{"COMNO":{"帳單上的商品名稱":"核實後的商品代碼"}}`。實際輸入請替換其中兩個文字。所有代碼必須由原件或主檔確認，不做模糊比對。
- `negate` 預設不變動符號。若確認帳單所有手續費、交易稅均按支出記為負值，才使用 `["FEE","TAX"]` 反轉。請另查退費、折讓和負稅額，符號混用時不要整批反轉。
- 金額採十進位。允許千分位與括號負數，逗號分隔的 CSV 金額含千分位時需有引號。資料列請勿混用貨幣符號或減號代表零。

### Windows PowerShell

```powershell
$MAP = Read-Host "mapping.json 完整路徑"
& $py -m reconcile inspect --statement "$BILL" --mapping "$MAP"
```

### Mac 終端機

```bash
printf 'mapping.json 完整路徑 ' && read -r MAP
python3 -m reconcile inspect --statement "$BILL" --mapping "$MAP"
```

## 6. 執行逐筆對帳

下方工具只組合命令。先在同一個終端機完成變數設定，依實際檔案勾選工作表、欄位對應與其他批次。網站不讀取帳單，也不接收登入資訊。

<!-- statement-picker -->

若只有一份欄名可直接辨識的 CSV 或單一工作表，確認同戶後執行下面一行即可。**若上一步指定了工作表、編碼、表頭、末列或對應檔，請把相同參數帶進 `audit`。** 已使用工具產生指令就不必再執行一次。

### Windows PowerShell

```powershell
& $py -m reconcile audit --out "$OUT" --statement "$BILL" --basis close --start-date "$FIRST" --end-date "$LAST" --confirm-account
```

### Mac 終端機

```bash
python3 -m reconcile audit --out "$OUT" --statement "$BILL" --basis close --start-date "$FIRST" --end-date "$LAST" --confirm-account
```

第一次先保留 `UNCONFIRMED_RANGE`，這時可查看全部差異。依序確認帳單的起迄日、兩個日期的定義、期初未平倉、跨月成交範圍及完整明細數。確認兩邊涵蓋相同交易後，再在同一行末尾加 `--confirm-coverage`。這項聲明只確認你已核查範圍，程式仍會檢查每一列。

## 7. 期間跨越多個檔案

如果上一月和本月的查詢各自存到不同資料夾，使用 `--also` 合併同戶、日期不重疊的批次。若帳單也分成多檔，用多個 `--statement`。下面示範兩批、兩份帳單。只有一份帳單時，省略第二份檔案及對應參數。

### Windows PowerShell

```powershell
$OTHER = Read-Host "另一個 QHOIF 批次根目錄"
$SECOND = Read-Host "第二份逐筆帳單完整路徑"
& $py -m reconcile audit --out "$OUT" --also "$OTHER" --statement "$BILL" --statement "$SECOND" --basis close --start-date "$FIRST" --end-date "$LAST" --confirm-account
```

### Mac 終端機

```bash
printf '另一個 QHOIF 批次根目錄 ' && read -r OTHER
printf '第二份逐筆帳單完整路徑 ' && read -r SECOND
python3 -m reconcile audit --out "$OUT" --also "$OTHER" --statement "$BILL" --statement "$SECOND" --basis close --start-date "$FIRST" --end-date "$LAST" --confirm-account
```

每次最多 12 個批次和 12 份帳單，每側合計 50,000 列。每檔上限 16 MiB、256 欄。多份帳單共用指定參數，版面不同時先另存相同欄序的工作副本。同一檔重複匯入會停止。部分重疊的帳單請查 `duplicates.csv`。同期間的分段與整月查詢只能擇一，要驗證兩批是否相同請用 `compare`。

[下一步讀懂差異和報表](exceptions.md)　·　[查詢 QHOIF](reconcile.md)　·　[欄位解析程式](../reconcile/statement.py)
