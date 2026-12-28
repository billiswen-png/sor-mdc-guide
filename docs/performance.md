# 19　從訊號追到權益，核對每筆模擬成交

先執行[本機回測](backtest.md)或[即時模擬](paper.md)。終端機會顯示這次產生的私人報告路徑。請直接開啟 `report.html`。報表只在現有行情上計算策略結果，不能用來證明券商已成交。

## 1. 看清資料範圍和狀態

| 檔案 | 先核對哪裡 |
| --- | --- |
| `summary.json` | 模式、合約、參數、status、bars、position、pending |
| `signals.csv` | 決策 bar、可成交 eligible、目標與結果 |
| `fills.csv` | 每一邊的 signal、event、reference、price、contracts、fee、tax |
| `trades.csv` | 已平倉配對的 entry、exit、gross、fees、tax、net |
| `equity.csv` | 每次標記的 minute、mark、position、floating、equity、drawdown |

先確認報告不是意外中斷的 `PARTIAL`。檢查是否有持倉、待處理訊號和資料缺口。遇到零筆交易，保留結果並檢查暖機和訊號，不要把未定義的勝率當成零。

## 2. 逐筆重算

從實際產出的資料挑一筆有進出場的交易。依時間與方向找出兩側 `fills`。反手會拆成平倉和進場，應同時看簽名方向與口數。檢查滑價是否往不利方向、費稅是否逐側扣除，再把計算結果與 `trades.net` 比較。

- 已平倉淨額是配對交易的淨值加總。期末仍持倉時，權益還有浮動損益及已收取的進場費稅。
- 每一估值點的權益為初始本金加已實現毛損益、加浮動損益、扣累計手續費與稅。滑價已反映在模擬成交價。
- 依時間維護歷史權益高點，以高點減當前權益得到回撤，取其中最大值。已觀察到的價格路徑有限，不能保證捕捉所有盤中低點。
- 比較兩次執行前先固定合約、時段、暖機和成本。把差異分為訊號、成交時點與未平倉影響。正式已實現損益使用[第 11C 課](reconcile.md)另行核對。

[報告程式](../paper/report.py)　·　[下一課加入保護線](stops.md)
