# 22　單日虧損限制與一條即時訂閱

本機風控版將台北時間 15:00 視為新時段。這是模型選擇，與券商結算日及電文計數午夜換日分開。門檻是觸發條件，出場價差、成本或無成交都可能讓損失超過門檻。

## 1. 先用相同歷史測試兩種成交時機

前一課的口數規則再加停利、移動停損及日限額。下方 5,000 元只是模型參數。先確認自己研究的費率、時段與風險規則。若需要修改，歷史兩行與即時行同步修改。

### Windows PowerShell

```powershell
$py = ".\.venv\Scripts\python.exe"
$DATA = "$HOME\MDC-Classroom\txf-study"
$CAP = Read-Host "研究本金（整數元）"
$FEE = Read-Host "與券商約定的單邊每口手續費（整數元）"
$TAX = Read-Host "適用稅率（小數）"
$SLIP = Read-Host "單邊滑價假設（整數跳）"
$MARGIN = Read-Host "每口預留保證金（整數元）"
& $py -m paper backtest --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --compare --stop-loss 8 --take-profit 16 --trailing-stop 6 --risk-pct 0.2 --max-contracts 2 --margin "$MARGIN" --daily-loss 5000
& $py -m paper replay --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --compare --stop-loss 8 --take-profit 16 --trailing-stop 6 --risk-pct 0.2 --max-contracts 2 --margin "$MARGIN" --daily-loss 5000
```

### Mac 終端機

```bash
DATA="$HOME/MDC-Classroom/txf-study"
printf '研究本金（整數元） ' && read -r CAP
printf '與券商約定的單邊每口手續費（整數元） ' && read -r FEE
printf '適用稅率（小數） ' && read -r TAX
printf '單邊滑價假設（整數跳） ' && read -r SLIP
printf '每口預留保證金（整數元） ' && read -r MARGIN
python3 -m paper backtest --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --compare --stop-loss 8 --take-profit 16 --trailing-stop 6 --risk-pct 0.2 --max-contracts 2 --margin "$MARGIN" --daily-loss 5000
python3 -m paper replay --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --compare --stop-loss 8 --take-profit 16 --trailing-stop 6 --risk-pct 0.2 --max-contracts 2 --margin "$MARGIN" --daily-loss 5000
```

查看 `managed/summary.json` 的 `day_pnl`、`prior_day_pnl`、`worst_day_pnl`、`locks`、`waiting` 和 `rejected`。本機權益到達損失界線後鎖住新進場。尚有持倉而沒有可用更新時，待退出不代表已成交。

## 2. 使用即時行情

先完成[第 18 課](paper.md)。同一終端機保留上面輸入的參數。確認 `DATA` 仍指向已下載的行情資料夾。先停掉其他連線。Mac 使用 Colima 請更換 context。下方只開一條 MDC 訂閱，同時更新兩組本機帳本，預留 3 次。

### Windows PowerShell

```powershell
$sdk = "$HOME\Downloads\PySor.zip"
& $py -m live.usage
& $py -m paper live --sdk "$sdk" --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --seconds 300 --compare --stop-loss 8 --take-profit 16 --trailing-stop 6 --risk-pct 0.2 --max-contracts 2 --margin "$MARGIN" --daily-loss 5000
```

### Mac 終端機

```bash
CTX=desktop-linux
MDC="$HOME/sor-mdc-sdk/MDC.zip"
python3 -m live.usage
python3 -m paper live --mdc-sdk "$MDC" --context "$CTX" --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --seconds 300 --compare --stop-loss 8 --take-profit 16 --trailing-stop 6 --risk-pct 0.2 --max-contracts 2 --margin "$MARGIN" --daily-loss 5000
```

## 3. 正常停止和中斷有何不同

即時日限額工作會把本機時段損益、鎖定與執行中狀態存至家目錄 `.sor-mdc-guide/paper-risk.sqlite3`。每次仍由空手開始，同時段會帶入上次停止估值。不能把中斷後的未平倉當成已平倉。本機限制不涵蓋其他帳戶系統、其他主機或外部平台。程式若提示已有工作、上次異常中斷或時段鎖定，請核對執行狀態，勿刪檔繞過，改用已下載資料研究。

[時段保存](../paper/daily.py)　·　[下一課比較兩組績效](compare.md)
