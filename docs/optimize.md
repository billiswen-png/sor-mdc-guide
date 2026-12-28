# 24　策略與風控參數搜尋

**如果兩組設定在訓練資料只差 10 分，該相信第一名嗎？** 這一課從均線長度開始，再加停損、停利與移動停損。先用 300 根合成一分 K 學會流程，再換成你已下載的 MDC 檔案。

[下載教材與完整 Python](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)　·　[看合成比較報告](https://billiswen-png.github.io/sor-mdc-guide/study-example.html)　·　[查看程式入口](../study/__main__.py)

> `study` 四個指令只讀取本機資料，電文 **0 次**，不登入、不訂閱、不送單。全課每日查詢合計仍以 [1,000 次](usage.md)為上限。正式行情、報告與私有參數都留在授權的私人目錄。

## 1. 先跑得出來

完整解壓縮，在看得到 `study`、`bars`、`paper` 的同一層開終端機。需要 Python 3.11 以上，僅用標準函式庫。做本章不必載入券商套件，也不必啟動容器。下方每一行分開執行。

### Windows PowerShell

```powershell
py -3.13 --version
py -3.13 -m study demo
explorer.exe "$HOME\MDC-Classroom\studies"
```

### Mac 終端機

```bash
python3 --version
python3 -m study demo
open "$HOME/MDC-Classroom/studies"
```

`demo` 會用固定的 `SIM.01` 合成資料一次跑完所有步驟。打開終端機列出的 `final/report.html`，應看到 **32 組候選、4 輪、160 次訓練**。第一輪選 P007，最終預選 P013。先找出哪一輪在訓練時賺錢，換到下一段就虧錢。這份公開練習已揭示答案，私人研究會把最後一步拆開。

## 2. 先寫下實驗規則，再列候選

沿用[第 16 課](strategy.md)的均線策略。每次收盤比較快、慢均線，快線較高做多、較低做空、相等空手，訊號最早在下一分鐘開盤模擬。設定檔保留多空方向、本金與交易成本。先把這張表填好，才看成績。

| 這次固定的條件 | 合成練習值 | 研究時要回答的問題 |
| --- | --- | --- |
| 交易假設 | 單口、100 萬元、每口單邊 20 元、滑價 1 跳、合成稅率 0 | 若換成自己的費用，排名還合理嗎？ |
| 決策規則 | 只看訓練窗的淨額減最大回撤，至少 2 筆自然平倉 | 一筆好運會不會決定排名？ |
| 時間 | 訓練 120、隔離 5、測試 30、最終保留 50 根 | 每次真的有足夠交易可比較嗎？ |
| 預先指定的對照 | 原策略、固定首輪、每輪重選 | 重新選參值得增加複雜度嗎？ |

**第一階段只變動策略。** 快線 2、4 乘上慢線 6、10，共 4 組。**第二階段加入風控。** 固定停損 4、8 點，停利 6、12 點，移動停損關閉或 5 點。共 4 × 2 × 2 × 2 ＝ 32 組。下列 `plan` 只驗證參數、資料和切窗。`fit` 才做訓練與滾動評估，先保留最終段。兩次 `fit` 都會建立自己的時間戳目錄。

### Windows PowerShell

```powershell
py -3.13 -m study plan
py -3.13 -m study fit
$grid = @("--fast","2,4","--slow","6,10","--stop-loss","4,8","--take-profit","6,12","--trailing-stop","off,5")
py -3.13 -m study plan @grid
py -3.13 -m study fit @grid
```

### Mac 終端機

```bash
python3 -m study plan
python3 -m study fit
GRID=(--fast 2,4 --slow 6,10 --stop-loss 4,8 --take-profit 6,12 --trailing-stop off,5)
python3 -m study plan "${GRID[@]}"
python3 -m study fit "${GRID[@]}"
```

沒有 `--data` 時使用內建合成棒。先看兩個 `report.html` 的「逐輪重選」。只調均線，四輪合計 **−2,990 元**。加入風控搜尋，同樣四輪 **−4,130 元**。兩次試驗改變了候選範圍，無法單獨歸因給某條保護線。若只想測停損，固定 `--fast 2 --slow 6 --stop-loss off,4,8`，其他風控留在預設的 `off`。

## 3. 讀懂排名和風控單位

1. `parameters.csv` 每列一組。整數清單使用半形逗號，程式去重、排序，只保留快線小於慢線的配對。慢線最多 60 根，每次最多 512 組。本機運算次數與電文次數分開計算。
2. `grid.csv` 每輪列出全部候選。`natural` 包括策略和風控出場，排除為結束窗口而強制平倉的 `forced`。不足 `--min-trades` 時 `eligible=False`、名次留白。訓練門檻 2 筆只供練習。沒有合格者的當輪使用 `CASH`，不回頭放寬標準。
3. 預設 `--objective net-dd`。P007 訓練淨額 6,330 減最大回撤 570，得 5,760 分。P023 雖賺 6,380，回撤 630，得 5,750 分。若事前訂的是 `--objective net` 就只看淨額。同分依序選回撤小、單邊成交口數少、代碼較前者。全為負分也照規則記錄第一名，沒有進場建議。
4. 加入 `--daily-loss off,1500` 可比較不設上限與 1,500 元門檻，共 64 組。日損、手續費和保證金以元計，三條保護線用點，滑價用跳。停損和移動距離必須大於單邊滑價。日損可能因跳空、滑價與費稅超過門檻。
5. 練習[部位管理](sizing.md)可在每組都設停損時，固定加上 `--risk-pct 0.07 --max-contracts 3 --margin 100000`。這是每筆模擬權益的 **0.07%**，保證金僅為假設。先固定口數看規則，再測資金配置。日損實驗建議使用[每日固定時段](walk.md)。

## 4. 用 Python 查一個參數編號

在教材根目錄把程式存成 `inspect_grid.py`，用 Windows 的 `py -3.13 inspect_grid.py` 或 Mac 的 `python3 inspect_grid.py` 執行。每次網格不同，請用該目錄的參數表對照編號。

```python
from study.design import DEMO, grid

base, trials = grid(DEMO)
p = trials[6].params()
print(len(trials), p["candidate"], p["fast"], p["slow"], p["stop_loss"], p["take_profit"])
```

應得到 `32 P007 2 6 8 12`。開啟第一輪的明細，找出只把快線從 2 改到 4 的相鄰組合。它和第一名的分差，是否足以說明快線 2 應該永遠勝出？

[上一課　風控前後比較](compare.md)　·　[下一課　用自己的 MDC 檔案切分樣本](split.md)
