# 24　用已下載的 MDC 資料搜尋策略與風控參數

本課到第 27 課僅使用已下載的歷史行情，電文 0 次。行情不變，成交和成本依本機模型估算。準備一份停止寫入的 `mdc.sqlite3` 或 `bars-1m.csv`。使用[第 15 課](review.md)確認連續、合約一致，並保留一段先前沒有拿來改策略的資料。

## 1. 先記下研究計畫

- 研究問題可以是「風控參數隨訓練窗重新挑選，下一窗能否降低回撤」。先寫下目標、期間、成本、最少交易數與失敗時如何判定。
- 以下比較快線 2、4，慢線 6、10，停損 4、8，停利 6、12，移動停損關閉或 5 點。共 32 個候選。它們是搜尋條件，沒有預設贏家。停損及移動距離必須大於滑價點數，依自己的費率與滑價調整。
- 預設訓練 120、隔離 5、測試 30、最終 50 根，兩輪至少需要 240 根。收盤資料不足就先回到[下載課](history.md)或事前設計較短窗口。日內一小段只適合驗證操作，不足以支持長期績效推論。

## 2. 計畫完成後才執行 fit

下方 `plan` 檢查輸入、列出研究範圍，`fit` 才會評分。兩行必須使用相同參數。若 `research-txf` 已存在，請指定新的研究目錄。若資料有缺口，兩行都加相同的 `--from`、`--to`。

### Windows PowerShell

```powershell
$py = ".\.venv\Scripts\python.exe"
$DATA = "$HOME\MDC-Classroom\txf-study"
$CAP = Read-Host "研究本金（整數元）"
$FEE = Read-Host "與券商約定的單邊每口手續費（整數元）"
$TAX = Read-Host "適用稅率（小數）"
$SLIP = Read-Host "單邊滑價假設（整數跳）"
$RUN = "$HOME\MDC-Classroom\research-txf"
& $py -m study plan --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --fast "2,4" --slow "6,10" --stop-loss "4,8" --take-profit "6,12" --trailing-stop "off,5" --train 120 --gap 5 --test 30 --holdout 50
& $py -m study fit --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --fast "2,4" --slow "6,10" --stop-loss "4,8" --take-profit "6,12" --trailing-stop "off,5" --train 120 --gap 5 --test 30 --holdout 50 --out "$RUN"
```

### Mac 終端機

```bash
DATA="$HOME/MDC-Classroom/txf-study"
printf '研究本金（整數元） ' && read -r CAP
printf '與券商約定的單邊每口手續費（整數元） ' && read -r FEE
printf '適用稅率（小數） ' && read -r TAX
printf '單邊滑價假設（整數跳） ' && read -r SLIP
RUN="$HOME/MDC-Classroom/research-txf"
python3 -m study plan --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --fast "2,4" --slow "6,10" --stop-loss "4,8" --take-profit "6,12" --trailing-stop "off,5" --train 120 --gap 5 --test 30 --holdout 50
python3 -m study fit --data "$DATA" --product TX --capital "$CAP" --fee "$FEE" --tax-rate "$TAX" --slippage "$SLIP" --fast "2,4" --slow "6,10" --stop-loss "4,8" --take-profit "6,12" --trailing-stop "off,5" --train 120 --gap 5 --test 30 --holdout 50 --out "$RUN"
```

## 3. 為什麼最高淨利未必入選

[候選建立](../study/design.py)先排除快線不短於慢線的組合。教材上限 512 組。`--min-trades` 預設至少兩筆自然平倉，期末強制結束不算。`--objective net-dd` 將訓練淨額減去最大回撤。平手時依回撤、累計單邊口數、候選編號排序。全部不合格則選 `CASH`。`--objective net` 可以只比較淨額，應在實驗前決定。

`--daily-loss` 可用逗號列出候選值。`--risk-pct`、`--max-contracts` 和 `--margin` 是固定設定。使用風險百分比時，每組都須有停損。不要把所有排列都當成互相獨立的證據。

## 4. 保留研究版本

`parameters.csv` 將候選編號對回參數，`grid.csv` 記錄各輪訓練結果。將 `report.html` 與原始行情檔一起保存在私人目錄。暫時不要執行 `verify`。先讀[樣本內外切分](split.md)與[滾動驗證](walk.md)。
