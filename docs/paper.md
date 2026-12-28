# 18　接正式 MDC 行情，在本機模擬成交

> **Apple Silicon**　完成 [Rosetta 版安裝](rosetta.md)後，使用 `sormdc paper live --help`。本章的 Docker 設定只適用於容器版。其他操作請參照[指令對照表](terminal.md)。

先完成[第 12 課](history.md)與[第 14 課](follow.md)。請使用含有 MDC 收盤紀錄的 **資料夾**，單一 CSV 不適用即時串接。建議另留一份不再寫入的完整歷史檔給後續樣本外研究。關閉先前的訂閱及其他寫入程序。

## 1. 確認能訂閱

核對主檔有同一月份的合約、目前有交易、具備歷史及即時歷史權限，並檢查[今日用量](usage.md)。本課使用一條 MDC 連線，預留 3 次。Mac 請先啟動本機容器，使用 Colima 時改 `CTX`。若尚未做過 `bars probe`，回[第 12 課](history.md)試載。

## 2. 執行五分鐘

### Windows PowerShell

```powershell
$py = ".\.venv\Scripts\python.exe"
$DATA = "$HOME\MDC-Classroom\txf-study"
$CAP = Read-Host "研究本金（整數元）"
$FEE = Read-Host "與券商約定的單邊每口手續費（整數元）"
$TAX = Read-Host "適用稅率（小數）"
$SLIP = Read-Host "單邊滑價假設（整數跳）"
$sdk = "$HOME\Downloads\PySor.zip"
& $py -m live.usage
& $py -m paper live --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --sdk "$sdk" --seconds 300
```

### Mac 終端機

```bash
DATA="$HOME/MDC-Classroom/txf-study"
printf '研究本金（整數元） ' && read -r CAP
printf '與券商約定的單邊每口手續費（整數元） ' && read -r FEE
printf '適用稅率（小數） ' && read -r TAX
printf '單邊滑價假設（整數跳） ' && read -r SLIP
CTX=desktop-linux
MDC="$HOME/sor-mdc-sdk/MDC.zip"
python3 -m live.usage
python3 -m paper live --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --mdc-sdk "$MDC" --context "$CTX" --seconds 300
```

依提示輸入正式 MDC 連線資料，不需要 SOR 密碼。留意 `PAPER`、收到的收盤、訊號與本機模擬成交。程式會更新行情資料夾，另產生報告。時間結束會解除訂閱。若量不足、沒有符合條件的訊號或尚未暖機，成交可以是零。

## 3. 什麼事件才允許模擬成交

- 歷史只暖機，真正的即時收盤產生新訊號。相同批次中出現下一根開棒時，先記住它的量，禁止同批成交。
- 首次看到當分鐘量只建立基準。等後續可用的同分鐘累計量增加，才採當時可觀察到的更新價格，再套滑價與費稅。這種資料無法證明逐筆撮合次序。
- 下一分鐘沒有合格更新，訊號到期。收盤遲到超過 10 秒、開始判斷後缺棒、收盤衝突或連線中止會停止。中斷結果可能標記 `PARTIAL`。沒有收到回覆不要填補成交。
- 每次由空手起算。停止不會強制平倉，也不會跨次接續模擬部位。訂閱會寫入本機行情庫，不能用更新後的檔冒充先前固定樣本。

[即時接收邏輯](../paper/stream.py)　·　[下一課核對績效](performance.md)
