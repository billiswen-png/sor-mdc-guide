# 25　樣本內與樣本外

做完本課，你會有一份 **只用歷史訓練資料選參** 的開發報告。先看第一輪，暫時不要執行 `verify`。下一課才檢查後續各輪，最後一課才開啟獨立測試段。

## 1. 選資料，先不要看收益

| 持有的資料 | 建議做法 |
| --- | --- |
| 沒有券商環境 | 使用[第 24 課](optimize.md)內建 300 根，或執行下方 60 根檔案練習 |
| 第 12 課下載的歷史檔 | `--data` 接資料夾、`mdc.sqlite3` 或第 13 課的 `bars-1m.csv`。先選同一合約的一段完整分鐘 |
| 有同一合約多個日期 | 改用[每日固定時段](walk.md)，檢查實際入選日期，跨休市不補假棒 |

先停止即時寫入，為本次實驗保留同一份私人檔案快照。程式唯讀開啟行情，會檢查商品與檔案、收盤狀態、OHLC、成交量和時間順序。**全程不查詢券商**。缺資料請先檢查已有檔案。確需補資料才按[第 12 課](history.md)授權流程下載，每次 `history` 預留 3 次，先查[每日餘額](usage.md)，全課合計不超過 1,000 次。

## 2. 用 60 根練一次檔案讀取

下面會在家目錄建立第 12 課的合成資料，`plan` 從資料夾讀 SQLite，`fit` 從同一批匯出的 CSV 回測。兩條路都會排除尚未收盤的最後一根，不會讀取真實帳務。

### Windows PowerShell

```powershell
py -3.13 -m bars demo
$sample = "$HOME\MDC-Classroom\demo"
$small = @("--product","DEMO","--train","20","--test","10","--gap","1","--holdout","8","--fast","2,3","--slow","5,6","--stop-loss","4,8","--min-trades","1")
py -3.13 -m study plan --data $sample @small
py -3.13 -m study fit --data "$sample\bars-1m.csv" @small
```

### Mac 終端機

```bash
python3 -m bars demo
SAMPLE="$HOME/MDC-Classroom/demo"
SMALL=(--product DEMO --train 20 --test 10 --gap 1 --holdout 8 --fast 2,3 --slow 5,6 --stop-loss 4,8 --min-trades 1)
python3 -m study plan --data "$SAMPLE" "${SMALL[@]}"
python3 -m study fit --data "$SAMPLE/bars-1m.csv" "${SMALL[@]}"
```

核對 60 個可用單位、8 組、3 輪，含最終預選共 32 次訓練。這個小檔案供檢查資料流程，單一短時段和很低的成交門檻無法支持策略有效的結論。

## 3. 換成已下載的 MDC 一分 K

以下沿用第 12 課的 `txf-study`。**先確認商品根與每點價值**，TXF 使用 `TX`，MXF 使用 `MTX`，商品代碼無法判定時以主檔為準。核對[成本模型](backtest.md)，把手續費、滑價與估稅率換成事前記錄的研究假設。範例本金、成本都不代表實際收費。

選一個檔案中確有 **08:45 至 13:44 共 300 根連續收盤棒** 的日期。終點 13:45 不含在內，時間一律台北。此為練習範圍，須自行核對該交易日、合約與收盤時間。若沿用第 12 課的 **09:00 至 10:00** 這 60 根，直接用上一步的短窗，把 `DEMO` 改成 `TX`，把 `--data` 改指向實際資料，並加上當日的 `--from` 與 `--to`。

### Windows PowerShell

```powershell
$data = "$HOME\MDC-Classroom\txf-study"
py -3.13 -m bars inspect --out $data
$day = Read-Host "檔案中已有的日期 YYYY-MM-DD"
$run = "$HOME\MDC-Classroom\studies\tx-$day-A"
$cfg = @("--product","TX","--from","$day 08:45","--to","$day 13:45","--fast","2,4","--slow","6,10","--stop-loss","4,8","--take-profit","6,12","--trailing-stop","off,5","--fee","20","--slippage","1","--tax-rate","0.00002")
py -3.13 -m study plan --data $data @cfg
py -3.13 -m study fit --data $data @cfg --out $run
Start-Process "$run\report.html"
```

### Mac 終端機

```bash
DATA="$HOME/MDC-Classroom/txf-study"
python3 -m bars inspect --out "$DATA"
printf '檔案中已有的日期 YYYY-MM-DD ' && read -r DAY
RUN="$HOME/MDC-Classroom/studies/tx-$DAY-A"
CFG=(--product TX --from "$DAY 08:45" --to "$DAY 13:45" --fast 2,4 --slow 6,10 --stop-loss 4,8 --take-profit 6,12 --trailing-stop off,5 --fee 20 --slippage 1 --tax-rate 0.00002)
python3 -m study plan --data "$DATA" "${CFG[@]}"
python3 -m study fit --data "$DATA" "${CFG[@]}" --out "$RUN"
open "$RUN/report.html"
```

逐行執行，`plan` 成功後再 `fit`。`--out` 必須指向未使用的新目錄。保留原始設定、所有嘗試與資料版本。若改用 CSV，直接將 `--data` 的變數設為檔案路徑，略過只接資料夾的 `bars inspect`。指定時窗遇到缺分鐘、重複、零量或未收盤會停止，不能把 5 分 K 改檔名或以昨日收盤補洞。

## 4. 解剖第一輪

回到 300 根**合成**案例。先排除最右邊 50 根與前面的 5 根隔離。下表的起點包含、終點不含。

| W01 | 台北時間 | 程式在做什麼 |
| --- | --- | --- |
| 樣本內 IS | 08:45–10:45 | 120 根上評分 32 組。P007 最高分 5,760，淨額 ＋6,330 |
| 隔離 gap | 10:45–10:50 | 當輪不交易、不訓練、不用來暖機 |
| 第一段樣本外 OOS | 10:50–11:20 | 30 根上只評估預定路徑。P007 淨額 −300、回撤 590 |
| 最終保留 | 12:55–13:45 | `fit` 只記錄範圍、檢查資料與計算指紋，未用價格評分或選參 |

**看第一輪就能完成一次樣本內外測試。** 打開 `grid.csv` 搜尋 `W01,P007`，到 `folds.csv` 找 `W01` 的 `rolling` 列。用同一組參數對照這兩行。兩段長度不同，請同時看筆數、每筆淨額與回撤。此處 18 筆平均約 ＋351.67 元，下一段 5 筆平均 −60 元。筆數少，先記下「優勢未重現」。

```python
from study.design import DEMO, synthetic
from study.research import fit

report, _ = fit("SIM.01", synthetic(), DEMO)
first = report["folds"][0]
inside = first["pick"]["winner"]
outside = first["test"]["rolling"]
print(inside["candidate"], inside["net"], outside["net"], outside["max_drawdown"])
```

應印出 `P007 6330 -300 590`。可比照上課的方式另存 `first_fold.py` 執行。動手看[搜尋函式](../study/research.py)的參數，找出 `search` 只拿到 `groups[a:b]` 的位置。若策略自行讀取完整 CSV、用全資料計算分位數、或把未來報酬當特徵，切窗也無法消除洩漏。

[上一課　搜尋策略與風控參數](optimize.md)　·　[下一課　Walk Forward 滾動驗證](walk.md)
