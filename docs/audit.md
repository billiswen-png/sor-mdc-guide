# 27　檢查過度擬合與最後一段樣本

先看[第 26 課](walk.md)滾動結果。把當初研究問題和關注的指標寫在私人筆記，再依下列順序完成。

## 1. 打開最終段之前

- 在 `grid.csv` 核對第一名與第二名分數差距。比較相鄰參數，查找只有單一組合突出的情形。
- 在 `folds.csv` 查是否經常更換參數、選到邊緣值或退回空手。分清是交易筆數不足，還是策略確實沒有合格組合。
- 從 `totals.csv` 比較原策略、固定與重選。除了淨利，還要看最差輪、回撤、交易量與費稅。核對是否涵蓋多種行情。不能用試過的候選數取代獨立樣本量。
- 確認原始行情、程式版本、期間、成本、研究報告和評分方式已凍結。若你早已用相同時段試調策略，該段不再具有獨立性。

## 2. 執行本人檔案的最終驗證

`DATA` 使用 `fit` 時的同一來源，`RUN` 指到原研究目錄。驗證不登入，不重新提供策略參數。

### Windows PowerShell

```powershell
$py = ".\.venv\Scripts\python.exe"
$DATA = "$HOME\MDC-Classroom\txf-study"
$RUN = "$HOME\MDC-Classroom\research-txf"
& $py -m study verify --data "$DATA" --run "$RUN"
```

### Mac 終端機

```bash
DATA="$HOME/MDC-Classroom/txf-study"
RUN="$HOME/MDC-Classroom/research-txf"
python3 -m study verify --data "$DATA" --run "$RUN"
```

核對 `final/report.html`、`scores.csv`、`trades.csv` 與 `equity.csv`。`study.json` 和 `study.sha256` 有助檢查意外修改，無法阻止操作者偷看資料。若行情已更新或輸出已存在，請保留原始研究紀錄。重做同一段不會使它重新成為未見資料。

## 3. 寫出結論

把原假設、樣本外和最終差異、最大回撤與費用影響逐項列出。沒有足夠交易或結果方向不一致時，保留「證據不足」。任何新的候選或研究方法，都需重新規劃未見期間。驗證通過是流程完成，無法保證日後報酬。

[核對版本與研究來源](sources.md)　·　[課程驗收](teaching.md)
