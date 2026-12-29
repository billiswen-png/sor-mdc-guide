# 00　從自己的授權開始

**第一次安裝**　從 [01A　用 pip 安裝](install.md)開始，檢查通過後可用[同一組指令](terminal.md)在 Windows 或 Mac 看行情、查帳務及製作報表。

先選擇這次想完成的任務。初次串接請先核對平台與服務權限。已有行情或沖銷資料的學員，可以直接從本機分析與對帳開始。

| 我的目標 | 起點 | 驗收 |
| --- | --- | --- |
| 斷線後繼續觀察同一個 TXF 月份 | [MDC 斷線與恢復訂閱](reconnect.md) | 分辨正常登出、斷線和已恢復，檢查新成交與用量 |
| 盤中斷線後自動補齊一分 K | [日盤監測與分 K 回補](day.md) | 分辨實際恢復與歷史補齊，檢查缺口和重複量 |
| 在 M 系列 Mac 檢查整套連線 | [Rosetta 安裝](rosetta.md) → [唯讀實測](verification.md) | 登入兩項服務、確認成交更新、核對分 K 和同戶權益 |
| 在 Python 使用 SOR 與 MDC | [安裝](install.md) → [Python API](pythonapi.md) | 同一次登入內取回行情或查詢選定帳戶 |
| Windows x64 首次串接 | [準備 Python](setup.md) → [第 6 課](connect.md) | 正式套件與原生試載通過 |
| M 系列 Mac | [Apple Silicon 安裝](rosetta.md) → [唯讀操作](terminal.md) | Rosetta 試載通過 |
| Mac 容器環境 | [準備 Python](setup.md) → [第 9 課](mac.md) | 本機 Linux amd64 容器通過試載 |
| 看國外權益和部位 | [七項查詢](foreign.md) → [空表排查](diagnose.md) | 確認同一帳戶、幣別及報表日期 |
| 下載沖銷、對帳 | [第 11C 課](reconcile.md) | 零列、重複與跨段有標記，按原幣核對 |
| 用 CSV 或 Excel 逐筆對帳 | [匯入與配對](statement.md) → [報告與差異排查](exceptions.md) | 從差異欄回查雙方列號及跨月日期 |
| 研究行情與策略 | [下載歷史](history.md) → [品質檢查](review.md) → [回測](backtest.md) | 每一根可回查個人行情庫 |
| 模擬交易及滾動驗證 | [即時模擬](paper.md) → [風控](stops.md) → [驗證](optimize.md) | 模擬成交另存，保留最終樣本 |
| 查 API 名稱 | [指令索引](reference.md) → [雙平台命令](commands.md) | 確認是否支援直接執行 |

## 登入前先分清三件事

1. **簽署與測試紀錄。** 到[永豐期貨 API 簽署頁](https://www.sinotrade.com.tw/newweb/signCenter/F_openApi/)查看適用的文件與測試狀態。請依實際簽署中心畫面及券商通知核對。課程測試不會替你完成券商審核。
2. **使用哪一套介面。** Shioaji 用金鑰登入。這份手冊的 Windows PySor 與 Mac Linux 介面使用券商核發的服務連線資料。請勿把 API Key 當作 MDC 密碼，也不要把 SOR 資料貼進其他套件。
3. **你要讀取什麼。** MDC 供行情，SOR 供本教材的唯讀帳務查詢。即時行情、歷史分鐘資料、即時歷史及帳務可能各有授權。先確認要做的項目，缺哪一項就停在那一步。

## 帶著這份清單向券商確認

在[永豐期貨聯絡窗口](https://www.spf.com.tw/contactUs/list.html)說明平台與用途。以下文字可以直接改寫。請勿傳送密碼、金鑰、簡訊驗證碼或憑證。

> 我使用 Windows x64 的 PySor，或 Mac 上的 Linux amd64 元件，想唯讀查詢 TAIFEX 即時行情、歷史一分 K、接續即時分 K，另需查國內權益、未平倉，以及國外期權權益、部位和沖銷。請協助確認適用的申請、聲明與測試方式，既有測試紀錄是否適用，以及可用的版本、服務環境、資料權限、使用限制與安全取得連線設定的管道。

只練行情可以刪除帳務需求。Mac 若需查 SOR，再確認應用程式識別資料及授權解壓方式。若尚未取得授權，仍可完成離線部分。

## 每日合計不超過 1,000 次

這是課程暫行上限。登入前請先看[每日用量與離線試算](usage.md)。Windows 與 Mac 各自在主機計數，其他電腦和程式不會自動合併。達上限時只使用已下載的本機資料。

[準備環境](setup.md)　·　[介面申請](application.md)　·　[來源核對](sources.md)
