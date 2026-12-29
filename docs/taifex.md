# 12A　用期交所逐筆核對 MDC 一分 K

日盤結束後，怎麼確認每一分鐘的價格和成交量？這一課將[期交所的每筆成交檔](https://www.taifex.com.tw/cht/3/dlFutPrevious30DaysSalesData)按分鐘重算，再與本機 MDC 資料庫逐根比對。Windows PowerShell 與 Mac 終端機使用相同指令。

**2026-12-29 日盤實測結果為 300/300 根相符。** 開、高、低、收、成交量共 1,500 個欄位全部相同。13:01 與 13:44 另做逐秒同價量核對，兩個分鐘均通過。原廠收盤旗標和本機重建標記各自保留。

[安裝 v2.8.0](install.md) · [日盤觀察](day.md) · [MDC 收盤覆核](postclose.md) · [核對程式](../sormdc/exchange.py)

跨午夜的臺股期貨請改用 [12B 夜盤逐筆紀錄與斷線回補](night.md)，分別指定開盤日和歸屬交易日。

## 1. 選擇已經有的資料

啟用安裝 `sormdc` 的 Python 環境。先檢查版本與指令說明。

```bash
sormdc --version
sormdc taifex --help
sormdc usage
```

| 手上的資料 | 從哪裡開始 | 券商電文 |
| --- | --- | ---: |
| 已完成 [09W](postclose.md)，資料夾內有 `mdc.sqlite3` 和 300 根完成列 | 第 2 節，自動下載期交所逐筆 | 0 |
| 已有同日的期交所原始 CSV 版 ZIP 及 MDC 完成列 | 第 3 節，完全離線重算 | 0 |
| 只有 [09U](day.md) 的日盤觀察資料，至少 298 根已確認，其餘待查 | 第 4 節，先覆核 MDC，再交叉驗證 | 最多 6 |

以下日期與資料夾對應實測流程，請改成自己的交易日及來源位置。每次為 `--out` 選一個尚未建立的私人資料夾。請先關閉正在寫入的程式，並確認日期是[期交所交易日](https://www.taifex.com.tw/cht/4/calendar)。

本課以 [臺股期貨一般交易時段](https://www.taifex.com.tw/cht/2/tX)為範圍，限定同一台北日期、同一實際月份，從 08:45 含至 13:45 不含。到期契約提前收盤、臨時休市、縮短交易與夜盤都不適用。不能以換月或補零方式湊足 300 根。

## 2. 自動下載並核對

```bash
sormdc taifex --source "$HOME/MDC-Classroom/txf-verified" --date 2026-12-29 --out "$HOME/MDC-Classroom/txf-exchange"
```

程式只會向期交所請求指定日期的公開 ZIP，不用交易帳密。契約月份來自本機資料庫，不會上傳這個資料庫。正常完成後會看到以下摘要。

```text
TAIFEX MATCH | 300/300 | AVAILABLE 300 | HTTP 1 | BROKER 0
SECOND_PRICE_VOLUME MATCH 13:01 13:44
```

第一行是逐根結果。第二行只會列出有 MDC 逐筆核對紀錄且通過的分鐘。若使用 v2.6.0 舊資料夾，仍會核對開高低收及成交量，逐秒欄位顯示 `NOT_CHECKED`。

### 網站已有今天的檔案，為何還要等

交易日檔案可能在清晨先提供夜盤，稍後才補進同日的一般交易時段。2026-12-29 的清晨檔更新時間為 05:10:54，14:41:32 的版本才包含本次查核的完整日盤。兩者檔名相同。每天更新時間可能不同，程式會讀取實際內容。

第一次顯示 `PENDING` 時，先確認輸出目錄尚未建立。接著可在前景等候，以下範例最多等 180 分鐘。

```bash
sormdc taifex --source "$HOME/MDC-Classroom/txf-verified" --date 2026-12-29 --out "$HOME/MDC-Classroom/txf-exchange" --wait-minutes 180
```

等候期間約每 5 分鐘檢查一次，最後一次依剩餘時間調整。有更新時間時送出 `If-Modified-Since`。收到 HTTP 304 只表示檔案未變，不能算核對成功。等待上限 240 分鐘，最多 49 次公開 HTTP 請求。只有當日檔尚未出現或僅見夜盤才繼續等待。網路或格式錯誤會停止。按 Ctrl+C 可結束，沒有背景排程。

## 3. 留存檔案與離線重算

核對完成後，請在新的私人資料夾查看下列檔案。原始行情與核對明細均應留在本機。

| 檔案 | 用途 |
| --- | --- |
| `Daily_2026_12_29.zip` | 當次比對使用的期交所 CSV 版原始壓縮檔，實際檔名依日期變動 |
| `minutes.csv` | 依台北開盤時間排列的 300 列，含兩邊價量、原始旗標、重建來源和差異 |
| `differences.csv` | 只列出不一致或缺少的分鐘。完全相符時只有欄名 |
| `summary.json` | 結果、日期、契約月份、逐欄相符數、取得方式、HTTP 次數與 SHA-256 |

重新計算時直接傳入原始 ZIP。也可從[官方下載頁](https://www.taifex.com.tw/cht/3/dlFutPrevious30DaysSalesData)手動選擇 CSV 版。不要先用 Excel 開啟另存或將 RPT 改名。若網站已超出前 30 個交易日的提供範圍，請使用當時保存的檔案。

```bash
sormdc taifex --source "$HOME/MDC-Classroom/txf-verified" --date 2026-12-29 --archive "$HOME/MDC-Classroom/txf-exchange/Daily_2026_12_29.zip" --out "$HOME/MDC-Classroom/txf-replay"
```

離線核對應顯示 `HTTP 0 | BROKER 0`。比對兩份 `summary.json` 的 `mdc_sha256` 與 `taifex_sha256`，確認使用的資料版本相同，再檢查 `files` 中兩份 CSV 的雜湊是否相符。雜湊可辨識檔案版本，無法單獨證明手動提供的 ZIP 來源。

## 4. 讓 MDC 收盤覆核自動接續期交所驗證

**已有 300 根完成列時請直接用第 2 節。** 只有需要重新登入 MDC 覆核時，才執行這一行。需先完成 [09W](postclose.md) 的資料檢查、確認行情權限和每日剩餘額度。

```bash
sormdc postclose --live --source "$HOME/MDC-Classroom/txf-session" --date 2026-12-29 --out "$HOME/MDC-Classroom/txf-verified" --taifex-out "$HOME/MDC-Classroom/txf-exchange" --wait-minutes 180
```

1. `--out` 保存 MDC 結果。登入與主檔各 1 次、歷史一分 K 兩次、異常分鐘逐筆最多 2 次，共計 4 至 6 次。帳密依提示在本機輸入。
2. 確認 MDC 正常登出，另存完成列。需要逐筆核對的分鐘會保存逐秒同價成交量的分組數和摘要。
3. `--taifex-out` 保存期交所核對結果。等候期交所期間沒有 MDC 登入或重查。即使回傳 `PENDING`，已完成的 MDC 資料仍可保留。後續執行第 2 節即可。

教材用量和其他程式或裝置的用量合計不得超過[每日 1,000 次](usage.md)。本課不會送出交易委託。

## 5. 在 Python 中自動判讀結果

以下程式適合已有 MDC 收盤資料、只想做外部核對的情境。另存為 `verify_exchange.py`，啟用虛擬環境後執行 `python -I verify_exchange.py`。

```python
from datetime import date
from pathlib import Path
import sormdc

home = Path.home() / "MDC-Classroom"
day = date.fromisoformat(input("交易日 YYYY-MM-DD ").strip())
try:
    report = sormdc.crosscheck_day(
        home / "txf-verified",
        home / f"exchange-{day}",
        day=day,
        wait_minutes=180,
        on_status=lambda state, n: print(state, "公開檔案檢查次數", n, flush=True),
    )
except sormdc.Error as exc:
    print(exc)
    raise SystemExit(2)

print(report.status, report.matched, "/ 300")
print("逐秒同價量相符", *report.second_matches)
if report.status == "PENDING":
    raise SystemExit(3)
for clock, fields in report.differences:
    print(clock, fields)
if report.status != "MATCH":
    raise SystemExit(1)
```

## 6. 如何把逐筆組成一分 K

- **契約**　將 MDC 的 `TXF.YYMM` 對應到期交所商品 `TX` 的同一到期年月 `YYYYMM`。不混入小型、微型、連續月、其他月份或跨月價差列。
- **日期與時段**　檔內可能有前一交易日傍晚、隔日凌晨與本次日盤。只取指定日期 08:45:00 至 13:44:59 的成交，保留開盤集合競價。13:45 結束標籤要與 13:44 開始的分鐘比。
- **價格**　同一秒可能有多筆不同價格。保留檔案原始順序，首筆、最大、最小與末筆依序對應開、高、低、收。即使時間、價與量完全相同，也不能只憑這些欄位刪除成交。
- **成交量**　單式成交的 `成交數量(B+S)` 為雙邊合計，逐列檢查為正偶數後除以 2，再加總為單邊口數。價格和成交量皆採精確比較。`volume_mdc_minus_tx` 大於零代表 MDC 較大。
- **逐秒核對**　MDC 時間精度可到毫秒，期交所檔案使用秒。針對先前有查詢 MDC 逐筆的分鐘，兩邊分別以同一秒與同一成交價分組，合計單邊量，按秒、價格排序後比對分組數和 SHA-256。分組一致仍不能據此識別單筆委託。

## 7. 2026-12-29 兩個異常分鐘的結論

| 分鐘 | 原始問題 | 期交所交叉驗證 |
| --- | --- | --- |
| 13:01 | 重連所在分鐘的即時完成列成交量偏大 | 期交所重算的量與 MDC 歷史量相同，開高低收也一致。採用歷史量的處理通過驗證 |
| 13:44 | 原廠尾列仍為 `0x21`，原始輸出少一根 | 期交所逐筆重算五欄和 MDC 本機重建列一致。仍保留 `TICK_REBUILT`，沒有更改原廠旗標 |

兩分鐘的原始逐筆列數都不同，但逐秒同價的成交量全部一致。這支持當天採用的價量，仍無法從公開逐筆檔反推出即時串流發生差異的確切環節。

**為什麼日報表總量可能較大？** [期交所逐筆下載頁](https://www.taifex.com.tw/cht/3/dlFutPrevious30DaysSalesData)註明不含鉅額。[期貨每日交易行情](https://www.taifex.com.tw/cht/3/futDailyMarketReport)的成交量包含價差及鉅額。當天另查同月份日盤與[鉅額各商品成交資訊](https://www.taifex.com.tw/cht/3/productOrder)，日報表和單式逐筆的量差，恰等於該月份涉及的價差對價差成交量加上日盤鉅額成交量。這是當天的額外查證。程式不會把日報表差額分攤回分鐘。

本次使用同日正式 MDC 歷史回覆，在本機重算異常分鐘的逐秒摘要，再以 Mac Rosetta 版安裝檔下載當天期交所資料。兩邊逐根核對、原始 ZIP 離線重算及舊資料庫相容性檢查均通過。核對程序沒有重新登入券商。

## 8. 讀懂結束碼

| 結束碼 | 畫面 | 下一步 |
| ---: | --- | --- |
| 0 | `MATCH` | 300 根與所有可用的逐秒核對都通過。保留檔案及摘要 |
| 1 | `DIFFERENT` 或 `INCOMPLETE` | 開啟 `differences.csv`。`MISSING_TX` 為缺分鐘，`second_price_volume` 表示逐秒同價量不符。暫停使用有疑義的區間 |
| 2 | `ERROR` 或參數錯誤 | 核對資料夾、日期、契約、ZIP 格式及 HTTPS 憑證。未完成的輸出不要交給回測 |
| 3 | `PENDING` | 僅見夜盤或當日檔尚未提供。稍後只重跑期交所核對，保持原 MDC 資料不變 |
