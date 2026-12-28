# 05　同時驗收行情與帳務

兩條資料流程可以獨立完成。[第 12 課](history.md)產生本人的 MDC 歷史檔，[第 11C 課](reconcile.md)產生本人的 QHOIF 快照。確認這兩份資料已保存，停止其他寫入後，回到教材根目錄。以下只讀取本機資料，電文 0 次。

### Windows PowerShell

```powershell
$py = ".\.venv\Scripts\python.exe"
$DATA = "$HOME\MDC-Classroom\txf-study"
$OUT = Read-Host "QHOIF 批次根目錄"
& $py monitor.py --data "$DATA" --product TX --ledger "$OUT"
```

### Mac 終端機

```bash
DATA="$HOME/MDC-Classroom/txf-study"
printf 'QHOIF 批次根目錄 ' && read -r OUT
python3 monitor.py --data "$DATA" --product TX --ledger "$OUT"
```

若只完成行情，可拿掉 `--ledger "$OUT"`。只完成帳務時，拿掉 `--data "$DATA" --product TX`。帳務路徑選擇有 `qhoif.sqlite3` 的資料夾。行情為小臺時使用一致的商品規格與路徑。

1. 先看行情有幾段連續收盤、可否彙整成完整的 5 分 K。缺口另看[第 15 課](review.md)。
2. 再看帳務段數、零列段、日期提示及金額算式。`ARITHMETIC_OK` 仍需[獨立對帳](reconcile.md)。
3. 同時通過只能說明兩條資料處理路徑各自可讀。台指期行情不應用來補國外沖銷價格，模擬成交也不能併入正式損益。
