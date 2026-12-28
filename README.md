# SOR 與 MDC 串接實作

**[開啟互動手冊](https://billiswen-png.github.io/sor-mdc-guide/)**　·　[下載完整教材與 Python 範例 ZIP](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)　·　[教師備課](docs/teaching.md)　·　[版本與來源](docs/sources.md)

這是永豐期貨 SOR／MDC 的**非官方繁體中文教材**。初學者可以先重播 18 個合成事件。已有 API 權限的學員可以在 Mac 或 Windows 執行完整 Python 範例，登入、訂閱一個合約的即時行情，再查國內與國外期權帳務。教材沒有送單功能。

**第一次來，請先看 [第 00 課](docs/start.md)。** 手上只有 API Key 和 Secret Key 的學員，先走 [Shioaji 申請與測試說明](docs/application.md)。原生 SOR／MDC 依平台及服務確認連線資料。課堂不執行官方委託測試。

**[搜尋 SOR / MDC 指令與錯誤碼](https://billiswen-png.github.io/sor-mdc-guide/reference.html)**　·　[Windows / Mac 指令對照](docs/commands.md)　·　[MDC 函式與回呼](docs/mdcapi.md)　·　[SOR 作業與動態表](docs/sorapi.md)　·　[功能覆蓋稽核](docs/coverage.md)

解壓後直接開 `handbook/reference.html` 或執行 `py -3.13 -m reference QINV`（Windows）、`python3 -m reference QINV`（Mac）。索引含 170 筆函式、回呼、作業、表格及代碼說明。搜尋完全離線。連線範例支援國內兩項及國外七項唯讀查詢。

**[第 11A 課　國外權益、部位與沖銷](https://billiswen-png.github.io/sor-mdc-guide/foreign.html)**　·　[查看七項指令](docs/foreign.md)　·　[合成 Python 範例](live/foreign_demo.py)

先用 `py -3.13 -m live.foreign_demo`（Windows）或 `python3 -m live.foreign_demo`（Mac）離線核對七組回覆。連線時另用 `sor --task` 明選國外作業，例如 `QBalF --currency USD`。每次登入加一次查詢預留 2 次。`both` 仍只查國內兩項帳務。

**[第 11B 課　國外帳務空表排查](https://billiswen-png.github.io/sor-mdc-guide/diagnose.html)**　·　[雙平台指令與排查表](docs/diagnose.md)　·　[Python 診斷程式](live/diagnose.py)

先用 `py -3.13 -m live.diagnose`（Windows）或 `python3 -m live.diagnose`（Mac）離線重播十組回覆。`QINVF`、`QOpnPosF`、`QOIF`、`QHOIF` 查詢可加 `--diagnose` 比對同一次回覆的筆數及表頭。歷史沖銷另核對 `TRDDT`、`OSTRDDT`、`ORDDT`。空表不換算成零部位或零損益。

**課程暫定每天合計最多 1,000 次。** [離線用量試算](https://billiswen-png.github.io/sor-mdc-guide/usage.html)　·　[查看本機計數規則](docs/usage.md)。新版範例在主機先預留，額度不足不連線。此為教材的保守計數，其他裝置、舊版程式、獨立 Shioaji 程式不會自動同步，實際上限和計數以券商規定為準。

| 平台 | 第一步 | 第二步 | 第三步 |
| --- | --- | --- | --- |
| Mac 以本機容器執行 Linux x86-64 元件 | [09　環境建置](docs/mac.md) | [10　MDC 登入和行情](docs/macquotes.md) | [11　SOR 登入和帳務](docs/macledger.md) |
| Windows x64 使用 PySor | [06　環境與登入](docs/connect.md) | [07　MDC 即時行情](docs/quotes.md) | [08　SOR 帳務查詢](docs/ledger.md) |
| Windows 與 Mac 共用的 MDC 分 K 實作 | [12　下載歷史行情](docs/history.md) | [13　儲存與建置 K 線](docs/candles.md) | [14　接上即時更新](docs/follow.md) |
| 策略回測與模擬交易 | [16　寫策略](docs/strategy.md) | [17　計入成本回測](docs/backtest.md) | [18　即時模擬](docs/paper.md)、[19　績效報告](docs/performance.md) |
| 風控與資金管理 | [20　停損、停利與移動停損](docs/stops.md) | [21　口數試算](docs/sizing.md) | [22　單日虧損限制](docs/daily.md)、[23　前後比較](docs/compare.md) |
| 參數最佳化與驗證 | [24　策略與風控搜尋](docs/optimize.md) | [25　樣本內與樣本外](docs/split.md) | [26　Walk Forward](docs/walk.md)、[27　檢查過度擬合](docs/audit.md) |

**[試切滾動視窗](https://billiswen-png.github.io/sor-mdc-guide/walk.html)**　·　[開啟樣本外績效報告](https://billiswen-png.github.io/sor-mdc-guide/study-example.html)

在教材根目錄執行 `py -3.13 -m study demo`（Windows）或 `python3 -m study demo`（Mac）。打開終端機印出的 `final/report.html`。合成練習會展示為何訓練時排名第一，換到下一段卻可能虧損。改用 [MDC 一分 K](docs/split.md) 時，先 `plan` 檢查切窗，再 `fit` 比較原策略、固定首輪與逐輪重選，最後才 `verify`。全程離線，查詢 0 次。可直接查看[實驗設計](study/design.py)、[搜尋和評估](study/research.py)與[防止偷看未來的測試](tests/test_study.py)。

**[風控前後比較報告](https://billiswen-png.github.io/sor-mdc-guide/risk-example.html)**　·　[線上口數試算](https://billiswen-png.github.io/sor-mdc-guide/sizing.html)

在教材根目錄執行 `py -3.13 -m paper demo --compare`（Windows）或 `python3 -m paper demo --compare`（Mac）。打開家目錄 `MDC-Classroom/paper-reports` 最新兩個比較資料夾中的 `comparison.html`。只用合成行情，無須登入。可逐步開啟[保護線、部位上限與日損控管](paper/risk.py)，再換成已下載的 MDC 資料。即時比較共用一條訂閱，預留 3 次。日損門檻可能因跳空、費稅或延遲而超出，所有規則只作用在本機模擬。

**[先看合成績效報告](https://billiswen-png.github.io/sor-mdc-guide/example.html)**　執行 `py -3.13 -m paper demo`（Windows）或 `python3 -m paper demo`（Mac），在家目錄的 `MDC-Classroom/paper-reports` 開啟兩份 `report.html`。同一個[策略](paper/strategy.py)分別以次分開盤和人工重播的更新價成交，對照每一腿的滑價、手續費、估稅、期末部位和回撤。

[Python 範例](paper/__main__.py)的 `backtest` 和 `replay` 可直接讀第 12 課的 SQLite 或一分 K CSV，不登入。`paper live` 只使用一條 MDC 即時歷史訂閱，沿用 `follow` 預留 3 次，訊號與模擬成交在本機處理。全程不送單。真實行情、個人報告與券商套件請留在私人目錄。

**[互動 K 線圖](https://billiswen-png.github.io/sor-mdc-guide/chart.html)**　點「開棒 → 更新 → 換分」，看同一分鐘的成交量如何從 3 變成 7，最後以 9 收盤。可切換 1、5、15 分 K，全部使用合成資料。

> **請勿用 `PySorConsole.py` 測試登入。** [永豐期貨下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html) 的 PySor 套件內含這支有委託呼叫的官方示範。Mac 請依下方說明取得兩份 Linux 元件，Windows 請用本教材的 `python -m live`。離線練習只要教材 ZIP 即可。

[![SOR 與 MDC 互動手冊初版設計圖，點圖前往線上手冊](assets/sor-mdc-guide.png)](https://billiswen-png.github.io/sor-mdc-guide/)

[查看初版設計原圖](assets/sor-mdc-guide.png)　·　[從第一課開始](docs/setup.md)

下載後請先完整解壓，雙擊 `handbook/index.html` 即可離線閱讀和重播。用 Git clone 或 GitHub 的 Code → Download ZIP 取得的是[原始碼](https://github.com/billiswen-png/sor-mdc-guide/archive/refs/heads/main.zip)，可直接跑 Python 並閱讀 Markdown。

## 第 15 課　從 K 線到研究報告

[研究報告實作](docs/review.md)參考 MDC Quant Lab 的研究流程，完全以合成案例驗收。執行 `python3 -m lab.review` 再執行 `python3 -m lab.review --omit`（Windows 把 `python3` 改為 `py -3.13`）。比較拿掉 09:03 之後還有幾根完整的 5 分 K。成本練習使用獨立虛構數字，不會執行策略或產生委託。

## Windows 與 Mac 共用的歷史行情實作

在教材根目錄執行 `python3 -m bars demo`（Windows 用 `py -3.13 -m bars demo`）。打開家目錄下的 `MDC-Classroom/demo/chart.html`，即可查看離線案例。免登入，只用 Python 3.11 以上的標準函式庫。

| [Python 程式](bars/__main__.py) | 功能 |
| --- | --- |
| `demo`、`probe` | [離線重播](bars/demo.py)，或[載入對應元件並測試合成回呼](bars/native.py)，皆無須登入 |
| `history` | [下載指定區間](docs/history.md)的 TAIFEX 單一有效合約一分 K |
| `inspect`、`export` | [核對 SQLite](bars/store.py)、[整理週期](bars/model.py)與[重建 CSV 和圖表](bars/output.py) |
| `follow` | [回補後接續即時分 K](docs/follow.md)，持續更新同一分鐘，結束時解除訂閱 |

實際行情需自行取得 MDC 授權、官方元件和連線資料。請依[第 12 課](docs/history.md)選擇自己的平台。`history` 和 `follow` 會在本機保存未遮蔽的價量，請勿上傳資料夾或將圖表公開。這條路線只使用 MDC。

## Mac 實際串接

請先做 [第 9 課](docs/mac.md)。在 Mac 終端機使用 Python 3.11 以上版本，搭配 Docker Desktop 或 Colima。Apple Silicon 需要能在本機執行 `linux/amd64`。本次以 Apple Silicon、Colima 和已授權的 Linux 程式庫完成禁網試載，未登入真實帳戶。

以下以 Docker Desktop 和兩份已下載的官方 ZIP 為例。若用 Colima，請把 `CTX` 改成 `docker context ls` 所列的本機名稱。SOR 會提示輸入券商給的解壓密碼，也可指定已解壓的 `C++-64` 資料夾。

```bash
CTX=desktop-linux
MDC="$HOME/sor-mdc-sdk/MDC.zip"
SOR="$HOME/sor-mdc-sdk/SorAPI.zip"
python3 -m maclab prepare --context "$CTX"
python3 -m maclab probe --context "$CTX" --mdc-sdk "$MDC" --sor-sdk "$SOR"
```

看到 `PROBE OK` 後，確認服務端點、應用識別與權限，再在私人終端機執行下一行。登入資料只在互動提示中輸入，請勿寫入指令或程式。

```bash
python3 -m maclab both --context "$CTX" --mdc-sdk "$MDC" --sor-sdk "$SOR" --root TXF --seconds 30
```

也可分開執行 [MDC 行情](docs/macquotes.md) 和 [SOR 帳務](docs/macledger.md)，各自只須提供該服務的套件。開發者可查看 [Mac 啟動程式](maclab/__main__.py)、[Linux 欄位與函式宣告](maclab/abi.py)和[合成回呼測試](tests/test_mac.py)。

## Windows 實際串接

先看 [第 6 課](docs/connect.md)。從官網下載 **PySor**，其中已有配套的 SOR 與 MDC 元件。保留原始 ZIP，以下假設已改名為 `PySor.zip`。在教材根目錄開啟 PowerShell，用 Python 3.13 x64 逐行執行。

```powershell
py -3.13 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
$sdk = "$HOME\Downloads\PySor.zip"
& $py -m live check --sdk $sdk
& $py -m live probe --sdk $sdk
```

看見 `MATCH PySor` 與 `PROBE OK` 後，才在自己的終端機執行下一行。依提示先輸入 MDC 連線資料、選合約，觀察 30 秒後再輸入 SOR 連線資料、選帳戶。兩個服務各自登入，預設遮蔽行情和帳務數值。

```powershell
& $py -m live both --sdk $sdk --root TXF --seconds 30
```

可改用 `live mdc` 或 `live sor` 分開練習。[行情程式](live/mdc.py) 會區分快照與即時更新。[帳務程式](live/sor.py) 只發出 [兩種固定查詢](live/records.py)。只收到快照或無法辨認回覆時會標為 `INCOMPLETE`。請在私人環境核對結果，勿在 GitHub 留下任何連線及帳務資訊。

## 無需帳戶，五分鐘跑完離線練習

解壓縮，進到看得到 `monitor.py` 的資料夾。需要 Python 3.11 以上版本，練習不需要 pip 安裝任何套件。Windows 可將下列 `python3` 改為 `py -3`。

```bash
python3 -m lab all
python3 monitor.py
python3 -m unittest discover -s tests
```

第一行指令會列出三段示範。第二行的最後一列應為 `STALE | UNKNOWN | RECONCILE | 1`。斷線前已確認 1 口成交，斷線後尚無法判定委託現況。第三行最後應顯示 `OK`。

## 離線課程地圖

| 章節 | 你會親手完成 | 通過條件 |
| --- | --- | --- |
| [01　環境建置](docs/setup.md) | 安裝 Python、解壓、跑第一次測試 | 看見 `OFFLINE` 與 `OK` |
| [02　MDC 行情](docs/mdc.md) | 核對商品、配對快照、判讀訂閱更新 | 首筆快照不計成交，總量增加後記 1 次更新 |
| [03　SOR 帳務](docs/sor.md) | 建立唯讀查詢、按欄名解析結果 | 區分明確的零、缺表和錯配 |
| [04　委託與回報](docs/reports.md) | 追蹤請求、成交和斷線回補 | 同一筆成交重播兩次只計一次 |
| [05　整合驗收](docs/integration.md) | 組合三條資料流，模擬連線中斷 | 三欄各自更新，保留最後確認的成交數 |

前五課的 `python -m lab` 與 `monitor.py` 不載入 DLL、不連線、不要求帳密。需要進一步核對技術細節，可查 [SDK 介面對照](docs/sdk.md) 和 [錯誤排除表](docs/troubleshooting.md)。

## 離線資料流與程式位置

```text
行情主檔 → 單次快照 → 訂閱回呼 → Feed          ┐
帳務查詢 → 回覆配對 → 依欄名解析 → Inquiry     ├→ monitor.py
委託確認 → 委託回報 → 成交與回補 → Order       ┘
```

- [模型](lab/model.py) 處理狀態，[欄位轉換](lab/mapping.py) 處理旗標與表格。[重播腳本](lab/scenarios.py) 提供可重現的事件。
- [測試](tests/test_lab.py) 提供成功及失敗案例。[維護指南](CONTRIBUTING.md) 說明如何驗證修改、建置網頁與更新版本。
- 這裡不提供券商帳號、憑證、主機、SDK 或真實行情。使用券商服務前，請核對 [永豐期貨 API 使用同意書](https://www.sinotrade.com.tw/newweb/signCenter/F_openApi/) 與個別授權。本教材只供技術教學。
