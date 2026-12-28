# 資料來源與版本邊界

教材核對日為 **2026-12-28**。以下記錄可重查的依據。外部網站可能換版，應先比對手上的發行包，再使用對應的技術文件。

## 公開入口

| 來源 | 用來確認什麼 |
| --- | --- |
| [永豐期貨下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html) | 於網站內搜尋 PySor、SorAPI、MDC報價，取得個別原始 ZIP |
| [永豐期貨 API 電子交易風險預告書暨使用同意書](https://www.sinotrade.com.tw/newweb/signCenter/F_openApi/) | 理解帳密、委託確認、行情使用及散布限制 |
| [永豐期貨聯絡窗口](https://www.spf.com.tw/contactUs/list.html) | 確認個人資格、應用環境、測試流程和元件版本 |
| [MDC 產品及支援平台](https://www.x-uc.com/mdc/) | 原廠公開列出的 Linux 與 Windows 平台，特定架構另行確認 |
| [永豐期貨 Python SOR API 介紹影片](https://www.youtube.com/watch?v=5zih4d27EDw) | 入門背景。請以個別發行包核對實際方法 |
| [Python 下載](https://www.python.org/downloads/) 與 [venv 說明](https://docs.python.org/zh-tw/3/library/venv.html) | 安裝及隔離教學環境 |

## 介面查核路線

- **MDC**　官網 `MDC報價1151109` 內的套件標籤為 `0.9.14.10`，隨附《Market Data Center Api 開發技術文件》的封面版本為 `0.9.14.9`。重點章節為第 5 節的服務流程、第 7.2–7.4 節的狀態與回傳值、第 7.17 節的成交欄位旗標、第 8 節的資料結構、第 9.1–9.2 節的 C 函式及回呼。另核對對應 Linux 版 `mdcapi.h`、`mdcs.h` 的介面名稱。
- **PySor**　閱讀官網樣本 `PyMdcClient.py`、`PyMdcApiC.py`、`PyMdcQuote.py`、`PySorClient.py`、`PySorApiC.py` 與 `PySorConsole.py`。核對封裝方法、回呼分流、作業查詢、登入後回補及範例中的送單呼叫。檢查 DLL 檔頭，未執行套件。
- **SOR**　官網 `SorAPI-20231208` 僅核對原始 ZIP 目錄與檔案指紋。部分內容加密，請向供應商取得授權。介面另以既有 C# V1R6 參考文件、`SorApi.h`、PySor 範例及既有應用程式交叉核對。取得授權的讀者可查閱連線事件、作業查詢、回補、國內外期權回報各節。不同環境的動態表格可能不同。
- **版本比對**　[比對工具](../lab/sdk.py) 保存三份原始 ZIP 的取樣指紋。這些值方便辨認教材版本，不是官方安全認證。套件換版時應重新審查，不能只更新指紋。

## 如何判斷驗證到哪一層

| 層次 | 本專案提供的證據 | 仍需另行驗證 |
| --- | --- | --- |
| 官方下載 | 可重查的公開入口、取樣版本和檔案結構 | 當前帳戶授權與元件相容性 |
| 介面 | 文件、函式宣告和範例程式的對照 | 實際連線時的動態欄位、限流與回應 |
| 教學行為 | 合成事件、程式範例、離線測試 | 即時行情完整度、真實帳務數值及正式交易 |

本站沒有提供登入服務，也未把第三方程式庫、手冊原檔、服務端點、實際帳戶或真實行情放入教材。請勿將個人授權元件或回覆上傳到公開專案。

[從第一課開始](setup.md)　·　[核對 SDK](sdk.md)
