# 資料來源與版本邊界

SDK 文件核對日為 **2026-12-28**，日盤觀察及 Mac 效能紀錄為 **2026-12-29**。以下記錄可重查的依據。外部網站可能換版，應先比對手上的發行包，再使用對應的技術文件。

## Python 套件安裝

[指令工具](install.md)使用 [pip 的 wheel 安裝方式](https://pip.pypa.io/en/stable/cli/pip_install/)，在 [pyproject.toml](../pyproject.toml) 定義[命令入口](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/)。Mac 端使用 [Docker 固定映像版本](https://docs.docker.com/reference/cli/docker/image/pull/)，搭配本機 [Linux amd64 執行環境](https://docs.docker.com/build/building/multi-platform/)。SDK 取自學員的官方原始 ZIP 或已授權的元件目錄。工具透過 [GitHub Releases](https://github.com/billiswen-png/sor-mdc-guide/releases) 發行。

## 公開入口

| 來源 | 用來確認什麼 |
| --- | --- |
| [永豐期貨下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html) | 於網站內搜尋 PySor、SorAPI、MDC報價，取得個別原始 ZIP |
| [永豐期貨 API 電子交易風險預告書暨使用同意書](https://www.sinotrade.com.tw/newweb/signCenter/F_openApi/) | 理解帳密、委託確認、行情使用及散布限制 |
| [永豐期貨聯絡窗口](https://www.spf.com.tw/contactUs/list.html) | 確認個人資格、應用環境、測試流程和元件版本 |
| [MDC 產品及支援平台](https://www.x-uc.com/mdc/) | 原廠公開列出的 Linux 與 Windows 平台，特定架構另行確認 |
| [永豐期貨 Python SOR API 介紹影片](https://www.youtube.com/watch?v=5zih4d27EDw) | 入門背景。請以個別發行包核對實際方法 |
| [Python 下載](https://www.python.org/downloads/) 與 [venv 說明](https://docs.python.org/zh-tw/3/library/venv.html) | 安裝及隔離教學環境 |

## 申請、測試與用量如何查證

- [簽署中心](https://www.sinotrade.com.tw/newweb/signCenter/signCenterIndex/)和[期貨 API 簽署頁](https://www.sinotrade.com.tw/newweb/signCenter/F_openApi/)供查閱。期貨類、簽署、測試和聲明欄位依登入後的畫面為準。公開教材不收集簽署紀錄。
- [永豐期貨 API 作業調整公告](https://www.spf.com.tw/spfBulletin/15c3486648f00000b9bdb734bebce404_20221109112642217000000000000802.html)為 2022 年的歷史背景。現在適用的條件、所需文件及跨介面測試是否採認，請向券商確認。
- [Shioaji 條款簽署與測試](https://sinotrade.github.io/zh/tutor/prepare/terms/)、[金鑰與憑證](https://sinotrade.github.io/zh/tutor/prepare/token/)、[環境設定](https://sinotrade.github.io/zh/env_setup/)及[使用限制](https://sinotrade.github.io/zh/tutor/limit/)用於[申請說明](application.md)。只對應該產品，不能據此推定另兩套原生介面的授權或用量。
- [每日 1,000 次](usage.md)是課程的暫行限制，由[用量程式](../live/usage.py)在主機預留。它不代表券商上限、保證可用額度或實際電文對帳。第 15 課從已下載的 MDC 資料產出品質報告。

## 國外期權帳務查核

[第 11A 課](foreign.md)依 [SorAPI-20231208 官方入口](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)與相符的 SOR C# V1R6「國外期權查詢作業」逐項核對七組要求和結果。`SorApi.h` 的 `ESorAccMkt` 以 `SorAccMkt_FrFuo = 0x08` 辨識外期。官方 C# 主控台範例有前三項查詢的參數示意，其他作業按各輸入表核對。教材使用[自有的唯讀解析器](../live/foreign.py)，維持單項查詢，不執行供應商完整測試主程式。

[第 11B 課](diagnose.md)交叉核對 V1R6 中 `QINVF`、`QOpnPosF`、`QOIF`、`QHOIF` 的輸入及結果表、`SorApiCSTester查詢使用範例` 的歷史沖銷寫法、`SORSAPISocketProtocol` 的作業結果範例與 `SorApi.h` 的表格及屬性函式。原文的表名與屬性可由 `0x04` 分開，SDK 的 `CSorProperties_ToString` 以 `0x01` 分隔。公開版只含重寫說明及介面測試。診斷標籤和日期保護規則屬於教材，沒有推定後端一律依某一日期欄位篩選。

`PDATE` 的全零值、`QYOpnPosF` 的字母類別與八位時間以保守方式保留。`EMPTY_TABLE`、`TTIME_RAW` 是教材提供的診斷與顯示名稱。未由此推論服務端的錯誤碼、通用時間精度或當前帳戶部位。

## 介面查核路線

在[指令速查](reference.md)可查看每一項的依據。以[官方下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)的三份公開套件核對目錄與 SHA-256。SOR 另以相符的已授權參考文件與 C 標頭對照 ZIP 該檔案大小及 CRC，未解開加密發行包。大小、CRC 與 ZIP 指紋都不能替代供應商授權或簽章。核對方法和限制見[版本稽核](coverage.md)。

- **SOR**　以 `SorApi.h` 的 `SorApi_DECL`、`CSorClientHandler` 和 `CSorFlowCtrlHandler` 列出函式與事件。C# V1R6 查「指定作業」「台期權」「外期權」與各查詢輸入和結果表。`QINV` 結果表的 `MSG` 可能提示筆數上限，教材保守拒絕有訊息的整批結果。`QmgCommInfo` 僅列查到的結果格式。動態表只公開通用名稱與欄位示例，實際內容須在已授權的環境核對。
- **MDC**　依 [MDC 平台介紹](https://www.x-uc.com/mdc/)核對官方支援的平台及 Linux 套件。以 `mdcapi.h` 的 `libmdca_*` 函式型別和 `mdcal_*` 回呼對照手冊 9.1、9.2 節。函式回傳、連線狀態與回覆內錯誤屬不同欄位。價格、記憶體管理與日誌設定另看 9.1.8 起的說明和相符標頭。

- **MDC**　官網 `MDC報價1151109` 內的套件標籤為 `0.9.14.10`，隨附《Market Data Center Api 開發技術文件》的封面版本為 `0.9.14.9`。重點章節為第 5 節的服務流程、第 7.2–7.4 節的狀態與回傳值、第 7.17 節的成交欄位旗標、第 8 節的資料結構、第 9.1–9.2 節的 C 函式及回呼。另核對對應 Linux 版 `mdcapi.h`、`mdcs.h` 的介面名稱。
- **PySor**　閱讀[官網 PySor 發行包](https://www.spf.com.tw/upload/sinopac/spfDownloadContent/19b2124528a0000057f1.zip)的 `PyMdcClient.py`、`PyMdcApiC.py`、`PyMdcQuote.py`、`PySorClient.py`、`PySorApiC.py` 與 `PySorConsole.py`。核對封裝方法、回呼分流、作業查詢與登入後回補。[載入程式](../live/sdk.py) 只選取七個已核對的檔案，排除含委託的官方主程式。回呼與 DLL 查找方式可對照 [Python ctypes 文件](https://docs.python.org/3.13/library/ctypes.html)。
- **SOR**　官網 `SorAPI-20231208` 僅核對原始 ZIP 目錄與檔案指紋。部分內容加密，請向供應商取得授權。介面另以既有 C# V1R6 參考文件、`SorApi.h`、PySor 範例及既有應用程式交叉核對。取得授權的讀者可查閱連線事件、作業查詢、回補、國內外期權回報各節。不同環境的動態表格可能不同。
- **版本比對**　[比對工具](../lab/sdk.py) 保存三份原始 ZIP 的取樣指紋。這些值方便辨認教材版本，不是官方安全認證。套件換版時應重新審查，不能只更新指紋。

## Apple Silicon 與 Rosetta

[行情與帳務實測](verification.md)列出版本、測試範圍及判讀方式。[檢查程式](../sormdc/verify.py)使用 [Python API](pythonapi.md) 的唯讀方法。TXF 交易時間依[期交所臺股期貨契約規格](https://www.taifex.com.tw/cht/2/tX)，實際可選月份以本次登入回傳的主檔為準。

[安裝指南](rosetta.md)說明如何讓兩個服務分別執行官方 Linux x86-64 SDK。[Apple 技術說明](https://developer.apple.com/documentation/virtualization/running-intel-binaries-in-linux-vms)列出 Linux 程式的轉譯條件。[elfuse](https://github.com/sysprog21/elfuse/tree/c57282f786f3310226c6d462be54d2b6b62a205a)提供每個程序使用的執行環境。[啟動程式](../maclab/rosetta.py)核對工具簽章、版本摘要及 [Python 官方映像](https://hub.docker.com/_/python)的檔案層，逐次建立工作目錄。離線驗證涵蓋兩個 SDK 的建立、釋放及歷史介面載入。正式測試分別以 MDC 狀態 20、SOR 的 ApReady、訂閱事件、收盤列及權益回覆確認各項結果。依官方 SorApi.h，`SorClientState_Disconnected` 為 -1，物件釋放另由 `CSorClient_Delete` 處理。

v2.5.0 在建置時套用 [elfuse 等待時鐘修正](../tools/elfuse-wait-clock.patch)。[計時測試](../tools/check_macos_wait.py)和[管線測試](../tools/check_pipe.py)分別量測等待、喚醒與本機傳輸。測量方法和正式行情驗收範圍見 [09V](timing.md)。

v2.6.0 另套用 [elfuse 高位址映射修正](../tools/elfuse-sparse-pages.patch)。參考 [elfuse 的記憶體設計](https://github.com/sysprog21/elfuse/blob/c57282f786f3310226c6d462be54d2b6b62a205a/docs/internals.md)及 [Apple 活動監視器說明](https://support.apple.com/guide/activity-monitor/view-memory-usage-actmntr1004/mac)。[離線測試](../tools/check_macos_pages.py)不帶 SDK 與帳密。[09X](memory.md)記錄量測方法、限制和數據。

### SOR 的斷線與釋放順序

可用[永豐期貨下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)提供的同版範例，依下表找出誰建立物件、誰負責釋放。這裡比對 Windows 和 Linux 的程式碼，正式連線結果見 [09S](verification.md)。

| 來源 | 可核對的動作 | 使用時要注意 |
| --- | --- | --- |
| Windows `PySorClient.py` 與 `PySorApiC.py` | 解構時檢查 client 是否有效，再把參照傳給 `CSorClient_Delete`。另有獨立的 `Disconnect` 介面 | Python 程式用 `with` 明確結束工作階段，避免依賴解構時間 |
| Linux `SorApi_QBalSample/main.cpp` | 範例另建流量控制物件，先 `CSorFlowCtrlSender_Delete`，再 `CSorClient_Delete` | 教材的唯讀程式沒有建立 sender，無須補建或刪除它 |
| `SorApi.h` 的狀態列舉和事件宣告 | `Disconnected (-1)` 表示連線已切斷。`OnSorClientDelete` 在刪除前通知。`CSorClient_Delete` 沒有回傳值 | 只收到其中一個事件，無法確認整個流程已結束 |

[連線管理](../live/sor.py)保留 [ctypes 回呼](https://docs.python.org/3.13/library/ctypes.html#callback-functions)直到刪除函式返回。關閉時不再接收帳務結果，刪除通知只記錄狀態，不在回呼中再次斷線或刪除物件。帳務已回覆時，請勿為排查關閉問題而重送查詢。

### 為什麼已斷線還會逾時

舊環境中，SOR 曾在完全不登入的試載中停住。一次等候 60 秒仍未取得釋放回覆。分段計時也觀察到進入 `CSorClient_Delete`、收到刪除通知，卻遲遲沒有返回。改成直接刪除或在刪除前等待，都曾重現。正常登入時兩種順序也都有成功返回的紀錄，所以只改呼叫順序無法排除問題。

1. **觀察等待點**　在離線試載中，主執行緒等候工作執行緒結束，末端工作執行緒停在無期限的 `futex` 等待。這是 Linux 執行緒之間的同步機制。等待期間沒有帳務請求。
2. **移除 SDK 做對照**　用獨立的 Linux x86-64 測試程式建立執行緒，讓它重複短暫休眠，再依序呼叫 `pthread_cancel`、`pthread_join`，逐輪檢查 `PTHREAD_CANCELED`。全程不載入 SOR 或 MDC。舊環境兩次都未在 20 秒內完成第一輪。保持測試程式和轉譯工具相同，只換成 glibc 2.41 系列程式庫及對應載入器，兩次各完成 80 輪。
3. **核對實作差異**　[glibc 2.36 的取消流程](https://github.com/bminor/glibc/blob/release/2.36/master/nptl/cancellation.c)會在取消尚未完成時等待。[2.41 的實作](https://github.com/bminor/glibc/blob/release/2.41/master/nptl/cancellation.c)已改變這段處理。對照結果將問題定位到舊版 glibc 在本機轉譯環境下的執行緒取消與回收。無法由外部觀察判定券商元件內部的確切呼叫位置。
4. **套件如何修正**　v2.4.3 的 SOR 使用 [Python 官方映像](https://hub.docker.com/_/python) `3.13-slim-trixie` 內一組相容的載入器、glibc 2.41、C++ 程式庫和 Python。MDC 沿用原本的環境。兩者分開建立工作目錄，逐層核對檔案大小及 SHA-256。缺檔即停止，請勿自行替換單一系統程式庫。固定版本與檔名見[載入清單](../maclab/rosetta.py)。

[關閉檢查](../sormdc/bridge.py)保留登入後 12 秒的釋放回覆期限，回覆後另等候程序正常退出，最長 15 秒。超時、非零退出或缺少必要回覆都不能視為成功。[09S](verification.md)提供不登入的複驗指令。

## MDC 斷線後由誰恢復訂閱

從[永豐期貨下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)取得授權套件後，可在 Windows 範例 `PyMdcClient.py` 和 Linux MDC 0.9.14.10 的 `inc/mdcapi.h` 比對以下項目。執行環境及結果見 [09T](reconnect.md)。

[09U](day.md)同時使用 `mdca_quotation_subscribe` 與 `mdca_history_request`（`Realtime=1`），結束時以 `Realtime=0` 查核已收盤分鐘。實作與平台效能資料見 [09V](timing.md)。

[09W](postclose.md) 對照發行包 `mdcs.h` 與 Windows 的 `MdcsTick` 欄位，分別查歷史逐筆和一分 K。範圍依[期交所臺股期貨契約規格](https://www.taifex.com.tw/cht/2/tX)，日盤驗證使用 MDC 資料。下載[期交所逐筆檔](https://www.taifex.com.tw/cht/3/dlFutPrevious30DaysSalesData)做外部核對前要再確認檔案已涵蓋所需時段。

[12A](taifex.md)以[期交所期貨每筆成交下載頁](https://www.taifex.com.tw/cht/3/dlFutPrevious30DaysSalesData)提供的每日 CSV 壓縮檔作為逐筆來源。另參照[期貨每日交易行情](https://www.taifex.com.tw/cht/3/futDailyMarketReport)中價差成交欄位與[各商品鉅額成交資訊](https://www.taifex.com.tw/cht/3/productOrder)辨認口徑。可檢視[下載與分組](../sormdc/taifex_feed.py)、[本機比對](../sormdc/exchange.py)與[指令程式](../sormdc/taifex.py)。

| 檢查位置 | 文件與範例 | 教材採用的方式 |
| --- | --- | --- |
| `mdca_connection_create` | 自動重連和保留訂閱是兩個選項，Windows 範例兩者都開啟 | [MDC 連線](../live/mdc.py)兩者都關閉。由一層程式管理次數，避免 SDK 和 Python 同時重訂 |
| `Mdca_Connection_State` | 1 連線中、2 連線或交握失敗、3 已交握、4 登入中、5 登入成功、6 下載資源、20 才能開始使用。30 為登入失敗 | 初次登入未就緒即停止。收到成交後斷線，才檢查能否重連。[09U](day.md) 在重連時另辨認交握前的 1 → 2，仍受原上限約束 |
| `mdca_connection_close`、`mdca_terminal` | 前者關閉連線，後者結束元件 | [工作程序](../live/api_worker.py)回報兩項結果。[Rosetta 端](../sormdc/bridge.py)還會等候正常退出。程序意外終止時分開處理 |
| 工作程序退出 | 作業系統的退出狀態與 SDK 連線狀態分開判讀 | Rosetta 接收行情時，只有確認隔離程序因 SIGKILL 或 SIGTERM 結束才走意外終止的恢復路徑。程序無回應、要求停止及一般例外均不觸發 |

`watch_quotes` 的次數、延遲及判定新成交的條件由[教學程式](../sormdc/recovery.py)設定。等待時間參考 [AWS Builders’ Library 對退避與隨機延遲的說明](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/)。每次連線只送出一次登入，等待就緒的時間上限為 35 秒，整段共用同一個期限。原有指令 `sormdc mdc` 的登入上限仍為 25 秒。

## Mac 容器版如何核對

1. [Mac Python 安裝說明](https://docs.python.org/3/using/mac.html)、[Docker Desktop](https://docs.docker.com/desktop/setup/install/mac-install/) 與 [Colima](https://colima.run/docs/configuration/) 分別用於主機工具、虛擬化和 amd64 設定。請按自己的晶片、系統版本與軟體授權選用。
2. [套件檢查](../maclab/sdk.py) 以 [Python zipfile](https://docs.python.org/3.13/library/zipfile.html) 讀取指定檔案。MDC 來自 `MDC報價1151109` 中的 Linux 0.9.14.10，SOR 以 `SorAPI-20231208` 加密目錄中的檔名、大小與校驗值對照本機已解壓的授權檔。四個檔案另有 SHA-256 核對。沒有使用客戶的解壓密碼或交易密碼。
3. 以 Linux x86-64 目標對照 `mdcapi.h`、`mdcs.h`、`mdct.h`、`SorApi.h`。例如此版商品陣列每筆 744 位元組，行情結構內的成交指標位於位移 28，MDC 回呼表 56 位元組，SOR 回呼表 64 位元組。[最小介面](../maclab/abi.py) 只讀取課程所需欄位，維持 [ctypes 回呼](https://docs.python.org/3.13/library/ctypes.html) 的生命週期。其他版本需重新檢查。
4. [容器啟動器](../maclab/container.py) 使用[指定摘要的映像](https://docs.docker.com/reference/cli/docker/image/pull/)、[本機 Docker context](https://docs.docker.com/engine/manage-resources/contexts/) 和 [tmpfs](https://docs.docker.com/engine/storage/tmpfs/)。不把 SDK 建進映像，不掛載 Mac 資料夾，沒有對外開放連接埠。容器的暫存空間可能由系統交換至磁碟，仍需使用可信任的私人裝置。`prepare` 會下載映像，`doctor`、`probe` 的容器禁網。`maclab` 的 `mdc`、`sor`、`both` 及 `bars` 的 `history`、`follow` 啟用容器網路。正常離開會移除專用容器，異常中斷時另有 30 分鐘的容器生命週期上限。

## 歷史與即時分 K 的核對依據

1. [永豐期貨 MDC 報價套件](https://www.spf.com.tw/upload/sinopac/spfDownloadContent/1a1bf41478b000008247.zip)內的開發技術文件 0.9.14.9，第 5.4、5.5 節說明歷史查詢與即時歷史。第 7.19、7.20、7.26 節列出回覆類型、狀態旗標與時區。第 8.14、8.17、8.18 節核對查詢、分 K 與回覆結構。第 9.1.7、9.2 節確認請求、解訂閱與回呼。若下載網址已換版，從[官方入口](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)重新核對。
2. [PySor 套件](https://www.spf.com.tw/upload/sinopac/spfDownloadContent/19b2124528a0000057f1.zip)內的 `PyMdcApiC.py` 與 Linux 版 `mdcs.h`、`mdct.h`、`mdcapi.h` 是兩套宣告。Windows MDC 0.9.14.8 的請求結構為 100 位元組，Linux 0.9.14.10 含排序與筆數欄位，為 104 位元組。兩者 64 位元回覆結構為 28 位元組，分 K 為 100 位元組。[程式](../bars/native.py)也檢查欄位位移。國際歸線結束標籤依 `mdcs.h` 的 `Mdcs_DM_International` 定義換算。
3. 教材限定 TAIFEX 單一有效契約、台北時間及一分 K。查詢使用 `DockValue=1`，不依賴服務端支援任意 N 分鐘。有限查詢在時間及跨度允許時，把結束標籤往後擴一分鐘，略過明確多出的邊界列與末端未確認收盤列，再檢查原區間。這是教材的邊界處理，實際服務的起訖、回補與權限需由學員核對。5、15 分重組、24 小時查詢上限和缺口判斷都是教材選擇。
4. [Python sqlite3](https://docs.python.org/3.13/library/sqlite3.html)、[SQLite 交易](https://www.sqlite.org/lang_transaction.html)與[日期時間函式](https://www.sqlite.org/lang_datefunc.html)用於核對批次提交、唯讀查詢、時間儲存與顯示。透過[本機品質核對](review.md)檢查缺口與重組。

## 策略、成交與成本的依據

1. 依期交所[臺股期貨 TX](https://www.taifex.com.tw/cht/2/tX)與[小型臺指期貨 MTX](https://www.taifex.com.tw/cht/2/mTX)的契約規格核對乘數與最小升降單位。交易所的商品代號、MDC 商品根與完整月份合約分別核對。
2. [期交所費率表](https://www.taifex.com.tw/cht/4/feeSchedules?menuid1=05)、[期貨交易問答](https://www.taifex.com.tw/cht/9/futuresQA)與[永豐期貨說明](https://www.spf.com.tw/question/list15e269252dc00000799fdd68c83f3890.html)用於核對股價類期貨的估稅基礎及手續費約定。示範手續費、滑價、逐腿取整與本金均為本課的設定。
3. 參考 Backtrader 的[訂單執行時序](https://www.backtrader.com/docu/order-creation-execution/order-creation-execution/)及[滑價選項](https://www.backtrader.com/docu/slippage/slippage/)比較次棒執行、固定滑價與價位邊界。本課使用自寫的[模擬帳本](../paper/engine.py)，沒有安裝該套件，也未逐一複製其設定。
4. [即時模擬](../paper/stream.py)使用上列 MDC `history_response` 旗標、時間與累計量。同批不成交、等待量增、逾時 10 秒和一分鐘有效期為教學規則，不能推定交易所撮合結果。私人行情和衍生明細的使用與散布應遵守授權條款。

## 風控與資金管理的依據

1. [CME Group 部位規模](https://www.cmegroup.com/education/courses/trade-and-risk-management/proper-position-size)及[風險管理與交易計畫](https://www.cmegroup.com/education/courses/building-a-trade-plan/risk-management-and-your-trade-plan)將停損距離、每筆風險、槓桿和每日虧損列為不同的決策。第 21 課把這些概念換算為新臺幣整數口，另考慮手續費、估稅、滑價和可選的保證金限制。比例及金額都是教學設定。
2. [期交所保證金一覽表](https://www.taifex.com.tw/cht/5/indexMarging)供學員確認期間及商品。[盤後交易介紹](https://www.taifex.com.tw/cht/4/aHIntroduction)與 TX、MTX 契約規格用於理解夜盤。台北 15:00 是教材固定的模擬分界，沒有替代交易所的營業日曆或結算制度。
3. [Investor.gov 觸發價與執行價說明](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins-15)屬美股投資人教育，只用來說明兩種價格可能不同。另參照 [Backtrader 的移動停損說明](https://www.backtrader.com/docu/order-creation-execution/trail/stoptrail/)理解只朝有利方向調整的原則。這些資料不代表 MDC、SOR 或臺灣市場的委託規格。
4. 同棒雙觸採防守線、次棒生效的移動線、風控出場當根不安排再進場、即時以新增量的觀察價出場，都是[本課模擬模型](../paper/risk.py)的選擇。單元測試在隔離環境驗證多空、跳空、手續費、跨午夜、同一條訂閱與日損鎖定。沒有真實撮合。

## 參數搜尋、Walk Forward 與過度擬合

1. [CFA Institute，Backtesting and Simulation](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/backtesting-and-simulation) 說明依時間向前推進的回測，以及前視與存活偏誤。[第 25 課](split.md)將當輪訓練、隔離與評估分開。若只挑今天仍能取得資料的合約，回測母體也可能有選擇偏誤。
2. [Forecasting: Principles and Practice，時間序列交叉驗證](https://otexts.com/fpp3/tscv.html) 用逐步移動的預測起點評估未來資料。[scikit-learn 的 TimeSeriesSplit](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html) 列出測試長度、訓練上限和 gap 的意義。本課自行用標準函式庫實作[定長切窗](../study/design.py)，額外保留最後一段。不需安裝 scikit-learn。
3. [QuantConnect 的 Walk Forward Optimization](https://www.quantconnect.com/docs/v2/writing-algorithms/optimization/walk-forward-optimization) 討論最近資料、重選頻率與過度擬合間的取捨。[第 26 課](walk.md)讓重選步長等於測試長度，方便逐輪對帳。真實研究需要另行處理成交、滾倉與流動性。
4. [scikit-learn 的資料洩漏說明](https://scikit-learn.org/stable/common_pitfalls) 提醒前處理與模型選擇應限於訓練集。[分開選參和評估的交叉驗證案例](https://scikit-learn.org/stable/auto_examples/model_selection/plot_nested_cross_validation_iris.html) 說明用同一份結果選模型兼報成績的風險。金融序列採時間順序，未套用此分類案例的切分器。
5. Bailey、Borwein、López de Prado 與 Zhu 的 [The Probability of Backtest Overfitting（PDF）](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) 討論大量歷史試驗與樣本外表現下滑的風險。[第 27 課](audit.md)保留全部嘗試、相鄰參數分數和獨立最終驗證，沒有實作論文中的過度擬合機率估計。

共同暖機、每段重新起算、最後一根開盤結束、以淨額減回撤選參和 512 組上限，都是本課為便於手算而作的設計選擇。教學程式以隔離測試檢查當輪排名與未來資料的隔離。自訂策略仍須自行查核其資料依賴。

## 如何判斷驗證到哪一層

| 層次 | 本專案提供的證據 | 仍需另行驗證 |
| --- | --- | --- |
| 官方下載 | 可重查的公開入口、取樣版本和檔案結構 | 當前帳戶授權與元件相容性 |
| 回呼 | 開發端介面測試 使用兩份官方型別宣告，替換 DLL 呼叫並餵入模擬事件 | 真實服務的時序與個別欄位 |
| 原生程式庫 | [Windows 測試紀錄](https://github.com/billiswen-png/sor-mdc-guide/actions/workflows/sdk-smoke.yml) 的 `probe` 只建立和釋放未登入的元件。核對對應提交的執行結果 | 學員電腦上的載入結果與實際登入 |
| Mac Rosetta | [09S 正式連線紀錄](verification.md)涵蓋雙服務登入、盤中更新、歷史分 K、同戶權益和資源釋放。[09T](reconnect.md)另測連線中斷後恢復原契約 | 整日穩定性、其他環境的權限及中斷期間的成交明細 |
| Mac 容器 | [第 9 課](mac.md) 的 Apple Silicon 與 Colima 雙元件禁網試載、[Linux MDC 工作流程](https://github.com/billiswen-png/sor-mdc-guide/actions/workflows/linux-smoke.yml)及開發端介面檢查 | 不同 Intel Mac、Docker Desktop 與個別帳戶的連線授權。公開流程不取得 SOR 解壓密碼 |
| 介面 | 文件、函式宣告和範例程式的對照 | 實際連線時的動態欄位、限流與回應 |
| 教學行為 | 帳務查詢、行情下載與本機計算 | 即時行情完整度、真實帳務數值及正式交易 |

本站沒有提供登入服務，也未把第三方程式庫、手冊原檔、服務端點、實際帳戶或真實行情放入教材。請勿將個人授權元件或回覆上傳到公開專案。

[從第一課開始](setup.md)　·　[核對 SDK](sdk.md)

## 歷史沖銷與對帳依據

[第 11C 課](reconcile.md)依前述授權文件 SOR API V1R6 國外歷史沖銷 `QHOIF` 輸入與輸出表、相符版本的 `SorApi.h` 及本機唯讀驗證，將欄位定義、實際服務行為與課程自訂檢查分開。官方元件和完整表格請向[永豐期貨](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)取得。分段與整月結果可依相同欄位及出現次數交叉核對。平倉日可能跨出查詢段。這無法證明所有帳戶的篩選語意或外部對帳結果。

參照[永豐期貨國外期貨交易說明](https://www.spf.com.tw/sinopacSPF/transaction/page.do?id=20170526220625924000000000000193)核對原幣和換匯。教材不設定換匯價，`Decimal` 及 UTF-8 CSV 處理見 [Python 十進位數](https://docs.python.org/3/library/decimal.html)與 [CSV](https://docs.python.org/3/library/csv.html)。分段上限、批次保護、重複列暫停合計、差額欄位和本機 CSV 欄序均為教材設計。

## 對帳單與逐筆核對

- 永豐期貨[電子對帳單約定說明](https://www.spf.com.tw/upload/sinopac/spfDownloadContent/17db266b7e500000254e.pdf)與[服務窗口](https://www.spf.com.tw/contactUs/list.html)可用來確認收件方式與可取得的帳務明細。各系統的欄名、工作表與版本須對照手上的原件。
- [Microsoft Excel 日期系統](https://support.microsoft.com/zh-tw/excel/change-the-date-system-format-or-two-digit-year-interpretation)說明 1900 與 1904 日期序號差異。[檔案讀取程式](../reconcile/reader.py)直接讀取本機純值與日期設定，不執行試算表公式。
- [逐筆配對程式](../reconcile/matching.py)將日期、商品、成交條件與金額分開檢查，差額方向與審核標記由教材定義。所有金額逐幣別計算。公開檢查畫面取自登入後的 QHOIF 核算狀態，沒有使用獨立帳單，亦不代表所有帳單版型都經過驗證。
