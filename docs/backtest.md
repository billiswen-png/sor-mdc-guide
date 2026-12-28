# 17　用 MDC 歷史 K 線回測，逐筆算成本

本課會用同一個策略跑兩次。先核對合成資料的進出價格，再換成自己下載的行情。回測只讀本機資料，無須執行 Docker、載入官方元件或登入。下載歷史資料才需要權限與[每日額度](usage.md)。

## 1. 確認輸入檔

若還沒有資料，先做[第 12 課](history.md)。有授權者可在當天有成交的完整一小時下載單一有效月份的臺股期貨，商品根選 `TXF`，資料夾沿用 `txf-study`。一次 `bars history` 預留 3 次。已有資料就直接往下，重跑回測不必重抓。

[讀檔程式](../paper/data.py)能讀該資料夾的 `mdc.sqlite3`、直接指定該檔，或讀[第 13 課](candles.md)匯出的 `bars-1m.csv`。建議先結束寫入程式。不要用試算表改日期格式、合併不同月份或把 5 分 K 改檔名。

| 資料 | 商品參數 | 每點金額／最小跳動 | 預設估稅率 |
| --- | --- | --- | --- |
| `bars demo` 的 SIM.01 | `--product DEMO` | 虛構 50 元／1 點 | 0 |
| [臺股期貨](https://www.taifex.com.tw/cht/2/tX)，MDC 根 TXF | `--product TX` | 200 元／1 點 | 0.00002 |
| [小型臺指期貨](https://www.taifex.com.tw/cht/2/mTX)，MDC 根 MXF | `--product MTX` | 50 元／1 點 | 0.00002 |

`--product` 指定的是計價規格。資料庫保存的是完整合約代碼。離線時可辨識的 TXF／MXF 前綴會做交叉檢查，其他格式無法自動證明商品，務必自行與下載當時的主檔比對。本課沒有其他契約、選擇權或連續月換倉模型。

## 2. 比較有成本和無成本的結果

兩個平台各做一次 `bars demo`，產生固定的 60 根收盤棒和一根尚未收盤的尾棒。第一輪讀 SQLite，第二輪改用 CSV 並加入成本，第三輪只加重滑價。三輪都不連線。

### Windows PowerShell

```powershell
$demo = "$HOME\MDC-Classroom\demo"
py -3.13 -m bars demo
py -3.13 -m paper backtest --data $demo --product DEMO --fee 0 --slippage 0
py -3.13 -m paper backtest --data "$demo\bars-1m.csv" --product DEMO --fee 20 --slippage 1
py -3.13 -m paper backtest --data $demo --product DEMO --fee 20 --slippage 2
```

### Mac 終端機

```bash
DEMO="$HOME/MDC-Classroom/demo"
python3 -m bars demo
python3 -m paper backtest --data "$DEMO" --product DEMO --fee 0 --slippage 0
python3 -m paper backtest --data "$DEMO/bars-1m.csv" --product DEMO --fee 20 --slippage 1
python3 -m paper backtest --data "$DEMO" --product DEMO --fee 20 --slippage 2
```

| 每邊設定 | 不含成本的價差基準 | 滑價影響 | 手續費 | 含浮動淨額 |
| --- | ---: | ---: | ---: | ---: |
| 0 元、0 跳 | −550 | 0 | 0 | −550 |
| 20 元、1 跳 | −550 | 950 | 380 | −1,880 |
| 20 元、2 跳 | −550 | 1,900 | 380 | −2,830 |

每輪 19 次單邊成交，1 跳的影響是 19 × 1 × 50 ＝ 950 元。這張表從**未調價**的基準開始扣。`trades.csv` 的 `gross` 已包含滑價，所以從該欄再扣手續費和稅即可。

## 3. 用一筆交易檢查算法

[模擬帳本](../paper/engine.py)在每根收盤時重新判斷，只有下一根連續分鐘的開盤價可用來模擬成交。第一根訊號用 09:04 棒，第一筆進場用 09:05 棒。沒有下一根時保留待成交狀態。

| 步驟 | 第一筆合成多單 | 金額或價格 |
| --- | --- | ---: |
| 09:05 買進 | 開盤 105，加一跳 | 106 點 |
| 09:14 賣出 | 開盤 108，減一跳 | 107 點 |
| 價差損益 | (107 − 106) × 50 | ＋50 元 |
| 手續費及估稅 | 20 × 2，合成稅率為零 | −40 元 |
| 已平倉淨額 | 50 − 40 | ＋10 元 |

做空的價差為進場賣價減出場買價。每次買入向上加滑價，每次賣出向下減滑價。反手要算兩次，先平原部位、再開新部位。固定滑價是壓力假設，可能超過當根最高或最低價。程式沒有拿事後才知道的高低價調整進場價。

**計入交易稅的例子。** 假設一口 TX 的買賣參考價為 20,000、20,010，每邊滑一跳，成交價為 20,001、20,009。價差 8 點共 1,600 元。每次用成交價 × 200 × 0.00002，示例逐腿四捨五入到元，兩邊各 80 元。再扣假設每邊 30 元的手續費，平倉淨額為 **1,380 元**。若同時反手，新部位費用另計。

依[期交所費率表](https://www.taifex.com.tw/cht/4/feeSchedules?menuid1=05)及[永豐期貨說明](https://www.spf.com.tw/question/list15e269252dc00000799fdd68c83f3890.html)核對商品和適用期間。交易人手續費依個別約定。`--fee` 是新臺幣整數、每口每邊、不含交易稅，20 元僅作示範。若報價已含稅，請先釐清明細以免重算。`--tax-rate` 用小數填寫，取整是教學估算，實際費稅依券商對帳單。

## 4. 換成你下載的 TXF

先確認 `CLOSED` 和資料區間。以下以單段連續一小時為例，兩個平台使用同一組規則。`--capital` 是計算報酬率和回撤的模擬本金，不代表保證金門檻。若沒有實際行情，做完上面的合成練習即可往下一課。

### Windows PowerShell

```powershell
$data = "$HOME\MDC-Classroom\txf-study"
py -3.13 -m bars inspect --out $data
py -3.13 -m paper backtest --data $data --product TX --fast 2 --slow 5 --capital 1000000 --fee 20 --slippage 1 --tax-rate 0.00002
```

### Mac 終端機

```bash
DATA="$HOME/MDC-Classroom/txf-study"
python3 -m bars inspect --out "$DATA"
python3 -m paper backtest --data "$DATA" --product TX --fast 2 --slow 5 --capital 1000000 --fee 20 --slippage 1 --tax-rate 0.00002
```

## 5. 只跑連續時段，留一段驗證

跨休市、換月或缺漏時，先用 `bars inspect` 和 CSV 找出連續區間。例如資料涵蓋同一天 09:00 至 10:00，先拿前 40 分鐘練習，固定策略及成本後才看後 20 分鐘。分段各自從空手和空白均線開始。不能把兩段淨額直接視為連續持倉的結果。

### Windows PowerShell

```powershell
$day = Read-Host "請輸入已下載的交易日 YYYY-MM-DD"
py -3.13 -m paper backtest --data $data --product TX --from "$day 09:00" --to "$day 09:40"
py -3.13 -m paper backtest --data $data --product TX --from "$day 09:40" --to "$day 10:00"
```

### Mac 終端機

```bash
printf '已下載的交易日 YYYY-MM-DD > ' && read -r DAY
python3 -m paper backtest --data "$DATA" --product TX --from "$DAY 09:00" --to "$DAY 09:40"
python3 -m paper backtest --data "$DATA" --product TX --from "$DAY 09:40" --to "$DAY 10:00"
```

起點包含、終點不含，按台北開盤分鐘。明確指定時窗要求頭尾都齊。未指定時可排除未定案的尾棒，`excluded` 會記錄數量。遇到缺口、衝突、重複、零量收盤、逆序或區間內未確認收盤就停止。先查清是休市、無成交或資料異常，再改選時段。不要自行補成交價。最少需要 `slow + 1` 根，這個下限只保證有一次檢查成交的機會。

[上一課　寫策略](strategy.md)　·　[下一課　離線重播與即時模擬](paper.md)
