# Windows 與 Mac 執行指令

> **Apple Silicon**　完成 [Rosetta 版安裝](rosetta.md)後，使用 `sormdc doctor`。本章的 Docker 設定只適用於容器版。其他操作請參照[指令對照表](terminal.md)。

已安裝 [sormdc](install.md) 時，請使用[指令對照表](terminal.md)。可直接沿用原始碼版的資料路徑和研究參數。

**先選目的，再選一行執行。** `reference` 只查技術文件。`live` 是 Windows 連線工具，`maclab` 會在 Mac 主機啟動本機 Linux 容器，`bars` 處理兩平台共用的歷史及即時分 K。`QBal` 是 SOR 作業名稱，`mdca_quotation_request` 是 SDK 的 C 函式，兩者都不能直接貼到系統命令列。

[查 API 名稱](reference.md)　·　[環境與權限](start.md)　·　[今日用量](usage.md)　·　[離線錯誤排查](troubleshooting.md)

使用 `import sormdc` 時，參照 [Python 查詢方法與用量](pythonapi.md)。輸入 `sormdc doctor --files-only` 可核對已設定的 SDK 檔案。

## 1. 先驗證教材，券商電文 0 次

在解壓後能看見 `live`、`maclab`、`bars` 及 `reference` 的根目錄開啟終端機。沒有授權的學員可只做本節。下方使用 Python 3.11 以上版本。

### Windows PowerShell

```powershell
py -3.13 -m reference QBal
py -3.13 -m reconcile --help
py -3.13 -m bars --help
py -3.13 -m live.usage
```

### Mac 終端機

```bash
python3 -m reference QBal
python3 -m reconcile --help
python3 -m bars --help
python3 -m live.usage
```

`reconcile --help` 會列出分段與對帳工具。[第 11D 課](statement.md)的 `inspect` 檢查帳單欄位、`preflight` 檢查快照、`audit` 逐筆核對，三步都不登入。先讀[第 11C 課](reconcile.md)設定日期與私人目錄，`plan`、`report`、`compare` 都是 0 次，`download` 預留一次登入加上未完成段數。

## 2. 合法取得套件後，核對檔案與載入

### Windows PowerShell

先完成[第 6 課](connect.md)的 x64 虛擬環境，將下載的 PySor 原始 ZIP 放在教材以外。新開終端機需重設前三個變數。

```powershell
$py = ".\.venv\Scripts\python.exe"
$sdk = "$HOME\Downloads\PySor.zip"
$data = "$HOME\MDC-Classroom\txf-study"
& $py -m live check --sdk $sdk
& $py -m live probe --sdk $sdk
& $py -m bars probe --sdk $sdk
```

### Mac 終端機

依[第 9 課](mac.md)選本機 Docker context。以下示範 Docker Desktop，若是課程的 Colima 請把第一行換成 `CTX=colima-sorclass`。首次 `prepare` 需要從映像服務下載，與券商連線分開。只用一個服務時，`check` 和 `probe` 可省略另一份套件參數。加密 SOR 套件須依法取得開啟方式。

```bash
CTX=desktop-linux
MDC="$HOME/sor-mdc-sdk/MDC.zip"
SOR="$HOME/sor-mdc-sdk/SorAPI.zip"
DATA="$HOME/MDC-Classroom/txf-study"
python3 -m maclab prepare --context "$CTX"
python3 -m maclab doctor --context "$CTX"
python3 -m maclab check --mdc-sdk "$MDC" --sor-sdk "$SOR"
python3 -m maclab probe --context "$CTX" --mdc-sdk "$MDC" --sor-sdk "$SOR"
python3 -m bars probe --mdc-sdk "$MDC" --context "$CTX"
```

`check` 核對檔案，`probe` 試載入，`bars probe` 再核對歷史資料結構。以上都不登入。遇到版本不符先停在這一步，查[版本差異](coverage.md)。不要執行官方主程式來測試。

## 3. 連線選單

國外期權請改用[第 11A 課的雙平台指令產生器](foreign.md)。七項作業各自登入並查詢一次，預留 2 次。下表中的帳務選項屬於國內期權。

以下各行**分別啟動新工作階段**。確認授權、環境、可儲存範圍、查詢間隔和可用次數後，才挑需要的一行。主機、帳密只透過程式提示輸入。`--login-only` 會自動離開，並不替下一行保持登入。

| 行次 | 工作 | 預留 | 觀察重點 |
| --- | --- | ---: | --- |
| 1 | MDC 登入即離開 | 1 | `Complete` 對應狀態 20 |
| 2 | SOR 登入即離開 | 1 | `ApReady` 且可讀取當次帳戶清單 |
| 3 | MDC 主檔、快照、成交訂閱 | 4 | 手動選約，區分快照、初始化與有效更新 |
| 4 | SOR 國內權益 | 2 | `QBal` 對照 `MCODE`、`BALN` |
| 5 | SOR 國內未平倉 | 2 | `QINV` 對照 `SYMB`、`SIDE`、`OQTY` |
| 6 | 同一次 SOR 登入查兩項 | 3 | 前一項有可信回覆才繼續 |
| 7 | 同一程序跑行情和兩項帳務 | 7 | 兩個服務各自核對就緒狀態 |
| 8 | 下載單一合約最近 60 分鐘 | 3 | `RequestId=101` 後仍須確認資料與缺口 |
| 9 | 回補並接即時分 K | 3 | 沿用同一資料目錄，結束解除即時歷史訂閱 |

### Windows PowerShell

```powershell
& $py -m live mdc --sdk $sdk --login-only
& $py -m live sor --sdk $sdk --login-only
& $py -m live mdc --sdk $sdk --root TXF --seconds 30
& $py -m live sor --sdk $sdk --task QBal
& $py -m live sor --sdk $sdk --task QINV
& $py -m live sor --sdk $sdk --task both --gap 5
& $py -m live both --sdk $sdk --root TXF --seconds 30 --task both --gap 5
& $py -m bars history --sdk $sdk --root TXF --minutes 60 --out $data
& $py -m bars follow --sdk $sdk --root TXF --seconds 120 --out $data
```

### Mac 終端機

```bash
python3 -m maclab mdc --context "$CTX" --mdc-sdk "$MDC" --login-only
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --login-only
python3 -m maclab mdc --context "$CTX" --mdc-sdk "$MDC" --root TXF --seconds 30
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QBal
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QINV
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task both --gap 5
python3 -m maclab both --context "$CTX" --mdc-sdk "$MDC" --sor-sdk "$SOR" --root TXF --seconds 30 --task both --gap 5
python3 -m bars history --mdc-sdk "$MDC" --context "$CTX" --root TXF --minutes 60 --out "$DATA"
python3 -m bars follow --mdc-sdk "$MDC" --context "$CTX" --root TXF --seconds 120 --out "$DATA"
```

## 4. 最容易混用的參數

| 參數 | 適用範圍與預設值 |
| --- | --- |
| `--root` | TAIFEX 商品根，預設 TXF。商品根不等於完整契約。`bars` 可另用 `--symbol` 指定主檔內的合約 |
| `--seconds` | `live / maclab` 報價 5–300 秒，預設 30。`bars follow` 5–900 秒，預設 120 |
| `--task` | `QBal`、`QINV`、`both` 和[國外七項](foreign.md)。大小寫要相符。預設只查國內兩項，國外限 `sor` 模式 |
| `--currency` | `QBalF` 明選 USD、NTD、JPY、HKD 或 ALL |
| `--diagnose` | [國外單項查詢的空表與日期診斷](diagnose.md)，同一次回覆，不能同時使用 `--login-only` 或 `--show-values` |
| `--start-date`、`--end-date` | `QHOIF` 成對指定 YYYY-MM-DD |
| `--gap` | SOR 雙查詢的等待秒數，3–300，預設 3。`study` 的同名參數代表隔離區間長度 |
| `--show-values` | 只在私人終端機解除部分金額與價格遮罩。請勿投影。`bars` 的歷史檔本身就含行情 |
| `--minutes` | 最近 1–1,440 個鐘錶分鐘。`history` 也可成對用 `--from`、`--to` 取代，使用台北時間，右端不含 |
| `--out` | 每一份 `bars` 目錄只放一個實際合約。用 `bars inspect --out` 查狀態，`bars export --out` 從既有檔案重建圖與 CSV，兩者不計次 |

遇到 `UNKNOWN`、逾時、無授權或受理後零筆，保留未知狀態。先查[行情事件順序](mdcapi.md)或[作業回覆](sorapi.md)，不要重複送出。每日合計最多 1,000 次，未在同一主機計數的其他裝置或工具用量須先[另行核對](usage.md)。
