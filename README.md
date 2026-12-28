# SOR 與 MDC 串接實作

**[開啟互動手冊](https://billiswen-png.github.io/sor-mdc-guide/)**　·　[下載離線手冊與練習 ZIP](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)　·　[教師備課](docs/teaching.md)　·　[核對版本與來源](docs/sources.md)

從一個問題開始。畫面上有報價，送出的請求也收到確認，現在到底成交了幾口？用 18 個模擬事件，分開追蹤 MDC 行情、SOR 帳務和委託回報。最後親手做一個斷線後會標示資料失效的監看程式。

本專案是永豐期貨 SOR／MDC 的**非官方繁體中文教材**。Python 練習使用合成資料，不讀取帳密、不載入券商元件、不連線、不送單。網頁和終端機共用同一組案例。

> **請先看這裡**　官網 [PySor 下載包](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html) 的 `PySorConsole.py` 含有委託呼叫。請勿用它測試登入。第一次練習只需下載本頁的練習 ZIP。

下載後請先完整解壓，雙擊 `handbook/index.html` 即可離線閱讀和重播。用 Git clone 或 GitHub 的 Code → Download ZIP 取得的是[原始碼](https://github.com/billiswen-png/sor-mdc-guide/archive/refs/heads/main.zip)，可直接跑 Python 並閱讀 Markdown。

## 五分鐘跑完第一輪

解壓縮，進到看得到 `monitor.py` 的資料夾。需要 Python 3.11 以上版本，練習不需要 pip 安裝任何套件。Windows 可將下列 `python3` 改為 `py -3`。

```bash
python3 -m lab all
python3 monitor.py
python3 -m unittest discover -s tests
```

第一行指令會列出三段示範。第二行的最後一列應為 `STALE | UNKNOWN | RECONCILE | 1`。斷線前已確認 1 口成交，斷線後尚無法判定委託現況。第三行最後應顯示 `OK`。

## 選擇起點

| 章節 | 你會親手完成 | 通過條件 |
| --- | --- | --- |
| [01　環境建置](docs/setup.md) | 安裝 Python、解壓、跑第一次測試 | 看見 `OFFLINE` 與 `OK` |
| [02　MDC 行情](docs/mdc.md) | 核對商品、配對快照、判讀訂閱更新 | 首筆快照不計成交，總量增加後記 1 次更新 |
| [03　SOR 帳務](docs/sor.md) | 建立唯讀查詢、按欄名解析結果 | 區分明確的零、缺表和錯配 |
| [04　委託與回報](docs/reports.md) | 追蹤請求、成交和斷線回補 | 同一筆成交重播兩次只計一次 |
| [05　整合驗收](docs/integration.md) | 組合三條資料流，模擬連線中斷 | 三欄各自更新，保留最後確認的成交數 |

已經有券商套件的讀者，可從 [SDK 介面對照與唯讀建置](docs/sdk.md) 開始，再查 [錯誤排除表](docs/troubleshooting.md)。每一章都有可重跑的操作、預期結果和失敗案例。

## 資料流與程式位置

```text
行情主檔 → 單次快照 → 訂閱回呼 → Feed          ┐
帳務查詢 → 回覆配對 → 依欄名解析 → Inquiry     ├→ monitor.py
委託確認 → 委託回報 → 成交與回補 → Order       ┘
```

- [模型](lab/model.py) 處理狀態，[欄位轉換](lab/mapping.py) 處理旗標與表格。[重播腳本](lab/scenarios.py) 提供可重現的事件。
- [測試](tests/test_lab.py) 提供成功及失敗案例。[維護指南](CONTRIBUTING.md) 說明如何驗證修改、建置網頁與更新版本。
- 這裡不提供券商帳號、憑證、主機、SDK 或真實行情。使用券商服務前，請核對 [永豐期貨 API 使用同意書](https://www.sinotrade.com.tw/newweb/signCenter/F_openApi/) 與個別授權。本教材只供技術教學。
