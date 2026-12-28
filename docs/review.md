# 15　從自己的行情庫產生品質報告

目的在找出哪一段資料足以供後續研究。先完成[正式歷史下載](history.md)，關閉寫入程式。用本機 `mdc.sqlite3` 或它匯出的 `bars-1m.csv`。這裡以 MDC 商品根 TXF、模型規格 TX 為例。小臺請用自己的 MXF 目錄並改成 MTX。電文 0 次。

### Windows PowerShell

```powershell
$py = ".\.venv\Scripts\python.exe"
$DATA = "$HOME\MDC-Classroom\txf-study"
& $py -m lab.review --data "$DATA" --product TX --save "$DATA/research-notes.md"
```

### Mac 終端機

```bash
DATA="$HOME/MDC-Classroom/txf-study"
python3 -m lab.review --data "$DATA" --product TX --save "$DATA/research-notes.md"
```

`--save` 只接受新檔名。再次查看可移除該參數和路徑。這份 Markdown 含本人研究時段，請保留在私人目錄。

## 如何讀結果

| 欄位 | 如何驗證 |
| --- | --- |
| 狀態與總根數 | 和 `bars inspect` 對照。排除未確認收盤、衝突與異常價格 |
| 連續段及最長根數 | 核對是否有休市、停牌、無成交、授權範圍或傳輸缺漏，單靠缺口無法找到原因 |
| `--from` 與 `--to` | 取最長連續段的開盤起訖，右端不含。確認適合研究後將此參數對加到歷史回測命令尾端 |
| 完整 5 與 15 分根數 | [檢查程式](../lab/review.py)逐根重算最長段的彙整週期。起訖不對齊的區塊不當完整棒 |
| 策略暖機 | 有足夠已收盤價格才開始比較均線，尚不能據此認定研究樣本足夠 |

如果整份檔案只有一段連續收盤，可直接做[策略實作](strategy.md)。若有數段，先限定時間。想做多日比較請看[固定日內時段](walk.md)。不能把不同月份的合約或休市前後價格當成連續成交。

## 課後記錄

記下取得資料的方式、合約月份、期間、時間基準、缺口檢查方式與未解問題。只需向授課者說明方法，不公開報告與原始數字。
