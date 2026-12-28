# 13　用 SQLite 儲存資料，建置 1、5、15 分 K

完成[第 12 課](history.md)的 `demo` 或 `history` 之後，這一課可以全程離線操作。先[開啟合成 K 線圖](https://billiswen-png.github.io/sor-mdc-guide/chart.html)，按「5 分 K」，點最左邊的第一根。你應該看到 **開 100、高 106、低 99、收 105、量 30**。接下來用資料表驗算。

## 1. 找到資料並檢查筆數

在教材根目錄執行，選自己的平台。預設看合成案例，若已下載行情，將下面路徑末端的 `demo` 改成 `txf-study`。正式資料只在私人電腦查看。

### Windows PowerShell

```powershell
$py = ".\.venv\Scripts\python.exe"
$folder = "$HOME\MDC-Classroom\demo"
& $py -m bars inspect --out $folder
Get-ChildItem -LiteralPath $folder
Start-Process "$folder\chart.html"
```

### Mac 終端機

```bash
source .venv/bin/activate
FOLDER="$HOME/MDC-Classroom/demo"
python3 -m bars inspect --out "$FOLDER"
ls -lh "$FOLDER"
open "$FOLDER/chart.html"
```

`inspect` 唯讀開啟 SQLite，列出整份資料的狀態統計、**最近一次**請求的處理結果，以及最後五個分鐘。有限歷史查詢還會列出該次沒收到的分鐘數和前五個待查時間。若查詢零筆且原先沒有資料，只有資料庫，暫時不會有圖或 CSV。

| 檔案 | 保存的內容 | 何時更新 |
| --- | --- | --- |
| `mdc.sqlite3` | 來源、請求、通過檢查的事件與最新一分 K | 每批資料通過檢查後提交 |
| `bars-1m.csv` | 每個開盤分鐘一列 | 正常結束或手動匯出 |
| `bars-5m.csv` 和 `bars-15m.csv` | 依時鐘切分的 5 分、15 分區間 | 重新從一分 K 計算 |
| `chart.html` | 本機互動圖，含價量，不依賴外部網站 | 結束、手動匯出或接收期間定期重建 |

圖表每個週期最多保留最近 120 根，窄螢幕顯示其中一部分。點一下圖，再用鍵盤左右鍵或「上一根」「下一根」逐根查看。「最早」與「最新」會跳到圖表兩端。CSV 包含資料庫中的整段資料。停止時尚未確認收盤的棒會標為 `STALE`，合成重播頁則能回看它還在形成的時刻。

## 2. 先弄清楚時間標籤

本課固定使用 `TimeZone=0`（交易所當地時間）與 `DockMode=0`（國際歸線）。對 TAIFEX 而言，時間為 UTC+8。合約主檔的最後交易日、當地日曆日期與夜盤所屬的交易日，各有不同用途。

| 事件 | SDK 的分 K 結束標籤 | CSV 的開盤時間 |
| --- | --- | --- |
| 09:00:00.000 至 09:00:59.999 | 當日 09:01:00.000 | 當日 09:00 |
| 恰好 09:01:00.000 | 當日 09:02:00.000 | 當日 09:01 |
| 23:59:30.000 | 次日 00:00:00.000 | 當日 23:59 |

[時間轉換](../bars/model.py)將 `Date` 當作 YYYYMMDD、`Time` 補足九位 HHMMSSfff，再從結束標籤減 60 秒。例子中的 `90100000` 補完是 `090100000`。資料庫的 `start` 是 Unix 秒，CSV 使用 `2026-01-05T09:00+08:00` 這類帶時區的時間。程式不會把夜盤按午夜切成兩個交易日，也沒有推算交易日。若比對其他看盤軟體，請先核對合約、時區、歸線方法以及標示開盤或結束時間。

## 3. 用五根一分 K 驗算

在合成資料夾開啟 `bars-1m.csv`，看前五列。這裡的成交量是每一根分 K 內的量。

| 開盤分鐘 | 開 | 高 | 低 | 收 | 量 |
| --- | --- | --- | --- | --- | --- |
| 09:00 | 100 | 102 | 99 | 101 | 4 |
| 09:01 | 101 | 104 | 100 | 103 | 6 |
| 09:02 | 103 | 105 | 102 | 104 | 5 |
| 09:03 | 104 | 104 | 101 | 102 | 7 |
| 09:04 | 102 | 106 | 102 | 105 | 8 |

按時間排序後，取第一個開盤價、最高價的最大值、最低價的最小值、最後一個收盤價，再把五根的成交量相加。`4 + 6 + 5 + 7 + 8 = 30`。打開 `bars-5m.csv`，第一列應該是下面的結果。

```text
source,exchange,symbol,period_min,start,end,open,high,low,close,volume,state,minutes
demo,TAIFEX,SIM.01,5,2026-01-05T09:00+08:00,2026-01-05T09:05+08:00,100.0,106.0,99.0,105.0,30,CLOSED,5
```

[aggregate 函式](../bars/model.py)按時鐘的整 5 或 15 分切組。09:03 開始查到的第一組仍屬於 09:00 到 09:05，但只有 09:03 和 09:04，`minutes=2`，因此標記 `PARTIAL`。整段沒有收到的區間不造棒，也不沿用上一筆價格。

## 4. 區分有數值與可以採用

| 狀態 | 代表什麼 | 如何處理 |
| --- | --- | --- |
| `CLOSED` | 已確認收盤。多分 K 所需的每分鐘都已收齊 | 用來核對已完成的 K 線 |
| `OPEN` | 目前還在形成，後續可能變動 | 只當作暫時畫面 |
| `STALE` | 已過該分鐘或停止接收，尚未確認收盤 | 重新查詢這個時段 |
| `PARTIAL` | 該組缺少分鐘或中間有未確認的棒 | 回查起訖、交易時段與授權 |
| `CONFLICT` | 同一分鐘收到不同的收盤內容 | 保留舊值及事件紀錄，暫不採用，另開資料夾重查並核對 |

例如合成範例完成後，`bars-1m.csv` 有 61 列，`bars-5m.csv` 有 13 列，`bars-15m.csv` 有 5 列，均不含欄名。各檔的最後一列都是 10:00 開始、尚待核對。只採用 `state=CLOSED` 時分別剩 60、12、4 列。讀檔時也要看有無跨時段缺口。

## 5. 看懂資料庫與去重

[資料庫程式](../bars/store.py)固定每個資料夾只放一個資料來源、一個實際合約與一種歸線方式。`series` 保存這組身分。`requests` 保存每次請求範圍和結果，本機流水號與 MDC 的 `RequestId` 分開管理。

`events` 保留通過驗證、落在區間裡的分 K 更新，包含原始日期、時間、旗標、價量及處理結果。`minutes` 用開盤時間做主鍵，每個分鐘只有一列。相同資料重播會留下 `REPEAT` 紀錄，已收盤的內容不會被遲到的開棒覆蓋。一批中若有無效的價量或日期，整批不寫入。

熟悉 SQL 的學員可用本機 SQLite 工具唯讀打開 `mdc.sqlite3`。先檢查哪些分鐘出現多個版本，再看最近五根已收盤資料。

```sql
SELECT datetime(start, 'unixepoch', '+8 hours') AS local_start,
       COUNT(*) AS revisions, GROUP_CONCAT(result) AS actions
FROM events GROUP BY start HAVING COUNT(*) > 1 ORDER BY start DESC LIMIT 5;

SELECT datetime(start, 'unixepoch', '+8 hours') AS local_start, o, h, l, c, v
FROM minutes WHERE state = 'CLOSED' ORDER BY start DESC LIMIT 5;
```

## 6. 離線重建 CSV 與圖表

先等下載或訂閱結束，關閉試算表中的 CSV。保留 `mdc.sqlite3`，執行下列指令會替換同名 CSV 與圖表。自行做筆記請存到另一份檔案。

### Windows PowerShell

```powershell
& $py -m bars export --out $folder
```

### Mac 終端機

```bash
python3 -m bars export --out "$FOLDER"
```

匯出不會重新登入或補下載缺少的資料。要補查請回到[指定日期查詢](history.md)，沿用實際行情資料夾。

[上一課　歷史查詢](history.md)　·　[下一課　串接即時更新](follow.md)　·　[圖表與 CSV 程式](../bars/output.py)
