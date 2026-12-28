# 23　比較風控前後的績效

[打開合成風控比較報告](https://billiswen-png.github.io/sor-mdc-guide/risk-example.html)。風控版比原策略少虧 560 元，最大回撤金額減少 570 元。這次變好，是因為停損有效，還是因為後面大部分時間都沒有部位？

## 1. 從同一份資料開始

在教材根目錄執行。以下指令都不連線。第一行產生完整比較結果，第二行用合成案例驗證包括即時回呼在內的流程。

### Windows PowerShell

```powershell
py -3.13 -m paper demo --compare
py -3.13 -m unittest discover -s tests -p test_risk.py
explorer.exe "$HOME\MDC-Classroom\paper-reports"
```

### Mac 終端機

```bash
python3 -m paper demo --compare
python3 -m unittest discover -s tests -p test_risk.py
open "$HOME/MDC-Classroom/paper-reports"
```

先進入名稱以 `backtest-compare` 結尾的最新資料夾。先比同一種模式，再看 `replay-compare`。比較即時行情時，兩份帳本共用[一條訂閱](daily.md)，毋須分兩次登入。

| 檔案 | 怎麼核對 |
| --- | --- |
| `comparison.html` | 兩版淨額、回撤差異、共同收盤權益曲線與最近 20 次保護性出場、鎖定 |
| `comparison.csv` | 每一列依序為指標、原策略、風控版、差額 |
| `comparison.json` | `baseline`、`managed`、`delta`、`exits` 和完整設定 |
| `baseline/report.html` | 原策略固定一口，用策略訊號離場 |
| `managed/report.html` | 風控版每筆口數、原因與費稅，另列同棒雙觸、預算不足和鎖定次數 |
| `managed/events.csv` | 逐次查看口數預算、保護線、出場參考價、日損與拒絕進場的原因 |
| 兩個目錄下的 `fills.csv`、`trades.csv`、`equity.csv`、`signals.csv` | 依[第 19 課](performance.md)逐筆驗算。`target` 為方向，實際口數看 `contracts` 和有正負號的 `position` |

## 2. 核對前後數字

以下使用第 20 課的合成 60 根一分 K，2／5 均線，起始 100 萬元，每口每邊 20 元、滑一跳、零稅。風控組為停損 4 點、停利 4 點、移動 5 點、每筆 0.07%、上限 3 口、假設保證金 10 萬元、日損門檻 1,500 元。

| 回測指標 | 原策略 | 風控版 | 風控版減原策略 |
| --- | ---: | ---: | ---: |
| 淨損益，含浮動 | −1,880 | −1,320 | ＋560 |
| 最大回撤金額 | 2,110 | 1,540 | −570 |
| 已平倉筆數 | 9 | 4 | −5 |
| 最大持有口數 | 1 | 2 | ＋1 |
| 累計單邊口數 | 19 | 16 | −3 |
| 手續費 | 380 | 320 | −60 |
| 期末部位 | −1 | 0 | ＋1 |

原策略結束時有 1 口空單，風控版已空手。前者含未平倉浮動損益，沒有預扣未來出場成本。先核對 `position`、`pending` 和 `waiting`，不要只比較已平倉淨額。

圖中兩條線共用同一個縱軸，各取相同分鐘的收盤權益。表中的最大回撤則從每個估值點計算，包括部位調整後的估值，連線時也計入有持倉的有效價格變化。看不到的分鐘內價格仍可能造成更大回撤。報酬率或勝率的差額用百分點表示。未平倉、無獲利或無虧損時，依各指標分母判定能否計算，無分母顯示「—」。

## 3. 拆開四筆交易

打開回測的 `managed/trades.csv`。每次兩口，費用每筆來回 2 × 2 × 20 ＝ 80 元。價差已反映滑價。

| 進出時間 | 方向與成交價 | 原因 | 淨額 |
| --- | --- | --- | ---: |
| 09:05 → 09:05 | 多，106 → 109 | `TAKE_PROFIT` | ＋220 |
| 09:07 → 09:07 | 多，110 → 105 | `STOP_LOSS` | −580 |
| 09:09 → 09:13 | 多，110 → 107 | `TRAIL` | −380 |
| 09:15 → 09:16 | 空，108 → 113 | `STOP_LOSS` | −580 |

合計 −1,320 元。第三筆雖然由移動停損離場，仍然虧損。移動線只縮小回吐空間，未必高於多單的成本價。

接著看 `managed/events.csv`。`SIZE` 是決定口數，`RATCHET` 是移動防守線，`BOTH` 是同棒雙觸，`NO_SIZE` 是本次算出零口，`LOCK` 是日損鎖定，`DAILY_LOSS` 是依日損線模擬出場。`WAIT_` 開頭表示已看見越線但仍待有效更新，不能算成已成交。預設回測從 09:18 起有 42 次 `NO_SIZE`。

## 4. 用程式重算差額

可直接另存為教材根目錄的 `practice.py`，Windows 執行 `py -3.13 practice.py`，Mac 執行 `python3 practice.py`。

```python
from paper.compare import results
from paper.data import example
from paper.engine import Model, Portfolio
from paper.risk import Managed, demo_rules
from paper.stream import simulate

rows, model = example(), Model()
a = simulate(Portfolio(model, "SIM.01", "backtest"), rows)
b = simulate(Managed(model, "SIM.01", "backtest", demo_rules()), rows)
r = results(a, b)
assert sum(t["net"] for t in b.trades) == -1320
print(r["delta"]["net"], r["delta"]["max_drawdown"])
```

應看到 `560 -570`。離線事件重播使用相同參數時，原策略淨額 −1,930 元、風控版 −1,330 元。重播只有人工安排的更新，不能用完整高低價補出成交。觀察兩種時序如何影響結果。

## 5. 回答開頭的問題

單看完整設定，無法判斷是哪個條件改善了結果。回到[第 20 課](stops.md)，固定一口只加三條出場規則，結果為 −4,370 元。[第 21 課](sizing.md)放寬口數後是 −8,740 元。最後才加日內預算，風控版在前四筆後就無法再建立部位。案例中曝險時間縮短，無法推論單加停損會改善績效。

**驗收練習。** 先寫下想驗證的一條規則。拿同一合約、同一時段、同一成本和固定一口跑對照，然後只改一個參數。最後固定設定，在未參與調參的另一個連續時段重跑。保留不利結果、零成交、雙觸和期末持倉。`WARMUP` 或 `PARTIAL` 只供查錯，不能用來排名。課堂只交合成資料，真實行情及報告留在本人授權的私人環境。

[上一課　單日虧損與即時模擬](daily.md)　·　[下一課　策略與風控參數搜尋](optimize.md)　·　[教師驗收](teaching.md)　·　[參考來源](sources.md)
