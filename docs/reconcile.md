# 11C　下載國外歷史沖銷，核對已實現損益

> **Apple Silicon**　完成 [Rosetta 版安裝](rosetta.md)後，使用 `sormdc reconcile download --help`。本章的 Docker 設定只適用於容器版。其他操作請參照[指令對照表](terminal.md)。

用 SOR `QHOIF` 分段查詢國外歷史沖銷，再依商品和原幣彙總手續費、稅額與已實現損益。取得獨立對帳單後，可[逐筆核對兩份明細](statement.md)。

**先決定核對什麼。** 先在自己保管的對帳單找到一筆確定有國外平倉的紀錄，核對帳戶、子帳、商品、成交日與平倉日。第一批請選小範圍且已完成結算的期間。兩種日期常不同。若只有平倉日，先問券商該筆的成交日，避免以擴大日期盲查。

## 1. 準備正式環境

下載[課程 ZIP](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)，完整解壓，從含 `reconcile` 資料夾的根目錄開終端機。依[永豐期貨下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)及核發通知取得正式 SOR 套件、端點與國外期權查詢權限。只做本課不需要登入 MDC。請勿在網頁、命令列參數、Notebook 或程式碼填密碼。

Windows x64 先完成[第 6 課](connect.md)，已建立環境可略過第一行。Mac 依[第 9 課](mac.md)先準備本機 Linux amd64 容器，使用 Colima 時改成 `CTX=colima-sorclass`。若檔名不同只改套件路徑。以下測載不向券商登入。

### Windows PowerShell

```powershell
py -3.13 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
$sdk = "$HOME\Downloads\PySor.zip"
& $py -m live check --sdk "$sdk"
& $py -m live probe --sdk "$sdk"
& $py -m live.usage
```

### Mac 終端機

```bash
CTX=desktop-linux
SOR="$HOME/sor-mdc-sdk/SorAPI.zip"
python3 -m maclab doctor --context "$CTX"
python3 -m maclab check --sor-sdk "$SOR"
python3 -m maclab probe --context "$CTX" --sor-sdk "$SOR"
python3 -m live.usage
```

看到 `MATCH` 與 `PROBE OK` 才繼續。先把其他設備、App 及舊版程式尚未計入的查詢依[用量說明](usage.md)登記一次。無法掌握剩餘額度時，先做本機報表。

## 2. 先規劃，不登入

在同一終端機逐行執行。輸入查詢起日與迄日，格式 `YYYY-MM-DD`。`OUT` 是本機私人資料夾，每個帳戶、期間、段長各建一個新目錄。請放在教材和雲端同步目錄外。

### Windows PowerShell

```powershell
$FIRST = Read-Host "起日 YYYY-MM-DD"
$LAST = Read-Host "迄日 YYYY-MM-DD"
$OUT = "$HOME\SOR-Classroom\qhoif-$FIRST-$LAST"
& $py -m reconcile plan --start-date "$FIRST" --end-date "$LAST" --days 7
```

### Mac 終端機

```bash
printf '起日 YYYY-MM-DD ' && read -r FIRST
printf '迄日 YYYY-MM-DD ' && read -r LAST
OUT="$HOME/SOR-Classroom/qhoif-$FIRST-$LAST"
python3 -m reconcile plan --start-date "$FIRST" --end-date "$LAST" --days 7
```

分段含起迄日，下一段從前段迄日加一天開始，最後一段可縮短。每段 1 至 31 個曆日、每批最多 62 段、迄日不晚於台北今天。這是教材保護範圍，券商能回溯的日期與單次可查跨度仍依你的服務。預留次數為 **1 次登入加上未完成的段數**。兩次查詢間至少隔 5 秒，失敗不自動重試。每日全教材合計不超過 1,000 次。

下方工具可改段長。先設好上面的套件與 `OUT` 變數，核對路徑與日期相符。按鈕只複製文字，網頁不會連線。使用產生的規劃和下載命令時，可略過相同用途的固定七日指令。

<!-- reconcile-picker -->

## 3. 只執行自己平台的下載行

### Windows PowerShell

```powershell
& $py -m reconcile download --sdk "$sdk" --start-date "$FIRST" --end-date "$LAST" --days 7 --out "$OUT"
```

### Mac 終端機

```bash
python3 -m reconcile download --sor-sdk "$SOR" --context "$CTX" --start-date "$FIRST" --end-date "$LAST" --days 7 --out "$OUT"
```

1. Mac 若提示 ZIP 密碼、AppName、AppVersion、SysId，依授權資料輸入。兩平台按提示依序輸入正式 `host:port`、登入代號與密碼，畫面不回顯。確認自己選的是正式環境。程式無從憑地名或主機名判斷授權別。
2. 到 `ApReady` 後，依畫面核對遮蔽的券商、帳號與子帳，請選擇已開通國外期權查詢的帳戶。若使用 App 預設的國內戶，必須另確認**同一個帳戶**有國外權限。無法辨認就按 Ctrl+C，不依清單順序推測。
3. 每段使用獨立 WorkID 與 `0x80` 查詢，`SDATE` 和 `EDATE` 轉為斜線日期。檢查回呼、表名、欄名、SDK 筆數、原始回覆筆數、帳戶及日期。明確零筆保留 `ZERO_ROWS`。非空段需能雙向核對筆數，達 10,000 列時保守停下排查可能截斷。這個門檻不保證較少筆時一定完整。
4. 每段通過才寫入本機 `qhoif.sqlite3`。途中失敗不產整期合計。核對原因後，用同一指令在尾端加 `--resume`，沿用原日期、段長、目錄、帳戶與電腦使用者，只補未完成的段落。新登入仍計次。完成後重跑顯示 `CACHED`，不連線。若須更新結算後的結果，用新目錄另起一批，切勿相加。

## 4. 逐張讀 CSV

成功時終端機會列出 `exports/` 下的版本目錄。同一份結果重跑不追加。用 Excel 的「從文字或 CSV」匯入 UTF-8，日期、月份、代碼與時間設為文字。下方欄名可回查你取得的 SOR API V1R6 國外歷史沖銷輸入、輸出表。

| 檔案 | 先檢查 | 再核對 |
| --- | --- | --- |
| `segments.csv` | 每段 START、END、FETCHED、RESULT、ROWS | 段落連續且各段 ROWS 之和等於明細列數 |
| `details.csv` | PART、LINE、成交與平倉欄位、FLAGS | 每列為回傳沖銷紀錄。列數和口數分開 |
| `products.csv` | EXH、COMNO、COMTYPE、CURRENCY | 各交易所、商品、類別、幣別的口數、費稅、毛損益與淨損益 |
| `currencies.csv` | 每一原幣各一列 | 同幣別商品小計之和應等於該幣總計。不同幣別不相加 |
| `statement-template.csv` | 只有標題 | 另存一份，用獨立取得的同帳戶資料填寫 |

### 日期怎麼看

- `TRDDT` 是成交日。只有當每筆成交日都在查詢區間內，程式才會儲存該段。若主機回傳的日期超出範圍，請用[單次診斷](diagnose.md)確認服務對日期的定義。
- `OSTRDDT` 是平倉日。`CLOSE_OUTSIDE` 表示超出該段，`DATE_ORDER` 表示平倉日早於成交日。保留原值，對照跨日、時區、交易所與券商帳單。`ORDDT` 是資料日期，`NO_ORDDT` 或 `DATA_OUTSIDE` 提醒缺值或跨段，不用它篩平倉。`QTIME` 不當成交時間。
- **按平倉月對帳時**，僅查該月的成交日期可能漏掉更早建倉的部位。先核對期初未平倉及當月沖銷，確認回溯起點能涵蓋全部相關成交。這裡的自動合計按成交查詢範圍保留整批，不能直接當平倉月報。若獨立報表僅按平倉月彙總，先取得同口徑明細，否則僅做逐筆核對。
- 商品小計跨契約月。逐筆再看 `COMYM`、`BS`、`TRDPRC`、`OSTRDPRC`、`OSQTY`。選擇權另核對 `CALLPUT` 和 `STKPRC`。同價同量可能是分次成交，價格差也不足以獨立證明已實現損益。

### 哪些數字可以加

[計算程式](../reconcile/report.py)用十進位數逐列核算，保留券商原始數值與符號。`CALC_NET = OSPRTLOS − FEE − TAX`，`NET_DIFF = NETRTLOS − CALC_NET`。分別核對沖銷毛損益、手續費、稅額、已實現淨損益。不要從 `NETRTLOS` 再扣一次。非零差額要查取整、費用歸屬、換匯及其他調整，不強制歸零。缺欄時 `MISSING_COST` 會讓該欄合計或推算留白，空白與明示的 0 不同。

**防止重算有三層。** 期間不重疊、完成段不重送、只從單批重建。委託識別欄只在本機轉成核對碼，搭配明細比對，排除查詢時間、資料日期與列序。完全相同的列標記 `CHECK_REPEAT`，保留原列並暫停受影響的商品和幣別合計。核對分批沖銷或重送後再判定。不同識別或欄位異動仍可能代表同一事件。禁止把當日 `QOIF`、多批歷史或舊版 CSV 再併入。

## 5. 選擇逐筆核對或按商品彙總核對

**有逐筆 CSV 或 Excel** 時，請直接前往[第 11D 課](statement.md)使用 `audit`。程式會比較兩個日期、成交價、口數、費稅和淨損益，並標記待查重複與單邊紀錄。請勿先將明細加總。

**只有商品與幣別的小計** 時，繼續本節的 `report --statement`。這種方式只比較整組合計，無法定位漏列或抵銷的差額。

先從券商帳務服務另取同戶、同期間、同幣別與相同日期基準的明細，在私人電腦逐筆勾稽。用樞紐分析表依交易所、商品、類別、幣別四欄分組，分別合計口數與四個金額。將模板另存到 `OUT` 根目錄的 `statement.csv`，以 UTF-8 逗號分隔保存。只填獨立帳單數字。程式不解析券商 PDF，也無法憑 CSV 驗證帳單來源。

```text
START,END,EXH,COMNO,COMTYPE,CURRENCY,OSQTY,OSPRTLOS,FEE,TAX,NETRTLOS
```

每組限一列。START、END 每列填完整查詢起訖日，用 `YYYY-MM-DD`。商品代碼與幣別保留原樣。類別缺欄需先確認來源。口數為整數，金額使用小數點，不加貨幣符號、千分位或公式。若帳單只有淨額，請勿臆填費稅。第一行可隨時重建本機報表，等獨立檔準備好才執行第二行。兩行都不登入。

### Windows PowerShell

```powershell
& $py -m reconcile report --out "$OUT"
& $py -m reconcile report --out "$OUT" --statement "$OUT\statement.csv"
```

### Mac 終端機

```bash
python3 -m reconcile report --out "$OUT"
python3 -m reconcile report --out "$OUT" --statement "$OUT/statement.csv"
```

開啟新版本的 `comparison.csv`。`SOR_` 和 `STATEMENT_` 並排列出，`DIFF_` 為 SOR 減獨立帳單。`ONLY_SOR`、`ONLY_STATEMENT` 要先查商品映射、日期與期初部位。`MISMATCH` 從口數往費稅查，`REVIEW` 先查缺欄、重複和算式。`MATCH` 只表示單組五個合計相同，逐筆抵銷的錯誤仍可能存在。

| 終端機結果 | 接下來 |
| --- | --- |
| `ARITHMETIC_OK` | 已回傳明細的算式一致。尚未核對獨立帳單 |
| `TOTALS_MATCH` | 提供的全部分組合計一致。仍須檢視日期與零列提示 |
| `DATE_REVIEW`、`ZERO_ROWS` | 檢查跨日或零列段。零列不代表無權限，也不能證明沒有交易 |
| `NO_RECORDS`、`REVIEW` | 結束碼 3，先查旗標與[空表排查](diagnose.md) |
| 缺段、帳戶或檔案不符 | 結束碼 2，停止使用合計。核對原始批次與帳戶後再做續傳 |

## 6. 進階驗收，檢查切段有沒有漏列

如果已經有同一帳戶、同一起迄日、不同切法的另一完整批次，填入第二個私人路徑。這一步只讀本機。若需要另查，先用 `plan` 評估用量，選擇新目錄和不同 `--days`。沒有必要時可省略。

### Windows PowerShell

```powershell
$OTHER = Read-Host "另一份批次路徑"
& $py -m reconcile compare --out "$OUT" --other "$OTHER"
```

### Mac 終端機

```bash
printf '另一份批次路徑 ' && read -r OTHER
python3 -m reconcile compare --out "$OUT" --other "$OTHER"
```

`SNAPSHOTS_MATCH` 表示比對欄位及每種紀錄出現次數一致。`SNAPSHOTS_DIFFER` 會列出兩邊獨有列數，先查邊界、結算更新和查詢時間。結果絕不相加。兩份都空時不判定相符。這項檢查和外部對帳各自獨立。

## 7. 資料保管與程式導讀

SQLite 和 CSV 含私人交易資訊，未做內容加密。請用受控的加密磁碟，妥善保管使用者家目錄下的 `.sor-mdc-guide/qhoif.local`，這是核對本機批次的金鑰。不要上傳金鑰、明細、帳單、畫面或原始回覆。失去金鑰就無法驗證舊批次。學員版不讀取任何第三方 App 的記憶密碼。

從[入口](../reconcile/__main__.py)跟到[日期與存檔](../reconcile/book.py)、[雙平台連線](../reconcile/link.py)、[專用查詢程序](../reconcile/worker.py)和[損益核對](../reconcile/report.py)。公開教材不附個人資料。核對依據另見[來源與版本](sources.md)。

[下一課匯入對帳單](statement.md)　·　[回到七項國外帳務](foreign.md)　·　[下一課下載 MDC 歷史行情](history.md)
