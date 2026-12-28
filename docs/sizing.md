# 21　從單筆可承擔損失決定口數

假設權益 100 萬元，每筆最多分配 0.07%，也就是 700 元。停損 4 點，每點 50 元，直接算 700 ÷ 200 可能以為可做 3 口。加上出場滑價和雙邊手續費後，3 口已超過預算。

本課用合成案例練習，不建議任何固定的資金比例。先讀[第 20 課](stops.md)的成交時序，再跟著[風控程式](../paper/risk.py)的 `Rules.size` 手算。概念可參考 [CME 的部位規模教材](https://www.cmegroup.com/education/courses/trade-and-risk-management/proper-position-size)。

## 1. 先算一口可能損失多少

以 SIM.01 一口多單為例。行情參考價 105，進場滑價 1 點，買進成交價為 106。停損設在成交價下方 4 點的 102，若恰在 102 觸發，賣出再滑 1 點，成交價為 101。

| 項目 | 算式 | 結果 |
| --- | --- | ---: |
| 單口停損價差 | (106 − 101) × 50 | 250 元 |
| 雙邊手續費 | 20 × 2 | 40 元 |
| 示範交易稅 | 合成商品稅率為零 | 0 元 |
| 一口估計風險 | 價差加手續費和稅 | 290 元 |
| 每筆預算 | 1,000,000 × 0.07 ÷ 100 | 700 元 |
| 口數 | 700 ÷ 290，捨去小數 | 2 口 |

停損從實際模擬進價算起，進場滑價已經反映在 106，不要再多減一次。空單按相反方向計算。TX 和 MTX 另按兩個模擬成交價估稅，請先核對[第 17 課](backtest.md)的商品、費率及滑價。跳空、延遲、流動性不足都可能讓實際損失超過估計。

## 2. 口數試算

這裡固定每點 50 元、每口每邊手續費 20 元、單邊滑價 1 點、零稅。只用虛構數值。可在[線上手冊](https://billiswen-png.github.io/sor-mdc-guide/sizing.html)或離線 `handbook/sizing.html` 操作，不送出表單。

<!-- sizing-practice -->

1. 預設 700 元可分配 2 口，估計風險合計 580 元。把口數上限改成 1，結果應為 1 口。
2. 還原範例，把每口預留保證金改為 600,000 元。即使預算可容納 2 口，資金也只能容納 1 口。
3. 還原後，把日內剩餘預算改成 180 元。結果必須是 **0 口**。不足一口就跳過。

每次要建立新部位，先取「目前權益 × 每筆風險比例」與「本時段剩餘虧損空間」中較小的值，再除以單口估計風險。結果還要受口數上限、可用權益能負擔的保證金口數約束。每個步驟都向下取整。當日已有獲利會增加到達日損門檻前的距離。

## 3. 用 Python 驗算

將下面一段另存為 `practice.py`，放在教材根目錄。執行方式與上一課相同。輸出依序為口數、單口估計風險和本次可用預算。

```python
from decimal import Decimal
from paper.engine import Model
from paper.risk import Rules

rules = Rules(stop_loss=4, risk_pct=Decimal("0.07"), max_contracts=3,
              margin=100000, daily_loss=1500)
model = Model()
rules.validate(model)
print(rules.size(model, 1_000_000, 1, 105, 0))
print(rules.size(model, 998_680, 1, 112, -1320))
```

會得到 `(2, 290, 700)` 與 `(0, 290, 180)`。第二次剩餘 180 元，低於一口所需的 290 元，`events.csv` 會留下 `NO_SIZE`。

## 4. 把規則接入現有策略

先只加入口數控管，再加入日損門檻。兩次都保留原策略作比較。這兩行不用連線。

### Windows PowerShell

```powershell
py -3.13 -m paper demo --compare --stop-loss 4 --take-profit 4 --trailing-stop 5 --risk-pct 0.07 --max-contracts 3 --margin 100000
py -3.13 -m paper demo --compare --stop-loss 4 --take-profit 4 --trailing-stop 5 --risk-pct 0.07 --max-contracts 3 --margin 100000 --daily-loss 1500
```

### Mac 終端機

```bash
python3 -m paper demo --compare --stop-loss 4 --take-profit 4 --trailing-stop 5 --risk-pct 0.07 --max-contracts 3 --margin 100000
python3 -m paper demo --compare --stop-loss 4 --take-profit 4 --trailing-stop 5 --risk-pct 0.07 --max-contracts 3 --margin 100000 --daily-loss 1500
```

第一輪回測最大持倉 2 口，淨額 −8,740 元。上一課相同出場規則固定 1 口，淨額 −4,370 元。這段資料中口數翻倍，也放大了虧損。第二輪再加 1,500 元日損門檻，淨額變成 −1,320 元。請用下一課核對為什麼沒有剛好虧到 1,500 元。

## 5. 換商品前先核對單位

- `--risk-pct 0.07` 表示 **0.07%**，須搭配固定停損。`--max-contracts` 預設一口，放寬到多口須同時給風險百分比。兩口同方向持倉遇到相同訊號不加碼。反手時先全平，結算費稅後重算口數。
- `--margin` 是每口自行預留的新臺幣金額，未給就不套用保證金口數限制。它只用來限制新倉，沒有從損益中扣除。教材沒有維持保證金、追繳、強制平倉或跨商品抵減機制。例子的 100,000 元只用於合成商品。
- 使用個人下載資料時請依[期交所保證金表](https://www.taifex.com.tw/cht/5/indexMarging)、資料期間和期貨商約定確認金額。做跨期研究時，應分段使用當時適用的假設。
- 不指定固定停損時，模型無法估計價差停損風險，口數最多一口。只檢查當下雙邊交易成本與已設定的限制，不能把這項試算當作最大可能損失。

[上一課　停損、停利與移動停損](stops.md)　·　[下一課　單日虧損與即時模擬](daily.md)
