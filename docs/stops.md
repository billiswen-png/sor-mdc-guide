# 20　在真實行情回測加入停損、停利與移動停損

本課從[第 17 課](backtest.md)延伸。使用同一份歷史行情與同一組成本。數字是可修改的策略研究參數，並非券商設定、建議值或帳戶實績。全程用本機檔案。

## 1. 一次只改一條規則

下方前兩個回測命令分別用固定停損、再加停利，最後加入移動停損。`--compare` 每次同時計算未加規則的原策略。資料有缺口時，三次都加上相同的連續時段。

### Windows PowerShell

```powershell
$py = ".\.venv\Scripts\python.exe"
$DATA = "$HOME\MDC-Classroom\txf-study"
$CAP = Read-Host "研究本金（整數元）"
$FEE = Read-Host "與券商約定的單邊每口手續費（整數元）"
$TAX = Read-Host "適用稅率（小數）"
$SLIP = Read-Host "單邊滑價假設（整數跳）"
& $py -m paper backtest --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --compare --stop-loss 8
& $py -m paper backtest --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --compare --stop-loss 8 --take-profit 16
& $py -m paper backtest --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --compare --stop-loss 8 --take-profit 16 --trailing-stop 6
```

### Mac 終端機

```bash
DATA="$HOME/MDC-Classroom/txf-study"
printf '研究本金（整數元） ' && read -r CAP
printf '與券商約定的單邊每口手續費（整數元） ' && read -r FEE
printf '適用稅率（小數） ' && read -r TAX
printf '單邊滑價假設（整數跳） ' && read -r SLIP
python3 -m paper backtest --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --compare --stop-loss 8
python3 -m paper backtest --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --compare --stop-loss 8 --take-profit 16
python3 -m paper backtest --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --compare --stop-loss 8 --take-profit 16 --trailing-stop 6
```

## 2. 在一筆交易旁畫出保護線

| 規則 | 多單 | 空單 |
| --- | --- | --- |
| 固定停損 | 進場成交價減停損點數 | 進場成交價加停損點數 |
| 固定停利 | 進場成交價加停利點數 | 進場成交價減停利點數 |
| 移動停損 | 已確認有利最高價減回退點數 | 已確認有利最低價加回退點數 |

從 `managed/fills.csv` 取一筆模擬進場，畫出進場價及三條線，對照 `bars-1m.csv` 逐分鐘更新。固定停損和移動距離須大於單邊滑價點數。保護線都在本機程式內，沒有送到券商。

## 3. 價格順序不明時

回測開盤穿越防守線，依可觀察開盤處理，再套滑價。同根高低同時觸及防守和獲利線時，分 K 無法還原順序，程式採防守優先。當根新的有利極值在後續棒才用來移動防守線。風控出場該分鐘不立即再次進場。即時模擬則依接收到的合格更新判斷，請勿用事後整根最高最低替換當時的決策。

對照 `ambiguous`、`reason` 與淨損益。停損無法保證實際損失上限，特別是存在跳空、無成交或缺資料時。[保護線程式](../paper/risk.py)　·　[下一課計算口數](sizing.md)
