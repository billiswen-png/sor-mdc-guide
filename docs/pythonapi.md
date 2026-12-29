# 01C　用 Python 讀取即時行情、分 K 和帳務

這一課將行情和帳務分成兩支程式。先用 MDC 選契約，把已收盤的一分 K 存成 CSV，再觀察即時更新。最後登入 SOR，明選一個帳戶查詢一項帳務。兩支程式都沒有委託、改價或刪單功能。

[下載教材 ZIP](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip) · [行情範例](../examples/market.py) · [帳務範例](../examples/accounts.py)

想在中斷後接續同一契約、補回歷史一分 K，請看 [`sormdc.watch_day` 完整程式](day.md)。

## 1. 確認 Python 和 SDK

若要一次核對兩套服務，可先閱讀 [Mac 唯讀實測](verification.md)，再看[完整檢查程式](../sormdc/verify.py)。下列兩支範例適合自行指定契約與帳戶。

完成 [01A 安裝](install.md)，啟用同一個虛擬環境。Windows x64 讀取 PySor 內的 DLL。Mac 使用官方 Linux amd64 SDK。M 系列可用 [Rosetta 版](rosetta.md)。安裝通用版的 Mac 請先[啟動本機 Docker](mac.md)。

先在教材資料夾外執行下列指令，確認安裝的套件版本。每一行都是離線檢查。

```bash
python -I -c "import sormdc; print(sormdc.__version__)"
sormdc doctor
sormdc usage
```

預期版本為 `2.7.0`，環境檢查顯示 `DOCTOR OK`。只有一項服務時，可以只做對應練習。要單獨測試一項元件，執行 `python -I -c "import sormdc; print(sormdc.Client().probe('mdc'))"`，或把 `mdc` 改成 `sor`。`True` 只表示接收器可建立與釋放。

已有日盤資料時，可用 [`sormdc.recheck_day(source, out, day=...)`](postclose.md) 另存核對結果。`matched` 記錄已核對根數，`sdk_closed` 記錄原廠收盤根數，`verified` 和 `reconstructed` 分別列出逐筆核對與重建的時間。

[`sormdc.crosscheck_day(source, out, day=...)`](taifex.md) 只讀取完成列並下載期交所公開檔。若指定 `archive=` 本機 ZIP，則完全離線。進入回測前先檢查 `report.status == "MATCH"`，逐根不一致的時間與欄位可從 `report.differences` 讀取。

下載並解壓教材 ZIP，在有 `examples` 資料夾的根目錄開啟終端機。以下指令在 Windows PowerShell 和 Mac 終端機相同。`-I` 讓 Python 使用已安裝的套件，避免同名檔案遮住安裝版本。若只使用完整原始碼，可在該目錄將 `python -I examples/market.py` 改為 `python -m examples.market`，帳務範例同理。

```bash
python -I examples/market.py --help
python -I examples/accounts.py --help
```

## 2. 從契約主檔取得行情

先確認帳戶有行情授權，關閉螢幕分享，依序輸入券商指定的 MDC 主機與埠、登入代號、密碼。輸入時看不到字元是正常的。請使用私人終端機，勿把帳密寫進 Python 檔、指令列、筆記本或版本庫。

```bash
python -I examples/market.py --root TXF --minutes 60 --seconds 15
```

1. 程式等候行情連線就緒，再列出當次主檔中的有效契約。核對商品和最後交易日，輸入契約編號。按 Enter 可取消。
2. 快照用來確認目前欄位。程式只顯示有沒有成交價。快照與訂閱初始化都不增加成交更新數。
3. 歷史查詢預留一分鐘等候收盤，按台北時間取回最近 60 分鐘。沒有交易時可能少於 60 根。只保留已收盤資料，同一分鐘若出現不同內容就停止匯出。
4. 預設寫入家目錄 `SOR-Classroom` 下帶有時間的 CSV。`--csv` 可指定新路徑。已有檔案時不覆寫，沒有收盤列時不建立空檔。CSV 含正式行情，請保存在私人目錄。
5. 即時訂閱持續 15 秒。接收初始化和成交更新後顯示 `COMPLETE`。只收到快照、休市、沒有新成交或缺少基準時可能顯示 `INCOMPLETE`，依[行情排查](quotes.md)確認。短時間收到的更新數無法代表交易所逐筆成交筆數。

只要歷史資料，可改用下列指令。兩種做法擇一即可。

```bash
python -I examples/market.py --history-only --minutes 120
```

若需指定時窗，將 `--minutes 120` 換成 `--start "YYYY-MM-DD HH:MM" --end "YYYY-MM-DD HH:MM"`，兩個時間都要換成實際交易時段。含起點、不含終點，單次最多 24 小時。CSV 的 `start` 對應開盤時間，`end` 對應收盤標籤，皆有 `+08:00` 時區。後續可使用[回測](backtest.md)讀取同格式的一分 K。要長時間回補及持續更新 K 線，使用[即時更新](follow.md)的 SQLite 流程。

## 3. 在自己的程式中重用同一次登入

以下程式可以另存為 `watch_market.py`，再執行 `python -I watch_market.py`。請勿將檔案命名為 `sormdc.py`。

```python
import sormdc

def on_tick(q):
    if q.state == "TRADE_UPDATE":
        print("已收到第一筆成交更新")
        return False

with sormdc.Client() as api:
    api.login("mdc")
    choices = api.mdc.contracts("TXF")
    for c in choices:
        print(c.symbol, c.last_trading_day)
    code = input("輸入上方完整契約代號 ").strip()
    matches = [c for c in choices if c.symbol == code]
    if len(matches) != 1:
        raise SystemExit("契約未確認，已停止")
    contract = matches[0]
    quote = api.mdc.snapshot(contract)
    print("快照有成交價", quote.price is not None)
    bars = api.mdc.kbars(contract, minutes=60)
    print("收盤一分 K", len(bars))
    summary = api.mdc.subscribe(contract, on_tick, seconds=15)
    print(summary.status, summary.trades)
```

`subscribe` 同步等候 1 至 300 秒，一次處理一個契約。回呼傳回 `False` 或呼叫 `api.mdc.unsubscribe()` 會提前停止。回呼中只做輕量運算，等訂閱結束再查詢。逾時、回呼拋出例外或離開 `with` 時會嘗試清理，連線故障不會自動重送。

要在中斷後重新訂閱 TXF 近月，請先離開原本的 `with` 區塊，使用 [09T 的完整 Python 範例](reconnect.md)。`sormdc.watch_quotes` 自行管理每段連線。`reconnects` 預設為 0，可設為 1 或 2。只有新主檔仍有同一契約、收到新的基準與近期成交更新後，才會通知 `RESTORED`。不會補送歷史查詢或 SOR 電文。

| 回傳物件 | 在本機程式可用的欄位 | 解讀方式 |
| --- | --- | --- |
| `Contract` | `root`、`symbol`、`last_trading_day` | 主檔依到期日和代號排序，重新登入後要重新選擇 |
| `Quote` | `state`、`date`、`time`、`price`、`volume`、`total_volume` | 缺值為 `None`。只有 `TRADE_UPDATE` 計入成交更新 |
| `KBar` | `start`、`open`、`high`、`low`、`close`、`volume` | `start` 是含時區的日期時間。指定 `csv_path` 可同時存檔 |
| `Subscription` | `events`、`baselines`、`trades`、`status` | `DUPLICATE`、`UNKNOWN` 和 `NO_TRADE` 都不計成交 |
| `Account` | `label`、`domestic`、`foreign`、`first_dual` | 遮蔽顯示、本次登入的市場資格及首戶同戶標記 |
| `QueryResult` | `task`、`status`、`rows`、`review_dates` | `rows` 只保留核定的欄位，仍屬私人帳務資料 |

## 4. 查詢 SOR 國內與國外帳務

每次只執行要查的一行。輸入 SOR 端點後，Mac 另依券商核發資料填入 AppName、AppVersion、SysId。兩個平台都要輸入登入代號與密碼。等候 `ApReady` 後，在可查該市場的遮蔽清單中選號。無法辨認時直接按 Enter，沒有資格時不送查詢。

| 目的 | Windows 與 Mac 共用指令 |
| --- | --- |
| 國內權益 | `python -I examples/accounts.py QBal` |
| 國內未平倉 | `python -I examples/accounts.py QINV` |
| 國外權益 | `python -I examples/accounts.py QBalF --currency USD` |
| 國外未平倉餘額 | `python -I examples/accounts.py QINVF` |
| 國外未平倉明細 | `python -I examples/accounts.py QOpnPosF` |
| 昨日部位 | `python -I examples/accounts.py QYINVF` |
| 昨日明細 | `python -I examples/accounts.py QYOpnPosF` |
| 當日沖銷 | `python -I examples/accounts.py QOIF` |
| 歷史沖銷 | `python -I examples/accounts.py QHOIF --start YYYY-MM-DD --end YYYY-MM-DD` |

`QBalF` 必選 `USD`、`NTD`、`JPY`、`HKD` 或 `ALL`。`ALL` 可能包含約當值，不能跨幣別直接加總。`QHOIF` 請換成實際成交起迄日，含首尾最多 31 天，較長期間用[分段下載](reconcile.md)。同一帳戶須分別通過兩個市場資格檢查，才能在同一工作階段查國內外。

若只允許查第一個國內戶，登入後應使用 `account = api.sor.first_dual`。它按原始帳戶表順序核對同戶資格，並檢查遮蔽標籤是否重複。若為 `None`，就停止查詢，不可改選篩選後的第一戶。完整操作見[同戶實測](verification.md)。

以下完整範例適合手動選戶，只列出兼具兩種資格的帳戶。選定後，登入一次、查詢兩次。兩次查詢之間由程式保留至少 5 秒。

```python
import sormdc

with sormdc.Client() as api:
    accounts = api.login("sor")
    both = [a for a in accounts if a.domestic and a.foreign]
    if not both or len({a.label for a in both}) != len(both):
        raise SystemExit("沒有可明確辨識的雙市場帳戶")
    for i, a in enumerate(both, 1):
        print(i, a.label)
    choice = input("確認帳戶後輸入編號 ").strip()
    if not choice.isdecimal() or not 1 <= int(choice) <= len(both):
        raise SystemExit("已取消")
    account = both[int(choice) - 1]
    for currency in ("", "USD"):
        result = api.sor.equity(account, currency=currency)
        print(result.task, result.status)
        if result.status == "PARSED":
            print("資料筆數", len(result.rows))
```

`equity(account)` 對應 `QBal`，指定幣別時對應 `QBalF`。`positions(account)` 對應 `QINV`，加 `foreign=True` 查 `QINVF`。其餘作業用 `api.sor.query("QOpnPosF", account)` 等固定作業名稱。傳入其他連線的帳戶、未授權市場和任意電文都會被拒絕。

`PARSED` 才能進一步檢視欄位。數值字串做帳務計算時應轉成 `Decimal`。遇到 `EMPTY_TABLE`、`ZERO_ROWS`、`UNKNOWN` 或欄位異常，先查[空表診斷](diagnose.md)，不要自行補零。`review_dates` 為真時須比對成交日和平倉成交日，參考[正式對帳單](statement.md)。

## 5. 管理用量與斷線

建議把同一批查詢放在同一個 `with sormdc.Client() as api:` 區塊內。等離開區塊後，再顯示登出成功。Rosetta 版會核對 SOR 斷線狀態、刪除前通知、刪除函式返回及程序退出碼。遇到清理錯誤時，保留已取得的查詢結果，依 [09S](verification.md) 離線排查。

| 動作 | 本機新增計數 |
| --- | ---: |
| 匯入、`probe`、本機讀檔 | 0 |
| 每個服務登入、取得主檔、快照、歷史請求、建立訂閱、單次帳務查詢 | 每項 1 |
| 接收推播、解除訂閱、釋放連線 | 0 |
| 完整行情範例／只下載歷史／單項帳務範例 | 5／3／2 |

程式在每次請求前預留額度。單一 SOR 工作階段最多 62 筆查詢。Mac 容器版有 30 分鐘期限，範例適合短時間練習。離開 `with` 會登出，也可先執行 `api.logout("mdc")` 或 `api.logout("sor")`。若收到 `sormdc.Error`，先看簡短錯誤提示和 `sormdc usage`，核對原因後再重新登入。

[每日 1,000 次](usage.md)依台北日期、同一台電腦的同一位使用者合計。其他程式和其他裝置的用量須另行登記。券商端用量及更嚴格的限制以券商紀錄為準。

本課沿用 [Shioaji 快速入門](https://sinotrade.github.io/zh/quickstart/) 的匯入與建立客戶端操作習慣。`sormdc` 使用獨立的 SOR／MDC 登入方式及資料結構。正式服務與權限請依[永豐期貨下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)及核發資料確認。
