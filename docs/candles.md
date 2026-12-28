# 13　保存 MDC 分 K，核對 5 分與 15 分

先依[第 12 課](history.md)下載歷史行情。以下只讀自己的 SQLite 並重新匯出，不向券商發電文。關閉正在開啟的試算表，停止其他寫入程序。若之前用了其他資料夾，請改 `DATA`。

### Windows PowerShell

```powershell
$py = ".\.venv\Scripts\python.exe"
$DATA = "$HOME\MDC-Classroom\txf-study"
& $py -m bars inspect --out "$DATA"
& $py -m bars export --out "$DATA"
```

### Mac 終端機

```bash
DATA="$HOME/MDC-Classroom/txf-study"
python3 -m bars inspect --out "$DATA"
python3 -m bars export --out "$DATA"
```

## 1. 開啟K 線圖

### Windows PowerShell

```powershell
Start-Process "$DATA\chart.html"
```

### Mac 終端機

```bash
open "$DATA/chart.html"
```

[輸出程式](../bars/output.py)重建同目錄下的 `bars-1m.csv`、`bars-5m.csv`、`bars-15m.csv` 與 `chart.html`。基礎資料是 `mdc.sqlite3`。複製前請先停止行情接收。CSV 和圖表含受授權資料，留在本機。

## 2. 回查一根實際完整的 5 分 K

1. 找一根 `CLOSED` 的 5 分 K。核對交易所、商品月份、開始與結束時間，使用台北時間，右端不含。
2. 在 1 分 CSV 找相同區間的五根分鐘。每分鐘只能有一列，並確認相鄰開盤相差 60 秒。
3. 開盤取第一根開，高低取各分鐘最高與最低，收盤取最後一根收，量為五根量合計。換成 15 分 K 另驗一次。
4. 同分鐘持續更新時，用最新累計量取代舊值。切勿把更新當成新增的整分鐘成交量。[重組程式](../bars/model.py)按時間對齊，不以檔案每五列硬切。

## 3. 先辨認不能用的資料

`OPEN` 表示還在形成。停止接收時的未完成棒可能是 `STALE`。首尾不足完整週期或序列缺漏要檢查狀態。`CONFLICT` 代表收盤版本衝突，先核對來源與時間，再決定是否另建資料夾重抓。請勿用前收補空白或直接把旗標改成收盤。

[接續即時訂閱](follow.md)　·　[自動驗算](review.md)
