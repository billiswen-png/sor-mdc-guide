# 09W　收盤後核對 300 根一分 K

同一分鐘出現兩個成交量，回測應該用哪一個？最後一根沒出現在 CSV，怎麼分辨是沒有成交，還是行情服務尚未標記收盤？這一課用 **同一契約、兩次歷史查詢與異常分鐘的逐筆成交** 回答這兩個問題。

[日盤資料的準備方式](day.md) · [安裝 v2.7.0](install.md) · [Python 程式](../sormdc/recheck.py) · [Mac 記憶體實測](memory.md)

**下一步**　準備好已核對的 300 根後，可直接進入 [12A 期交所逐筆交叉驗證](taifex.md)。v2.7.0 也能在本次正式指令加入 `--taifex-out`，登出後自動下載公開檔。

## 1. 確認資料範圍

本課只處理臺股期貨 TXF 一般日盤，台北時間 **08:45 含至 13:45 不含**。先查看[期交所契約規格](https://www.taifex.com.tw/cht/2/tX)與[交易日曆](https://www.taifex.com.tw/cht/4/calendar)。到期日的到期契約、縮短交易、假日、夜盤及已離開主檔的契約不適用。不可為了湊滿 300 根改查其他月份。

- 先完成 [09U](day.md) 的日盤觀察，等程式登出，關閉可能寫入 SQLite 的工具。資料夾內需有同一日期與契約的 `mdc.sqlite3`，至少 298 根已確認分鐘。
- 過了 13:46 再做。以下以 2026-12-29 為例，日期要換成實際觀察日，來源路徑要指向當時的 `--out`。安裝版只接受當前 TXF 主檔仍唯一有效、未到最後交易日的原契約。
- 資料庫、CSV 和圖表都含行情，請留在私人資料夾。新資料夾不得已存在，也不可放在原資料夾裡。

## 2. 先在本機檢查

Windows PowerShell 和 Mac 終端機都能執行以下指令。請先啟用安裝 v2.7.0 的虛擬環境。檢查來源時不會登入。

```bash
sormdc --version
sormdc doctor
sormdc usage
python -I -m sormdc.postclose --source "$HOME/MDC-Classroom/txf-session" --date 2026-12-29
```

範例中的 `LOCAL 2026-12-29 ROWS 299 CLOSED 298 REQUESTS 0` 表示資料庫有 299 個分鐘，其中 298 根已確認。可在下載的教材根目錄執行下一行，找出不一致的分鐘。原資料尚有問題時，結束碼 1 是預期結果。

```bash
python -I tools/check_day.py --out "$HOME/MDC-Classroom/txf-session" --date 2026-12-29
```

## 3. 正式覆核並另存

**指令與下一節的 Python 寫法擇一使用。** 正式執行時依提示在本機輸入 MDC 主機與埠、登入代號和密碼。每輪預留 6 次，依序為登入 1 次、主檔 1 次、歷史一分 K 2 次，再依異常分鐘查 0 至 2 次逐筆。請將其他工具用量一起納入[每日 1,000 次上限](usage.md)。

```bash
python -I -m sormdc.postclose --source "$HOME/MDC-Classroom/txf-session" --date 2026-12-29 --live --out "$HOME/MDC-Classroom/txf-verified"
```

2026-12-29 在 Apple Silicon Rosetta 版執行，核對結果如下。程式只列出狀態、時間與根數。

```text
VERIFIED 300/300 | SDK_CLOSED 299
TICK_CHECK 13:01 13:44
TICK_REBUILT 13:44
```

`SDK_CLOSED` 是原廠帶收盤旗標的根數。`TICK_CHECK` 列出經逐筆重算的分鐘，其中 `TICK_REBUILT` 由本機完成，原廠仍未提供收盤旗標。**核對通過 300 根，其中原廠收盤 299 根、逐筆重建 1 根。** 若研究規則只允許原廠收盤列，這天仍不符該條件。

## 4. 在 Python 呼叫同一流程

將下列內容另存為 `check_close.py`。啟用同一個環境後執行 `python -I check_close.py`。程式詢問日期，帳密只在登入時互動輸入。

```python
from datetime import date
from pathlib import Path
import sormdc

folder = Path.home() / "MDC-Classroom"
day = date.fromisoformat(input("日盤日期 YYYY-MM-DD ").strip())
try:
    report = sormdc.recheck_day(
        folder / "txf-session",
        folder / "txf-verified",
        day=day,
    )
except sormdc.Error:
    raise SystemExit("未完成核對，請保留原資料，檢查日期、主檔、用量與行情權限。")

print("核對根數", report.matched, "原廠收盤", report.sdk_closed)
print("逐筆覆核", *report.verified)
print("逐筆重建", *report.reconstructed)
```

## 5. 讀回檔案，檢查每一欄

在教材根目錄執行。這一步不連線。

```bash
python -I tools/check_day.py --out "$HOME/MDC-Classroom/txf-verified" --date 2026-12-29
```

檢查程式會逐列比對資料庫與 CSV 中的契約、起訖時間、開高低收、量、狀態和分鐘數。這次結果為 `CLOSED 300/300` 及 `CSV OK | 1m 300 | 5m 60 | 15m 20 | REPEATS 0`。新資料夾內的 `chart.html` 可直接在本機開啟。

新資料庫的 `minutes` 是本機可用的完成列。`postclose` 以 `start` 對應每根一分 K，另外記錄原檔 SHA-256、原狀態、MDC 旗標、核對方式和納入的逐筆筆數。可用 SQLite 工具唯讀執行下列查詢，檢視資料來源。

```sql
SELECT method, original_state, sdk_flags, COUNT(*) AS bars
FROM postclose
GROUP BY method, original_state, sdk_flags
ORDER BY method
```

| 本機核對方式 | 原資料狀態 | 收盤後 MDC 旗標 | 根數 |
| --- | --- | --- | ---: |
| `SDK_CLOSED` | `CLOSED` | `0x25` | 298 |
| `TICK_VERIFIED` | `CONFLICT` | `0x25` | 1 |
| `TICK_REBUILT` | `ABSENT` | `0x21` | 1 |

資料庫以十進位儲存旗標，37 對應 `0x25`，33 對應 `0x21`。原日盤資料庫保留即時與歷史回覆，核對程式不會回寫或重新累加成交量。

v2.7.0 起，曾查詢逐筆的分鐘會在 `postclose_seconds` 留下逐秒同價量的分組數與 SHA-256。舊資料可直接做 300 根價量核對，不會從既有分鐘反推逐秒分布。

## 6. 13:01 成交量為什麼不同

2026-12-29 的日盤紀錄顯示，13:01:12 重新啟動時，13:01 這一分鐘已經開始。MDC 即時分 K 在 13:02 標籤回報 `0x14`，即時與收盤查詢的開高低收相同，只有即時成交量較大。

1. 檢查原始事件。13:01 只有一筆即時完成列寫入，後續歷史列被記為衝突。資料庫沒有把兩個成交量相加。另三段工作階段的第一根即時完成列都與收盤歷史一致。
2. 分別將純歷史一分 K 的查詢終點放在 13:45:00.001 與 13:46:00.001。兩批各 300 列，時間、價量和旗標全部相符。與收盤當下可比對的 299 根歷史列也逐根一致。
3. 用歷史逐筆查詢前後各多取 10 秒，只納入 `[13:01:00.000, 13:02:00.000)`。依原始順序計算首價、最高、最低、末價與每筆量的總和。五個欄位都等於歷史一分 K。相同毫秒可以有多筆成交，不能只按時間去重。

把即時量減掉歷史量，再與分鐘開頭的成交比較。差額比 13:01:00 至 13:01:12 前的合計量小，無法用整段重算兩次解釋。第一筆成交量雖然等於差額，這一分鐘也有多筆同量成交，不能單憑數量指認某一筆重複。

**採用歷史量有逐筆依據。** 差異在收到的即時完成列已存在，發生在歷史銜接即時的分鐘。原資料未保存該分鐘完整的即時逐筆序號，無法判定是哪一筆重複、是否有服務端修訂，或哪一層造成差異。不能預設每次重連都需扣量。

## 7. 為什麼 13:44 沒有出現在舊檔

原廠 `mdcs.h` 的國際歸線 `DockMode=0` 使用結束標籤。`13:45` 指向 `[13:44:00.000, 13:45:00.000)`。原始 [分 K 篩選器](../bars/native.py) 只交付具收盤旗標的歷史列。收盤後再次查詢，兩種終點的最後一列仍是 `History | Open`。因此可以重現舊版只留下 299 列的原因。無法從這個旗標推定服務端何時改為收盤。

新版的收盤覆核先保留原始尾列，查詢 `13:43:50.000` 至 `13:45:10.001` 間的歷史逐筆，只使用 13:44 這一分鐘。逐筆重算與兩次尾列五欄全等，才另存本機完成列。一般 `kbars()` 及盤中訂閱的收盤條件保持不變。

另以 `DockValue=5` 查詢時，這次仍收到與一分 K 完全相同的 300 列。五分與十五分 K 都由已核對分鐘重新分組。兩次查詢終點及逐筆都來自 MDC，這是同一行情服務內的交叉核對。若要獨立比對，請先確認[期交所每筆成交檔](https://www.taifex.com.tw/cht/3/dlFutPrevious30DaysSalesData)已包含當日日盤、相同商品與月份，並對齊成交量單位。清晨更新的檔案可能只有夜盤。

## 8. 哪些情況必須停下來

| 遇到的情況 | 處理方式 |
| --- | --- |
| 來源少於 298 根已確認列、混合日期或仍在寫入 | 先結束寫入，檢查來源。大量缺口請依[歷史行情教學](history.md)另取同一契約，勿改資料庫狀態 |
| 主檔找不到同約、日期不同或最後交易日已到 | 停止，保留原資料，不自動換月 |
| 少一個標籤、重複、亂序、兩次歷史不一致，或中間列還在形成 | 不產生核對結果，請檢查時區、歸線及資料是否已更新 |
| 逐筆空白、錯日、回覆超過 30,000 筆或價量有任一欄不符 | 停止，不補零、不放寬成交量容差。核對行情權限及範圍後再決定是否重查 |
| 已有輸出目錄、寫入中斷或登出未確認 | 不重用該輸出位置。先確認程序已結束、檢查磁碟空間與用量，保留原檔 |

本次使用 Mac Rosetta 版 v2.6.0 完成正式登入、共計六次的查核與正常登出。另一次登入取得的 MDC 回覆經離線重算，與套件直接查詢的 SQLite、三份 CSV 和圖表逐位元組相符。未執行 Windows 正式登入、SOR 帳務操作或委託。
