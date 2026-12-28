# 19　核對績效報告，讓每一元都能追溯

[開啟合成績效報告](https://billiswen-png.github.io/sor-mdc-guide/example.html)。先看狀態和期末部位，再看淨額。你會看到 9 筆已平倉和 19 次模擬成交。多出來的一次是什麼？

## 1. 找到本次輸出

在教材根目錄執行下列兩行，或直接打開先前終端機列出的本機路徑。`--out` 可換成私人、不同步的報告根目錄。請勿把輸出放進公開專案。

### Windows PowerShell

```powershell
py -3.13 -m paper demo
explorer.exe "$HOME\MDC-Classroom\paper-reports"
```

### Mac 終端機

```bash
python3 -m paper demo
open "$HOME/MDC-Classroom/paper-reports"
```

找剛產生、名稱結尾為 `backtest` 的資料夾。兩份報告都是合成案例，以下數字取自 **2／5 均線、可做多空、每邊 20 元及一跳滑價、稅率為零** 的歷史回測。每次執行各自記帳。

| 檔案 | 用途 | 先核對哪裡 |
| --- | --- | --- |
| `report.html` | 自含式報告，可離線打開、列印 | 模式、商品、樣本範圍和底部假設 |
| `summary.json` | 程式可讀的統計、參數和狀態 | `status`、`bars`、`position`、`pending` |
| `signals.csv` | 暖機後每次有目標的收盤判斷 | `bar` 對到 `eligible`，兩者應差一分鐘 |
| `fills.csv` | 單邊成交與費稅 | `signal` 對回訊號，檢查 `reference` 與 `price` |
| `trades.csv` | 完成平倉的配對交易 | 依 `entry`、`exit` 對照進出場，按 `net` 統計 |
| `equity.csv` | 每次部位調整後與每根收盤的估值 | `minute`、`event`、`equity`、`drawdown` |

## 2. 先確認報告能回答什麼

- **COMPLETE**　離線已跑完選定資料。尾棒排除數為 `excluded`。合成案例使用 60 根，另排除 1 根，前四根用來建立均線。
- **OBSERVED**　即時模式有策略判斷且正常結束。只說明實際觀察區間，無法證實行情完整。`warmup` 記錄啟動時另外讀了幾根舊棒。
- **WARMUP**　收盤判斷還不夠。不要把零損益解讀成策略沒有風險。
- **PARTIAL**　資料不完整、衝突或工作中斷。只用於查錯，不能拿來排名。

`signals.csv` 的 `HOLD` 表示目標已達，`FILLED` 表示下一分鐘已完成本機模擬，`EXPIRED` 是有效分鐘內沒有可成交更新，`PENDING` 是觀察結束仍未執行。沒有成交也要保留報告。這些欄位只記錄教學模型的決定。

## 3. 從成交對到權益

1. 先把 `trades.csv` 的 9 筆 `net` 相加，得到已平倉淨額 **−1,710 元**。9 筆各有進出兩次，共 18 次。
2. `fills.csv` 有 19 列。最後還有 1 口空單，已付進場費 20 元。最後估值時的未平倉價差是 −150 元。它沒有平倉列。
3. 把 −1,710、−20 和 −150 相加，得到 **−1,880 元**。初始 1,000,000 元，期末權益 **998,120 元**。尚未發生的出場費、稅、滑價都沒有預扣。
4. 另一條驗算路徑用 `gross + floating − fees − taxes`，即 −1,350 − 150 − 380 − 0。`slippage_cost` 的 950 元已反映在成交價內。它是分析欄位，不能再扣。

以下程式可存為 `practice.py`，在教材根目錄用 `py -3.13 practice.py` 或 `python3 practice.py` 執行。它直接重建合成案例，無需登入或讀取私人檔案。

```python
from paper.data import example
from paper.engine import Model, Portfolio
from paper.stream import simulate

p = simulate(Portfolio(Model(), "SIM.01", "backtest"), example())
s = p.summary()
assert s["gross"] + s["floating"] - s["fees"] - s["taxes"] == s["net"]
assert sum(t["net"] for t in p.trades) == s["realized_net"]
assert s["capital"] + s["net"] == p.equity[-1]["equity"]
print(s["net"], s["equity"], max(e["drawdown"] for e in p.equity))
```

應印出 `-1880 998120 2110`。

## 4. 看懂圖上的兩條線

上圖按事件順序畫出權益。下圖顯示同一時刻距先前最高權益有多遠。兩圖縱軸刻度各自縮放。進場與收盤可能發生在同一分鐘。即時模擬持倉時，量增加且價格改變也會更新估值。反手兩腿完成後合併估值一次。

| 指標 | 如何重算 | 這份報告 |
| --- | --- | ---: |
| 區間報酬率 | 含浮動的淨額 ÷ 初始本金 × 100% | −0.188% |
| 最大回撤金額 | 以初始本金作第一個峰值，每次更新前高，取「前高減當下權益」的最大值 | 2,110 元 |
| 最大回撤百分比 | 每次回撤金額除以當時前高，取最大比例 | 0.211% |
| 勝率 | 淨額大於零的已平倉筆數 ÷ 全部已平倉筆數 | 1／9，約 11.11% |
| 獲利因子 | 獲利交易的淨利總和 ÷ 虧損交易的淨損絕對值總和 | 約 0.0058 |

沒有平倉時勝率無法計算，沒有虧損交易時獲利因子無法計算。畫面用「—」，JSON 用 `null`。回撤只涵蓋估值點，分鐘內極端波動可能被漏掉。沒有年化、逐筆委託簿、排隊、保證金追繳、漲跌停、強制平倉或換月模型。

## 5. 自己寫一份可驗收的結論

> 我在合成的 60 分鐘內比較同一策略。回測以次分開盤成交，淨額 −1,880 元。改用離線更新事件後是 −1,930 元。第一筆從賺 10 元改成虧 90 元。兩次期末都有一口空單，無法由此推論實際成交或未來收益。

課堂作業只使用合成資料。附上策略版本、期間、成本和一筆人工對帳。做自己授權的研究時，請在私人目錄保存程式版本、輸入檔和參數，改策略就另存結果。不要分享調整前後的實際行情、交易明細或個人報告。

[上一課　即時模擬](paper.md)　·　[下一課　停損與停利](stops.md)　·　[教學與驗收](teaching.md)　·　[模型及來源](sources.md)
