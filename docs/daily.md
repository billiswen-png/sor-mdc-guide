# 22　設定單日最大虧損，接上即時模擬

先用合成資料製造兩種情境。第一種是日損觸線後停止新增部位，第二種是還沒觸線，但剩餘預算已經買不起下一口的風險。接著用同一套程式接入第 12 課的行情。

## 1. 用 1,000 元測試日損門檻

這裡的 1,000 **元**是刻意設計的測試金額。教材另有每天最多 1,000 **次**主動查詢的限制，兩者分開計算。

### Windows PowerShell

```powershell
py -3.13 -m paper demo --compare --daily-loss 1000
py -3.13 -m paper demo --compare
```

### Mac 終端機

```bash
python3 -m paper demo --compare --daily-loss 1000
python3 -m paper demo --compare
```

第一輪只打開日損限制。進入 `backtest-compare/managed`，在 `events.csv` 找到 09:37 的 `LOCK`。此時空單仍在，當日損益已是 −1,020 元。整點價格無法剛好停在 −1,000 元。這次模擬買回再付一跳 50 元和手續費 20 元，`DAILY_LOSS` 這一列變成 **−1,090 元**。後面的訊號不能再建倉。

第二輪套用完整合成設定。回測虧損 1,320 元，離 1,500 元尚有 180 元，但估計一口需 290 元，從 09:18 開始出現 `NO_SIZE`。這次沒有 `LOCK`。若只看有沒有觸發日損鎖定，就會漏看事前控管的效果。

## 2. 先查損益再決定能否進場

1. 本課用「當下權益 − 時段起始權益」計算單日損益。權益包含已實現價差、未平倉浮動、已付手續費和稅。滑價已反映在模擬成交價。日內獲利可抵銷後來的虧損，與從前高計算的最大回撤不同。
2. 持倉期間把日損門檻換算成最先使權益觸線的整數價位。多條防守線同時存在，採較早可能觸發的價位。同價優先記日損。跳空可能直接超過該價。
3. 平倉後再核對一次。即使原本要反手，若平倉費稅使損益觸線，剩下的新倉不會執行。鎖定後即使行情反彈，也不會在同一時段自動恢復進場。
4. 若收盤才發現越線，等待後續合格行情模擬平倉。`waiting` 或 `position` 非空時，不要假設已經出場。中斷可能使風控無法執行。

把這段存成 `practice.py`。在教材根目錄用 `py -3.13 practice.py` 或 `python3 practice.py` 重算第一輪。

```python
from paper.data import example
from paper.engine import Model
from paper.risk import Managed, Rules
from paper.stream import simulate

p = Managed(Model(), "SIM.01", "backtest", Rules(daily_loss=1000))
simulate(p, example())
s = p.summary()
print(s["locked"], s["net"], s["position"])
```

應看到 `True -1090 0`。這是模擬停損的觸發規則，跳空、價格跳動、交易費稅與接收延遲都可能導致虧損超出門檻。

## 3. 先用已下載的 TXF 回測與重播

先按[第 12 課](history.md)完成授權、環境和單一月份的 `history`。以下假設資料放在 `txf-study`，有連續、無缺口的已收盤一分 K。若有多段，請依[第 17 課](backtest.md)加上 `--from` 與 `--to` 選定同一段。以下全是本機讀檔，不另扣查詢次數。

本節用 TX 每點 200 元，假設本金 100 萬元、停損 10 點、停利 20 點、移動 12 點、每筆 0.5%、最多兩口、日損 8,000 元。這些是練習設定。**每口原始保證金請自行核對後輸入整數元**，不含逗號。手續費預設每口每邊 20 元，滑價一跳，估稅率 0.00002。請依個人條件一併調整。

### Windows PowerShell

```powershell
$py = ".\.venv\Scripts\python.exe"
$data = "$HOME\MDC-Classroom\txf-study"
$margin = Read-Host "每口保證金假設（整數元）"
$rules = @("--compare","--product","TX","--stop-loss","10","--take-profit","20","--trailing-stop","12","--risk-pct","0.5","--max-contracts","2","--margin",$margin,"--daily-loss","8000")
& $py -m paper backtest --data $data @rules
& $py -m paper replay --data "$data\bars-1m.csv" @rules
```

### Mac 終端機

```bash
source .venv/bin/activate
DATA="$HOME/MDC-Classroom/txf-study"
printf '每口保證金假設（整數元） > ' && read -r MARGIN
RULES=(--compare --product TX --stop-loss 10 --take-profit 20 --trailing-stop 12 --risk-pct 0.5 --max-contracts 2 --margin "$MARGIN" --daily-loss 8000)
python3 -m paper backtest --data "$DATA" "${RULES[@]}"
python3 -m paper replay --data "$DATA/bars-1m.csv" "${RULES[@]}"
```

Windows 的 `@rules` 和 Mac 的 `"${RULES[@]}"` 會展開同一組參數。請保留同一個終端機視窗。Mac 這組指令可用 zsh 或 bash 執行。若只想跑風控版，從參數清單移除 `--compare` 即可。

## 4. 即時行情只訂閱一次

已有即時歷史權限、合約仍有效，並完成[第 18 課](paper.md)試載後才做此步。先停止其他寫入同一資料夾的程式。以下只使用 MDC，同一個回呼會分送給原策略和風控版。不要同時啟動 `bars follow`。先做用量查核，確認剩餘至少 3 次，其他軟體和裝置已使用的查詢請依[用量說明](usage.md)補計。

### Windows PowerShell

```powershell
$sdk = "$HOME\Downloads\PySor.zip"
& $py -m bars probe --sdk $sdk
& $py -m live.usage
& $py -m paper live --data $data --sdk $sdk --seconds 300 @rules
```

### Mac 終端機

先啟動本機 Docker。使用 Colima 時把 `CTX` 換成本機 context 名稱。保留前段定義的 `DATA` 和 `RULES`。

```bash
CTX=desktop-linux
MDC="$HOME/sor-mdc-sdk/MDC.zip"
python3 -m bars probe --mdc-sdk "$MDC" --context "$CTX"
python3 -m live.usage
python3 -m paper live --data "$DATA" --mdc-sdk "$MDC" --context "$CTX" --seconds 300 "${RULES[@]}"
```

只在私人終端機提示內輸入連線資料。首次收到即時收盤時，用先前已確認的收盤棒暖機。入場要等次分、不同批次且累計量增加的更新。持倉後，每次有效更新都可檢查已生效的保護線，即使策略沒有新訊號。看清楚終端機的「原策略」與「風控版」標示。風控版達到日損門檻時，原策略仍繼續作為對照。兩邊都不送單。

## 5. 換日、重開程式與停止接收

| 紀錄 | 時段及範圍 | 重開之後 |
| --- | --- | --- |
| 離線 `demo / backtest / replay` | 每次實驗各自計算，台北 15:00 分段 | 從設定本金與空手開始，方便重現 |
| 有 `--daily-loss` 的 `paper live` 風控版 | 同機同系統使用者共用台北 15:00 到次日 15:00，不分資料夾和合約 | 仍從空手開始，帶入本時段先前模擬淨額及鎖定狀態，影響日損空間 |
| 每日主動查詢計數 | 台北 00:00 換日 | 所有新版教材共用，啟動一次比較仍只預留 3 次 |

- [本機日損表](../paper/daily.py)位於 `~/.sor-mdc-guide/paper-risk.sqlite3`，只保存時段起始日期、合計損益、鎖定及執行狀態。前段損益只影響日損預算。比較報告兩版的起始本金和當次績效都獨立重算。前一段若仍有持倉，使用停止時最後有效估值，沒有把持倉延續或補造平倉。
- 同時段若已鎖定、其他風控模擬仍在執行，或上次程式異常消失導致狀態無法核對，會在登入前停止。遇到中斷先確認 `PARTIAL` 和本機狀態，改做離線練習。不要刪檔重設。即時日損模式若跨過 15:00，遇到新時段資料會停止，請分段核對。
- 時段標籤用起始日。例如 1 月 5 日上午的紀錄會顯示 1 月 4 日。這個固定分界方便夜盤跨午夜練習。它未實作交易所的假日與營業日曆，週末、例假日和實際結算歸屬須另核對[期交所說明](https://www.taifex.com.tw/cht/4/aHIntroduction)。本課仍限定連續分鐘，不跨休市缺口自動接棒。
- 未開啟日損選項的舊課程、其他電腦、其他軟體和真實帳戶均不受這份本機日損表控制。日損鎖定不代表真實帳戶已平倉或已受保護。

[上一課　資金管理](sizing.md)　·　[下一課　核對比較報告](compare.md)
