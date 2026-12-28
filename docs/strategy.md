# 16　撰寫第一個策略，決定下一分鐘的目標部位

[完整 Python 策略](../paper/strategy.py)已放在教材。使用[第 15 課](review.md)核對過的MDC 連續一分 K。交易訊號只使用當時已知的收盤價。模擬持倉與正式帳務完全分開。

## 1. 先讀懂函式

```python
def target(closes, fast, slow):
    if len(closes) < slow:
        return None
    difference = sum(closes[-fast:]) * slow - sum(closes[-slow:]) * fast
    if difference > 0:
        return 1
    if difference < 0:
        return -1
    return 0
```

`None` 是暖機不足，0 是目標空手，正負一是方向。交叉乘以不同天期的根數，相當於比較兩段算術平均。函式沒有交易連線。執行器把當根收盤附到歷史後才呼叫它。只使用已收盤的尾端資料。

## 2. 用下載的行情執行策略

請填研究本金、自己的約定費用、適用的十進位稅率與滑價估計。僅支援整數元手續費，非整數約定不能視為精確成本。滑價無法由分 K 得知，請保留作為研究假設。請逐行操作，使用第 12 課的完整連續檔案。若有缺口，另加第 15 課輸出的起迄參數。

### Windows PowerShell

```powershell
$py = ".\.venv\Scripts\python.exe"
$DATA = "$HOME\MDC-Classroom\txf-study"
$CAP = Read-Host "研究本金（整數元）"
$FEE = Read-Host "與券商約定的單邊每口手續費（整數元）"
$TAX = Read-Host "適用稅率（小數）"
$SLIP = Read-Host "單邊滑價假設（整數跳）"
& $py -m paper backtest --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --fast 2 --slow 5
```

### Mac 終端機

```bash
DATA="$HOME/MDC-Classroom/txf-study"
printf '研究本金（整數元） ' && read -r CAP
printf '與券商約定的單邊每口手續費（整數元） ' && read -r FEE
printf '適用稅率（小數） ' && read -r TAX
printf '單邊滑價假設（整數跳） ' && read -r SLIP
python3 -m paper backtest --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --fast 2 --slow 5
```

## 3. 修改並核對

1. 從輸出路徑打開 `signals.csv`，找第一個已完成暖機的決策。在匯出的 CSV 用當時及之前五根自行核對均線方向。看 `eligible` 何時才可成交。
2. 保持行情、滑價、費率和期間相同，為上一行加上 `--long-only`，觀察負訊號作為空手目標時的差別。這個參數在執行器處理。
3. 想寫自己的規則，可以先備份 `paper/strategy.py`，再改 `target` 中的條件。維持參數、回傳值、暖機與因果順序。記下所用版本，做樣本外研究前恢復教材版本。不得讀入未來列、成交回報或帳號。

[下一課拆解成本與成交時序](backtest.md)
