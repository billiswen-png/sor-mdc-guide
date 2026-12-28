# 20　加上停損、停利與移動停損

一口多單在 100 點進場，停損設在 97，停利設在 104。這一分鐘最高 106、最低 94。哪條線先被碰到？

單看一分 K 不能知道先後。這堂課先處理這個問題，再用[第 16 課](strategy.md)的策略，逐步打開三條出場規則。全程只有本機模擬。這些規則不會傳給券商，程式關閉後也不會保護真實部位。

[下載教材與完整 Python 範例](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)　·　[先看風控前後比較報告](https://billiswen-png.github.io/sor-mdc-guide/risk-example.html)

## 1. 先跑完整合成案例

需要 Python 3.11 以上版本。解壓後在看得到 `paper`、`bars` 和 `live` 的資料夾開終端機。不需 pip、SDK 或帳號。舊版學員請用新版完整目錄，原行情留在個人資料夾。

### Windows PowerShell

```powershell
py -3.13 -m paper demo --compare
explorer.exe "$HOME\MDC-Classroom\paper-reports"
```

### Mac 終端機

```bash
python3 -m paper demo --compare
open "$HOME/MDC-Classroom/paper-reports"
```

開啟最新的 `backtest-compare` 和 `replay-compare` 資料夾，各看一份 `comparison.html`。前者用歷史開盤和高低價，後者重播人工安排的更新事件。每份都有原策略、風控版和逐筆記錄。先看回測，原策略為 −1,880 元，風控版為 −1,320 元。這是**合成教具**，結果不能推論真實獲利。

單獨執行 `demo --compare` 時才套用第 21 至 23 課的完整示範組。只要開始指定風控參數，就只啟用指定的規則。原本的 `paper demo` 和其他未加風控參數的指令保留第 16 至 19 課的行為。

## 2. 一次只加一條規則

以下每一行都重跑同一份合成資料。`--compare` 會同時保留原策略供核對。所有距離都是**指數點**。每邊滑價預設一跳，手續費 20 元，合成商品每點 50 元，稅率為零。

### Windows PowerShell

```powershell
py -3.13 -m paper demo --compare --stop-loss 4
py -3.13 -m paper demo --compare --stop-loss 4 --take-profit 4
py -3.13 -m paper demo --compare --stop-loss 4 --take-profit 4 --trailing-stop 5
```

### Mac 終端機

```bash
python3 -m paper demo --compare --stop-loss 4
python3 -m paper demo --compare --stop-loss 4 --take-profit 4
python3 -m paper demo --compare --stop-loss 4 --take-profit 4 --trailing-stop 5
```

| 這次風控版的條件 | 回測淨損益 | 最大回撤 | 已平倉 |
| --- | ---: | ---: | ---: |
| 原策略固定一口 | −1,880 | 2,110 | 9 筆 |
| 加 4 點停損 | −3,410 | 3,640 | 14 筆 |
| 再加 4 點停利 | −3,550 | 3,710 | 15 筆 |
| 再加 5 點移動停損 | −4,370 | 4,480 | 18 筆 |

為什麼愈加愈差？先比較 `managed/trades.csv` 的出場原因和 `managed/fills.csv` 的單邊成本。窄小的價格波動也可能使持倉提早結束，下一次訊號又重新進場。交易次數和費用會改變，必須看完整結果。

## 3. 設定多單和空單的保護線

固定距離從**已加計進場滑價的模擬成交價**量起。移動停損先用該成交價作為起點，只沿有利方向移動。[規則程式](../paper/risk.py)用 `levels` 計算，`advance` 更新有利價，`protect` 模擬整批平倉。

| 規則 | 多單 | 空單 |
| --- | --- | --- |
| 固定停損 | 進價 − 距離 | 進價 ＋ 距離 |
| 固定停利 | 進價 ＋ 距離 | 進價 − 距離 |
| 移動停損 | 進場以來有利最高價 − 距離 | 進場以來有利最低價 ＋ 距離 |
| 固定與移動停損同時存在 | 採較高的防守線 | 採較低的防守線 |

例如多單進價 110，固定停損 106，移動距離 5。起初移動線在 105，因此先用 106。市場有利價到 113 時移動線上調至 108，之後回到 111 也不會放寬。打開完整合成案例的 `managed/events.csv`，找 09:11 的 `RATCHET` 和 09:13 的 `TRAIL`，再核對出場滑價。

## 4. 先後順序會影響損益

1. **歷史開盤**　舊部位先檢查跳空，再處理上根收盤留下的策略目標。若多單停損 97、開盤 94，模擬參考價用 94，賣出再減一跳得 93。觸發價不保證成交價。
2. **歷史棒內**　開盤建倉後也可在同棒觸線。先用當時已生效的防守線和停利線檢查高低點。雙邊都碰到時採不利一側，記 `BOTH`。若未出場，再用有利高低點更新移動線，下一根才生效。
3. **離線重播與即時**　只看後續累計量增加的有效更新價。若保護線先前已生效，越線以當次觀察價加不利滑價模擬出場。不從該分鐘累計的高低點回推進場前的走勢。若直到收盤才發現越線，記 `WAIT_…`，等下一批合格更新。停機前沒收到就保留未平倉。
4. **同時有反手訊號**　保護性出場優先，撤銷原本待處理的訊號，當根收盤不立刻安排重新進場。下一根收盤才重新評估。固定停損及移動距離均須大於單邊滑價，避免進場就落在停損外。

即時模擬每批回呼最多調整一次部位。反手時平倉與新倉是同一次調整的兩腿。同批剩餘更新只更新量的基準，避免剛開倉就用同批回覆再次觸發保護線。

## 5. 用三根 K 線驗證雙觸

把這段存成教材根目錄的 `practice.py`。Windows 用 `py -3.13 practice.py`，Mac 用 `python3 practice.py`。這裡先將費用和滑價設為零，單獨觀察時序。

```python
from bars.demo import BEGIN
from bars.model import Bar
from paper.engine import Model
from paper.risk import Managed, Rules
from paper.stream import simulate

bars = [
    Bar(BEGIN, 99, 99, 99, 99, 1, "CLOSED"),
    Bar(BEGIN + 60, 100, 100, 100, 100, 1, "CLOSED"),
    Bar(BEGIN + 120, 100, 106, 94, 100, 8, "CLOSED"),
]
model = Model(fast=1, slow=2, fee=0, slippage=0)
p = Managed(model, "SIM.01", "backtest", Rules(stop_loss=3, take_profit=4))
simulate(p, bars)
trade = p.trades[0]
print(trade["reason"], trade["exit_price"], trade["net"], p.ambiguous)
```

預期 `STOP_LOSS 97 -150 1`。把第三根最低改為 99 再試，停損碰不到，停利就會生效。更多邊界案例在[風控測試](../tests/test_risk.py)。

[上一課　核對績效](performance.md)　·　[下一課　決定口數](sizing.md)
