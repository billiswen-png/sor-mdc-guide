# 17　用真實分 K 計算回測成本

回測需要一個已完成收盤的連續樣本，請先做[品質檢查](review.md)。本課用 TXF 一個合約。每行讀同一份檔案，電文 0 次。兩次執行只有成交時機不同，保留兩份報表，不要加總。

### Windows PowerShell

```powershell
$py = ".\.venv\Scripts\python.exe"
$DATA = "$HOME\MDC-Classroom\txf-study"
$CAP = Read-Host "研究本金（整數元）"
$FEE = Read-Host "與券商約定的單邊每口手續費（整數元）"
$TAX = Read-Host "適用稅率（小數）"
$SLIP = Read-Host "單邊滑價假設（整數跳）"
& $py -m paper backtest --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --fast 2 --slow 5
& $py -m paper replay --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --fast 2 --slow 5
```

### Mac 終端機

```bash
DATA="$HOME/MDC-Classroom/txf-study"
printf '研究本金（整數元） ' && read -r CAP
printf '與券商約定的單邊每口手續費（整數元） ' && read -r FEE
printf '適用稅率（小數） ' && read -r TAX
printf '單邊滑價假設（整數跳） ' && read -r SLIP
python3 -m paper backtest --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --fast 2 --slow 5
python3 -m paper replay --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --fast 2 --slow 5
```

## 1. 交易從哪個價格開始

`backtest` 在本分鐘確認收盤後決策，下一分鐘開盤可調整部位。`replay` 依現有的收盤序列前進，只能用下一根收盤作模擬參考價，沒有逐筆資料就不補開盤事件或量增事件。兩者均為估算。最後若沒有下一個可用事件，訊號不成交。比較時先確認相同的起迄分鐘與交易方向。

## 2. 回查一筆真的輸入價格

1. 從 `fills.csv` 找第一筆模擬成交，沿 `signal` 回 `signals.csv` 找訊號。再回到 `bars-1m.csv` 核對下一分鐘開盤或收盤是否等於 `reference`。
2. 買進成交價為參考價加不利滑價點數，賣出則扣除。單邊滑價成本為跳數乘每跳點數、每點金額與口數。它已反映在模擬成交價中。
3. 每邊手續費為單邊每口費用乘口數。每口估稅按成交價乘點值乘稅率，四捨五入到元後乘口數。以你適用的帳單、[契約規格與費率來源](sources.md)核對。海外商品不可套這個成本模型。
4. 完成平倉後，毛損益為有方向的口數乘出入價差再乘點值。淨損益扣除兩側手續費和估稅。反手拆成先平再開，兩邊分別計費。尚未平倉時另看浮動損益。

## 3. 做敏感度檢查

在同一期間把單邊滑價增加一跳再跑第一行，核對成交數、稅額及淨損益是否改變。交易太少時不能據此推論成本穩定。模型未重建委託簿、排隊、流動性與部分成交。[成交實作](../paper/engine.py)只用本機帳本。

[下一課接即時行情](paper.md)　·　[閱讀報告](performance.md)
