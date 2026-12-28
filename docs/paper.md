# 18　接上 MDC 行情，模擬下一分鐘成交

先用儲存的分 K 重播，熟悉「有訊號卻沒成交」。再讓 MDC 在本機推送即時更新。三種模式都執行[第 16 課的策略](strategy.md)，持倉與損益只在 Python 記憶體內變動。全程不連 SOR、不查交易帳戶、不傳送委託。

| 模式 | 價格來源 | 何時可以模擬成交 | 每次主動查詢預留 |
| --- | --- | --- | ---: |
| `backtest` | 已下載的收盤棒 | 下一分鐘開盤，另加滑價 | 0 |
| `replay` | 同一批歷史棒，人工安排更新順序 | 下一分鐘有第二筆量時，用模擬更新的末價 | 0 |
| `live` | MDC 的即時歷史訂閱 | 訊號之後不同批次，下一分鐘有新增成交量的即時更新 | 3 |

## 1. 斷網也能練習成交時序

在第 17 課完成 `bars demo` 後，直接重播同一份檔案。只看一個平台。

### Windows PowerShell

```powershell
$demo = "$HOME\MDC-Classroom\demo"
py -3.13 -m paper replay --data $demo --product DEMO
```

### Mac 終端機

```bash
DEMO="$HOME/MDC-Classroom/demo"
python3 -m paper replay --data "$DEMO" --product DEMO
```

打開 `fills.csv` 的前兩列。第 17 課回測用 `OPEN`，進出價為 106、107。現在是 `UPDATE`，參考價改為 108、109，滑價後變成 109、108。多單淨額變成 (108 − 109) × 50 − 40 ＝ **−90 元**。兩次的策略訊號相同，差別來自可用的價格。

一分 K 無法還原分鐘內的逐筆順序。[重播程式](../paper/stream.py)將每根開盤視為量 1 的基準。若整分成交量大於 1，安排一筆以該分最末價、整分累計量表示的人工更新，然後才通知收盤。量只有 1 時沒有可成交的更新。這是用來測試事件順序的情境，沒有估計實際延遲。

已下載 TXF 的學員，可把前一行改用以下命令，先在自己的行情上練習。多日資料加上[同一組起訖參數](backtest.md)，避免跨缺口。

### Windows PowerShell

```powershell
$data = "$HOME\MDC-Classroom\txf-study"
py -3.13 -m paper replay --data $data --product TX --fee 20 --slippage 1
```

### Mac 終端機

```bash
DATA="$HOME/MDC-Classroom/txf-study"
python3 -m paper replay --data "$DATA" --product TX --fee 20 --slippage 1
```

## 2. 要用即時行情，先檢查三件事

1. 依[第 12 課](history.md)取得適用平台的套件、權限和個人連線資料，完成一次 `history`。`txf-study` 須有一份有效合約的 `mdc.sqlite3` 和已收盤資料。此模式不接受合成目錄、單獨 CSV 或其他商品代用。請選擇合約仍有效且有成交的時段。
2. 確認有即時歷史權限、系統時鐘正確、網路穩定。先停用其他寫入同一目錄的程式。這個命令已包含[第 14 課](follow.md)的 `follow`，**不用另開訂閱**。若用小型臺指期貨，另選曾用 MXF 下載的資料夾，並改為 `--product MTX`。
3. 核對[今日用量](usage.md)。每天合計最多 1,000 次，本次預留 3 次，分別用於登入、商品檔、即時歷史請求。若剛做一次 `history` 再做一次 `live`，合計預留 6 次。收到推播、算均線、模擬成交、產生報告及解除訂閱均不增加主動查詢。其他裝置和舊程式需自行核對補計。用量不確定時改做離線重播。

## 3. 試載並核對用量

在教材根目錄執行。若前課的 `.venv` 還沒建立，請先照[第 12 課](history.md)完成環境建置。以下 `probe` 不登入。看到 `PROBE OK` 且剩餘至少 3 次再繼續。

### Windows PowerShell

```powershell
$py = ".\.venv\Scripts\python.exe"
$sdk = "$HOME\Downloads\PySor.zip"
$data = "$HOME\MDC-Classroom\txf-study"
& $py -m bars probe --sdk $sdk
& $py -m live.usage
```

### Mac 終端機

啟動 Docker Desktop 或第 9 課的本機 Colima。若使用 Colima，請把 `CTX` 換成 `docker context ls` 列出的本機名稱，例如 `colima-sorclass`。

```bash
source .venv/bin/activate
CTX=desktop-linux
MDC="$HOME/sor-mdc-sdk/MDC.zip"
DATA="$HOME/MDC-Classroom/txf-study"
python3 -m bars probe --mdc-sdk "$MDC" --context "$CTX"
python3 -m live.usage
```

## 4. 只開一個終端機，觀察五分鐘

確認 `--fee`、`--slippage` 和 `--tax-rate` 適合你的實驗。以下是課堂假設。`--seconds` 接受 5 至 900 秒，從訂閱受理起算。

### Windows PowerShell

```powershell
& $py -m paper live --data $data --product TX --sdk $sdk --seconds 300 --fast 2 --slow 5 --fee 20 --slippage 1 --tax-rate 0.00002
```

### Mac 終端機

```bash
python3 -m paper live --data "$DATA" --product TX --mdc-sdk "$MDC" --context "$CTX" --seconds 300 --fast 2 --slow 5 --fee 20 --slippage 1 --tax-rate 0.00002
```

1. 確認畫面是 `PAPER`、正確合約和每點金額。只在私人終端機提示中輸入 MDC 的主機與埠、代號、密碼。不要寫進指令。
2. 等待 `MDC Complete (20)` 與訂閱受理。程式依原資料夾的代碼核對本次有效主檔。若已到期，先回第 12 課改存另一份新約。
3. 回補最近 60 分鐘並接續即時。首次即時收盤時，取該分鐘之前最多 `slow − 1` 根連續收盤價暖機。暖機不產生交易，缺口前的資料不沿用。
4. 觀察 `PAPER … 收盤` 與 `本機模擬成交`。正常結束會要求解除訂閱，資料夾內更新分 K 檔案，另在報告目錄列出結果。沒有形成交易也可能是正常結果。`REALTIME` 只說明資料層收到更新，仍須核對策略報告。

## 5. 一次回呼中看見兩根棒，先處理哪一根？

[接收程式](../bars/__main__.py)先把整批寫入 [SQLite](../bars/store.py)，[模擬程式](../paper/stream.py)才讀取這一批實際發生的變化。以一口多單、滑價一跳為例。

| 批次 | 收到的合成事件 | 本機結果 |
| --- | --- | --- |
| A | 回補歷史 09:03 及以前 | 只供暖機 |
| B | 09:04 即時收盤產生做多訊號，同批 09:05 開棒累計量 2 | 記住 2，還沒有成交 |
| C | 09:05 重送量 2 | 不增加部位 |
| D | 09:05 即時更新量 5，最新價 108 | 買入參考價 108，記為 109 |
| E | 09:05 同樣的更新重送一次 | 部位保持一口 |

第一次看到當分鐘的累計量只當基準。即使開棒和收盤分批到達，也要等量增加的後續 `UPDATE`。只採主機接收時屬於當前分鐘的最新價。回呼沒有給本例可驗證的逐筆撮合時刻，報告只列所屬分鐘。

在 `fills.csv` 找 `volume_before` 和 `volume_now`。上例應為 2 和 5。這兩個欄位是行情的累計成交量，僅用來核對是否有新成交。反手兩腿共用同一事件，模型不推估該價能成交幾口。離線重播記錄人工安排的數量，開盤價回測則留空。

若整分鐘沒有合格更新，等該分收盤將前一個訊號標為 `EXPIRED`，再依新收盤價重新判斷。收盤遲到超過 10 秒、開始判斷後缺棒、出現收盤衝突或連線中止時停止。10 秒是教學門檻。已處理收盤的中斷案例會留下 `PARTIAL` 報告，啟動前失敗可能沒有報告。不要把中斷結果併入完整樣本。

每次開始都從空手起算。時間到或按 Ctrl+C 不會替你平倉，也不會在下一次接續部位。行情保留在本機，報告也可能含受授權限制的價格和時間，請勿上傳或公開投影。

[上一課　回測與交易成本](backtest.md)　·　[下一課　核對績效報告](performance.md)
