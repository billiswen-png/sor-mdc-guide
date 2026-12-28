# 10　Mac 登入 MDC 與訂閱即時行情

查原生參數、回傳碼和事件順序，可對照 [MDC 函式與回呼](mdcapi.md)及[指令速查](reference.md)。

> **[每日用量](usage.md)**　課程暫定每天合計最多 1,000 次。完整行情示範會預留 4 次。持續接收行情更新不另計。

這一課會連到本人獲授權的行情服務。請先完成[第 9 課](mac.md)的 `MDC handle OK`，並確認券商提供的環境、MDC 主機與埠、登入代號和密碼。請在私人終端機操作，停止螢幕分享與錄影。

## 1. 確認本機路徑

同一個終端機若已設定 `CTX`、`MDC`，可以直接進第 2 步。新開視窗時先回到教材根目錄，以下以 Docker Desktop 為例。Colima 學員將第一行改成 `CTX=colima-sorclass`。檔名不同時請改用實際路徑。

```bash
CTX=desktop-linux
MDC="$HOME/sor-mdc-sdk/MDC.zip"
source .venv/bin/activate
python3 -m maclab probe --context "$CTX" --mdc-sdk "$MDC"
```

只想診斷帳號能否登入，可選用下一行。程式收到 `Complete (20)` 就會離開。若準備直接訂閱，跳過這行以免重複登入。

```bash
python3 -m maclab mdc --context "$CTX" --mdc-sdk "$MDC" --login-only
```

## 2. 啟動一個商品的即時訂閱

```bash
python3 -m maclab mdc --context "$CTX" --mdc-sdk "$MDC" --root TXF --seconds 30
```

1. 輸入 MDC 的 `host:port`，例如格式為 `主機名稱:連接埠`，不含 `https://` 或斜線。端點請使用券商核發給你的值。
2. 依序輸入**行情登入代號**和**密碼**，每項按 Return 送出。三項都不回顯，也不會從 Mac 鑰匙圈讀取。
3. 等待同一個連線到達 `MDC Complete (20)`。程式才會請求 `TAIFEX` 交易所中商品根為 `TXF` 的主檔。若只看到 `state=3` 或 `state=5`，還不能開始訂閱。
4. 看清楚清單中的商品和最後交易日，輸入一個仍在交易的合約**編號**。不要手打舊月份。到期當天仍可能列出已收盤契約，不確定時按 Ctrl+C 中止。
5. 程式先取單次快照，再針對同一個合約訂閱成交資料。30 秒從訂閱受理後開始計算，結束時自動要求解除訂閱並關閉連線。程式結束後立即執行 `echo $?` 查看結果碼。

## 3. 判讀三種不同的行情事件

以下為合成示意。實際代碼和更新次數取決於商品、授權與交易時段。

```text
MDC Complete (20) | 已就緒
SNAPSHOT | 單次快照 數值已遮蔽
已受理訂閱，觀察 30 秒。每秒最多顯示一次即時更新。
BASELINE | 訂閱初始化 數值已遮蔽
REALTIME | TRADE_UPDATE 數值已遮蔽
即時回呼 3 次，可信成交更新 1 次。
MDC 已要求解除訂閱，回傳碼 0
MDC 已結束。
完成所選步驟。
```

| 觀察到的訊息 | 可以確認的事 | 還要看什麼 |
| --- | --- | --- |
| `SNAPSHOT` | 單次快照通過請求序號、交易所、商品及筆數檢查 | 訂閱是否也收到初始化 |
| `BASELINE` | 收到訂閱首筆，用有效總量建立基準 | 後續有沒有真正更新 |
| `REALTIME` | 收到即時旗標 | 需進一步看 `TRADE_UPDATE`、`NO_TRADE` 或 `DUPLICATE` |
| `TRADE_UPDATE` | 必要欄位存在，現量為正，更新後總量高於基準 | 一次回呼可能包含多筆成交，不能當成成交筆數 |
| `INCOMPLETE` | 這次觀察不足以確認完整即時流程 | 核對交易時段、授權、合約及總量是否重設 |

例如首筆總量 100，後面依序收到 100、102。即使兩筆都有即時旗標，只有後者能在其他欄位也有效時算成一次可信更新。看見「有價格」並不等於「有新成交」。

## 4. 私下核對行情數值

若授權允許且要查看價格，在第 2 步改用下面這一行。`--seconds` 可選 5 至 300，`--root` 可以換成有權限的其他國內期貨商品根，例如 `MXF`。

```bash
python3 -m maclab mdc --context "$CTX" --mdc-sdk "$MDC" --root TXF --seconds 60 --show-values
```

顯示 `Date`、`Time`、`LastPrice`、`Volume`、`TotalVolume`。Linux 這版 `Time` 使用含毫秒的整數格式，例如 `90503040` 可先補足九位為 `090503040`，解讀為 09 時 05 分 03 秒 040 毫秒。不要直接把跨夜盤的日期當成結算交易日。缺欄會顯示 `NA`。程式每秒最多印一次即時行情，摘要仍按回呼計數。

## 5. 對照 Python 原始碼

- [maclab/abi.py](../maclab/abi.py) 定義 Linux 的商品、行情與回呼格式。先核對商品陣列中每一筆的大小，取出需要的欄位。
- [live/mdc.py](../live/mdc.py) 的 `Market.login` 等待就緒，`Market.watch` 先取主檔與快照，再訂閱。`change` 在原生指標有效時複製必要值。
- [lab/model.py](../lab/model.py) 的 `Feed.change` 區分初始化、重複值、有效更新與未知。回到[第 2 課](mdc.md)可以離線改一筆總量，觀察狀態如何改變。

若專用容器中斷，先確認最後收到的狀態，依券商限制決定何時可以重新連線。教材不會自動重試。請勿把行情或終端機畫面放到公開討論區。

若要進一步下載歷史、儲存與即時更新 K 線，結束這支程式後，沿用自己的 MDC 和 Docker 設定前往[第 12 課](history.md)。

[上一課　Mac 環境與驗證](mac.md)　·　[下一課　Mac 查詢帳務](macledger.md)　·　[常見問題](troubleshooting.md)
