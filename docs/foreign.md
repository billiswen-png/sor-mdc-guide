# 11A　SOR 國外帳務七項查詢

> **Apple Silicon**　完成 [Rosetta 版安裝](rosetta.md)後，使用 `sormdc sor --task QBalF --currency USD`。此指令會登入並送出請求。本章的 Docker 設定只適用於容器版。其他操作請參照[指令對照表](terminal.md)。

**先確認你要的是留倉、成交明細、沖銷，或某一幣別的權益。** Windows 和 Mac 都能用本章的 Python 程式查詢。每次只選一項。只使用 SOR 的 `0x80` 指定作業，不連 MDC，不下單。

[下載教材 ZIP](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)　·　[Windows 環境](connect.md)　·　[Mac 環境](mac.md)　·　[用量試算](usage.md)　·　[API 速查](reference.md)　·　[第 11B 課　空表排查](diagnose.md)

<!-- foreign-picker -->

## 1. 先從問題選作業

| 你想知道什麼 | 指令名稱 | 先核對的欄位 |
| --- | --- | --- |
| 美元權益還有多少，可委託額是多少 | `QBalF` | `CURRENCY` 幣別、`DBALN` 本日權益、`DBALNE` 可委託額。`DBALNC` 為本日餘額 |
| 同一商品月份目前買留、賣留各多少 | `QINVF` | `BCOPTQTY` 買留、`SCOPTQTY` 賣留。`BORDQTY/SORDQTY` 是委託量 |
| 這些留倉是哪些交易日留下來的 | `QOpnPosF` | `TRDDT` 成交日、`BS` 買賣別、`OTQTY` 留倉量 |
| 昨日買留、賣留各多少 | `QYINVF` | `BSOPTQTY/SSOPTQTY` 為昨日留倉，和同列可能出現的今日欄分開 |
| 昨日報表中的原始成交明細 | `QYOpnPosF` | `TDATE/TTIME` 成交日期時間、`BS` 方向、`TRDQTY` 成交口數 |
| 當日沖銷的口數與淨損益 | `QOIF` | `TRDDT` 成交日期、`OSTRDDT` 平倉成交日、`OSQTY` 平倉量、`NETRTLOS` 淨損益 |
| 一段日期內的歷史沖銷 | `QHOIF` | 除沖銷欄位外，核對 `ORDDT` 資料日期、`FEE` 手續費及 `TAX` 稅額（如有） |

「昨日」和「當日」以券商報表的交易日為準。海外市場有時差、假日與跨夜時段。`TDATE` 和 `TRDDT` 是成交日期，可能早於報表基準日。不要把台北日曆的昨天直接當成昨日部位日。

## 2. 認清帳務範圍

先準備同一帳戶的國外帳務報表，確認交易日、幣別與子帳。對照昨日部位、今日未平倉與沖銷的粒度。別把昨日與今日存量相加。`QOIF` 和 `QHOIF` 可能涵蓋同一筆沖銷，計算歷史已實現損益只取後者。

需要批次匯出請直接使用[第 11C 課](reconcile.md)。單筆試查和批次下載各自計次，不需要依次執行七項。


## 3. 取得套件，先測載入

從[永豐期貨下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)依帳戶授權取得相符版本，放在教材以外。先確認國外期權帳戶、SOR 服務環境及所需作業都已開放。只有 Shioaji 金鑰時請先看[介面辨識](start.md)。本章不需要 MDC 套件或下單憑證。

### Windows x64

在 PowerShell 依[第 6 課](connect.md)完成 64 位元 Python 安裝。已經有 `.venv` 可以略過第一行。把 PySor 原始 ZIP 放在 Downloads，若檔名不同只改 `$sdk`。換終端機後要重設兩個變數。

```powershell
py -3.13 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
$sdk = "$HOME\Downloads\PySor.zip"
& $py -m live check --sdk $sdk
& $py -m live probe --sdk $sdk
```

### Mac Intel 或 Apple Silicon

先依[第 9 課](mac.md)準備本機 Docker Desktop 或 Colima 與 Linux amd64 容器。以下用 Docker Desktop，Colima 學員把第一行改為 `CTX=colima-sorclass`。若使用已合法解壓的版本，讓 `SOR` 指向含三個 Linux C++-64 元件的資料夾。原始 ZIP 需要解壓密碼時只在隱藏提示輸入。換終端機要重設 `CTX` 和 `SOR`。

```bash
CTX=desktop-linux
SOR="$HOME/sor-mdc-sdk/SorAPI.zip"
python3 -m maclab prepare --context "$CTX"
python3 -m maclab doctor --context "$CTX"
python3 -m maclab check --sor-sdk "$SOR"
python3 -m maclab probe --context "$CTX" --sor-sdk "$SOR"
```

兩平台都要先看到 `MATCH` 和 `PROBE OK`。以上步驟沒有送出 SOR 登入或查詢。Windows 版驗證整份 PySor，會試載其中的原生元件。

## 4. 登入確認國外資格

這一步可獨立做，預留 1 次。`--task QINVF` 在此指定國外市場篩選，`--login-only` 讓程式讀完登入表就離線。若直接做第 5 節，每行已含登入。

### Windows PowerShell

```powershell
& $py -m live sor --sdk $sdk --task QINVF --login-only
```

### Mac 終端機

```bash
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QINVF --login-only
```

1. Mac 先按提示輸入核發的 `AppName`、`AppVersion`、`SysId`。Windows 使用相符 PySor 範例的識別。兩平台接著輸入指定 SOR `host:port`、登入代號與密碼。教材不擷取個人 App 的鑰匙圈或記憶登入。
2. 等候 `SOR ApReady`。從這次登入的 `Accs` 表讀取 `Mkt`、`AcNo` 和可用的 `ApiOK` 欄。國外期權檢查 `Mkt & 0x08`，國內期權檢查 `0x02`。十進位 10 同時含兩個位元。明確禁止 API 的列會略過。
3. 確認有可選國外期權帳戶。若為 0，先核對服務、授權及版本。就緒或清單可見都不足以證明七項作業已逐一獲准。

## 5. 選一行執行實際查詢

**請在私人終端機操作，先關閉投影、錄影和轉錄。** 預設遮蔽金額與部位，選單仍會顯示帳號末三碼、子帳末兩碼和結果筆數。查詢時輸入當次清單的編號。即使只有一個也必須選。若無法辨識或尾碼相同，按 Ctrl+C 停止。

每行含 `--task` 的查詢都是一次新登入和一項查詢，預留 2 次。七行各跑一次共 14 次，加上第 4 節為 15 次。不要整段貼上。`QBalF` 的 `USD` 可改 `NTD`、`JPY`、`HKD` 或 `ALL`。做 `QHOIF` 時先執行兩行日期輸入，再查詢可查詢的短區間。歷史保留期、允許跨度及適用日期須向券商確認。

### Windows PowerShell

```powershell
& $py -m live sor --sdk $sdk --task QBalF --currency USD
& $py -m live sor --sdk $sdk --task QINVF
& $py -m live sor --sdk $sdk --task QOpnPosF
& $py -m live sor --sdk $sdk --task QYINVF
& $py -m live sor --sdk $sdk --task QYOpnPosF
& $py -m live sor --sdk $sdk --task QOIF
$FIRST = Read-Host "起日 YYYY-MM-DD"
$LAST = Read-Host "迄日 YYYY-MM-DD"
& $py -m live sor --sdk $sdk --task QHOIF --start-date "$FIRST" --end-date "$LAST"
```

### Mac 終端機

```bash
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QBalF --currency USD
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QINVF
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QOpnPosF
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QYINVF
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QYOpnPosF
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QOIF
printf '起日 YYYY-MM-DD ' && read -r FIRST
printf '迄日 YYYY-MM-DD ' && read -r LAST
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QHOIF --start-date "$FIRST" --end-date "$LAST"
```

若要先查空表原因，可在同一行加 ` --diagnose`，不額外發送請求。見[第 11B 課](diagnose.md)。此模式不能與 `--show-values`、`--login-only` 同用。

若要在私人環境對照實際數值，在所選行尾加上 ` --show-values`，可在第一次查詢就加入。每多執行一次就另計 2 次。若想只看權益，請明寫 `--task QBalF --currency USD`。省略 `--task` 或使用 `--task both` 仍是國內兩項。

## 6. 看懂程式回覆

| 終端機訊息 | 意義與下一步 |
| --- | --- |
| `SOR ApReady` | 登入已就緒。檢查帳戶和作業權限後才送單項查詢 |
| `QBalF PARSED` 等 | 有可解析的資料列。依對帳單核對日期、幣別和數值。交易所、商品、月份、買賣權和履約價要一起看 |
| `UNKNOWN` 且有 `ZERO_ROWS` | SDK 與原文均明示零列。不能證明沒有持倉、成交或損益 |
| `UNKNOWN` 且有 `EMPTY_TABLE` | 這次無資料列，缺少能交叉核對的筆數證據。看[空表排查](diagnose.md) |
| `DATE_REVIEW` 或 `DATE_MISMATCH` | 核對成交日期、平倉成交日及資料日期。不要直接加總跨期資料 |
| `UNKNOWN` 或 `INCOMPLETE` | 可能零筆、無權限、截斷、欄位或身分不符。整批不使用，不能推定金額或口數為 0 |
| 20 秒未收到相符回覆、連線異常 | 自動停止，不重送。保留作業名稱與階段，勿把帳戶資料、原始電文或截圖貼上 GitHub |
| 每日餘額不足 | 登入前中止。請依[主機計數](usage.md)合併其他裝置和程式的用量，上限暫定每日 1,000 次 |

Windows 查 `$LASTEXITCODE`，Mac 查 `echo $?`。退出碼 0 代表所選步驟完成，1 為執行失敗，2 常見於輸入或環境問題，3 表示結果不完整，130 表示中斷。請勿用迴圈補跑失敗的查詢。

### 有兩種欄位要保留原意

- `QYINVF` 若出現選填的 `PDATE=00000000`，表示此值無法辨認為日期。教材將該欄標為 `UNKNOWN`，不套用成交日或商品月份。必要的成交日期若無效，整批仍會拒絕。
- `QYOpnPosF` 的 `COMTYPE` 在文件是數字列舉，另有回覆會給 `F`。教材保留字母。六位 `TTIME` 會檢查時分秒，八位數字另標成 `TTIME_RAW`。後者是教材顯示名稱，未核實精度前不得用來對齊逐筆行情或成交順序。

## 7. 從 Python 跟到回覆欄位

1. [Windows 啟動器](../live/__main__.py)與 [Mac 啟動器](../maclab/__main__.py)共用[作業規則](../live/foreign.py)。輸入日期用 `YYYY-MM-DD`，送出時轉成 `SDATE/EDATE` 的 `YYYY/MM/DD`。不接受單邊日期、起日晚於迄日或錯用其他作業參數。
2. [要求組裝](../live/records.py)保留券商及帳號前導零。前三項使用 `bkno/ivac/subac`，後四項依 V1R6 使用 `Bkno/Ivac/Subac`。無子帳省略，有子帳使用七碼數字，位數不足向左補零。只使用登入清單的帳戶。
3. [接收器](../live/sor.py)先配對同一工作階段及 `WorkID`。驗證 `BKNO` 和帳號、非空子帳的對應證據、出現時的 `TASKID` 與錯誤欄。任何一列不符就拒絕整批。若版本無法回傳足夠的身分資料，請先向券商核對。
4. 權益限明選幣別。`ALL` 可含約當台幣，不可把約當列和原幣列重複相加。留倉報表使用 `EXG`，V1R6 沖銷表為 `EXH`。對帳時以實際欄位和合約定義為準。原始委託序號、營業員與操盤員等欄位不列印。
5. 需要長期保存時，使用[完整批次與損益核對](reconcile.md)，不要把終端機輸出當成完整 CSV。

[匯入國外沖銷對帳單](statement.md)　·　[核對 SOR 作業與動態表格](sorapi.md)　·　[核對版本與限制](coverage.md)　·　[下一步練習空表排查](diagnose.md)
