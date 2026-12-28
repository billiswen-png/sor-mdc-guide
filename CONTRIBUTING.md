# 維護與驗證

請使用合成資料描述問題。不要附帳號、端點、憑證、原始回覆、成交紀錄、行情、SDK、授權文件或含有識別資料的截圖。問題若涉及帳戶或服務權限，請使用[券商私人支援管道](https://www.spf.com.tw/contactUs/list.html)。

## 目錄分工

- `reference/` 維護原生宣告、PySor、作業、事件與代碼。[版本稽核](docs/coverage.md)說明如何使用 `python -m reference.check` 對照本機標頭及 ZIP。調整時同步更新 `tests/test_reference.py`、條目數、支援範圍和依據。網站與終端機都讀取 `reference/catalog.py`。只有文件說明的功能不得透過索引執行。

- `live/usage.py` 定義課程每日暫行上限、預留規則與工作次數。任何新的連線或主動請求都要同步更新預留、送出前的檢查、[用量說明](docs/usage.md)與測試。不得阻擋解除訂閱或中斷連線。
- `lab/review.py` 只使用合成事件與獨立的虛構成本。申請、專題和教師指引都用改寫內容，不放簡報原檔、實錄或券商畫面。

- `docs/` 是唯一的章節來源。用相對連結，讓 GitHub 與網站都能閱讀。`README.md` 是 GitHub 入口。
- `lab/` 不依賴網路及第三方套件。事件示範由 `lab/scenarios.py` 定義，網站和命令列共用。
- `bars/` 負責分 K 查詢、儲存、重組與圖表。網站只從記憶體產生合成重播。不得讀取或打包使用者的資料庫、CSV 或私人圖表。調整後請重跑 `tests/test_bars.py`、兩種 `probe` 和合成回呼測試。
- `live/` 是原生唯讀範例。只允許固定的國內兩項及[國外七項](docs/foreign.md)。國外限 `sor` 模式，使用 `live/foreign.py` 驗證參數與欄位，修改時重跑 `tests/test_foreign.py` 及兩平台合成回呼測試。不可接收任意訊息、登入預設值或委託參數。官方套件留在專案外。
- `maclab/` 負責本機容器和 Linux x86-64 介面。共用 `live/` 的訂閱和帳務流程。變更版本時必須核對實際標頭、型別大小、欄位位置與檔案，並在本機禁網試載。容器只傳輸 `SOURCES` 列出的程式和已核對的元件。
- `paper/` 共用 `bars follow` 的唯讀訂閱，只在主機模擬。不得新增委託、第二條行情連線或自動重查。網站範例只從記憶體產生，禁止打包學員輸出。修改後用 `tests/test_paper.py` 驗證回呼時序、成本、回撤和額度。
- `paper/risk.py` 的保護線、口數、成本及 `paper/daily.py` 的跨工作日損紀錄請用 `tests/test_risk.py` 驗證。網站的 `risk-example.html` 固定使用純合成資料。日損測試使用隔離家目錄，勿影響真實使用者。
- `tests/` 驗證離線行為、文章內的 Python 範例和連結。不要把外部輸入加入自動測試。
- `web/` 將章節建成靜態網站。新增章節時同步更新 `web/build.py` 的導覽順序。

## 本機重現

從專案根目錄執行。學生只需第一行，後三行供網站維護者在獨立虛擬環境中使用。

```bash
python -m unittest discover -s tests -v
python -m pip install --require-hashes -r web/requirements.txt
python -m web.build
python -m http.server 8000 --bind 127.0.0.1 --directory site
```

用瀏覽器打開本機 8000 埠，逐一測試分頁、上一步、下一步、重播、手機選單與 ZIP 連結。建置結果在 `site/`，請勿提交產物。

## 發行與更新

修改 [study](study/research.py) 時，先跑 `python -m unittest discover -s tests -p test_study.py`，再做完整測試。保留隔離和最終段變價測試、手續費與結束平倉對帳、跨平台 SQLite / CSV 指令測試。網站的 [樣本外報告](https://billiswen-png.github.io/sor-mdc-guide/study-example.html) 只能從內建合成棒產生。修改切窗請同步 [互動練習](web/guide.js)，勿提交任何實驗輸出。

Mac 版以 [第 9 課](docs/mac.md) 核對。`python3 -m unittest discover -s tests -p 'test_mac.py'` 不需要真實套件。[Linux MDC 測試](https://github.com/billiswen-png/sor-mdc-guide/actions/workflows/linux-smoke.yml) 可手動在 GitHub 執行，會下載公開 MDC ZIP 並禁網試載。已解壓的 SOR 元件只在自己的授權環境測試。

維護者可依[第 6 課](docs/connect.md)執行 `check` 與合成回呼測試，再在 Windows x64 執行 `probe`。手動工作流程 [Windows SDK probe](https://github.com/billiswen-png/sor-mdc-guide/actions/workflows/sdk-smoke.yml) 會從官網取回指定版本，不保存套件、不提供登入資料。請勿在 CI 執行登入、行情訂閱或查詢真實帳務。

對 main 的推送會先執行離線驗證與網站建置，通過後由 GitHub Pages 發行。合併請求只跑驗證，不發布。其他儲存庫若要自行發布，需先在 Pages 設定選用 GitHub Actions，並調整專案連結。

官方元件更新時重新查下載名稱、套件指紋、標頭、方法參數與回呼意義，核對後同步修訂 [版本紀錄](docs/sources.md)、教學及測試。公開資料只寫可重現的合成情境，未驗證事項另列。
