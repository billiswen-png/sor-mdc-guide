# 21　用每口估計損失限制持倉

從[停損與停利回測](stops.md)取一筆模擬進場。核對商品點值、滑價和帳戶適用費率。保證金依研究時點與帳戶適用標準填寫，請查[官方來源](sources.md)。本課只支援新臺幣計價的 TX 與 MTX 模型。

## 1. 先算每口風險

1. 在不利滑價後的模擬進場價設定固定停損線，推算停損出場另承受一次不利滑價後的價格。
2. 每口估計損失為兩價差的絕對值乘點值，再加雙邊手續費與兩次估稅。不要把進場滑價重複扣兩次。
3. 單筆可用金額取非負權益乘 `risk-pct / 100` 後捨去不足一元。若設定日限額，再與日內剩餘預算取較小值。已有損失會降低可用預算。
4. 分別取預算可承擔口數、權益可負擔保證金口數與設定上限，全部向下取整後取最小值。零口就略過。多口設定需要固定停損和風險百分比。

可輸入自行算出的每口估計損失。試算只在瀏覽器本機處理，請勿輸入帳號。未限制日損時，可將剩餘預算填為本次單筆預算。

<!-- sizing-practice -->

## 2. 對照 Python 實作

研究條件使用 0.2% 每筆風險和最多兩口。請依研究計畫調整，不要將教材參數當成個人風險承受度。

### Windows PowerShell

```powershell
$py = ".\.venv\Scripts\python.exe"
$DATA = "$HOME\MDC-Classroom\txf-study"
$CAP = Read-Host "研究本金（整數元）"
$FEE = Read-Host "與券商約定的單邊每口手續費（整數元）"
$TAX = Read-Host "適用稅率（小數）"
$SLIP = Read-Host "單邊滑價假設（整數跳）"
$MARGIN = Read-Host "每口預留保證金（整數元）"
& $py -m paper backtest --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --compare --stop-loss 8 --risk-pct 0.2 --max-contracts 2 --margin "$MARGIN"
```

### Mac 終端機

```bash
DATA="$HOME/MDC-Classroom/txf-study"
printf '研究本金（整數元） ' && read -r CAP
printf '與券商約定的單邊每口手續費（整數元） ' && read -r FEE
printf '適用稅率（小數） ' && read -r TAX
printf '單邊滑價假設（整數跳） ' && read -r SLIP
printf '每口預留保證金（整數元） ' && read -r MARGIN
python3 -m paper backtest --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --compare --stop-loss 8 --risk-pct 0.2 --max-contracts 2 --margin "$MARGIN"
```

開啟 `managed/summary.json` 和 `managed/fills.csv`，查拒絕次數與實際模擬口數。若總是零口，先確認點值、參數單位與保證金。不得為取得成交而假造資金。`--margin` 是研究限制，沒有連到券商即時保證金或追繳系統。

[口數計算](../paper/risk.py)　·　[下一課單日最大虧損](daily.md)
