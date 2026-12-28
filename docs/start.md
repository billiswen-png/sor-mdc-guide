# 00　我該從哪裡開始？

先看自己手上有什麼，再挑要完成的第一個動作。這份教材不要求你先申請交易權限。只做課堂練習，下載教材就能開始。

| 我目前有… | 先做這件事 | 怎麼知道做對了 |
| --- | --- | --- |
| 只有 Python 或瀏覽器 | [第 1 課離線練習](setup.md)，或直接開[合成 K 線圖](https://billiswen-png.github.io/sor-mdc-guide/chart.html) | 不必登入，就能重播行情、回報及換分 |
| Windows 與 PySor 原始 ZIP | [第 6 課](connect.md)先做 `check` 和 `probe` | 檔案版本符合，原生元件可建立與釋放 |
| 有國外空表或日期跨期 | [第 11B 課](diagnose.md)重播十組合成結果 | 看懂 `ZERO_ROWS`、`ACCESS_HINT`、`DATE_REVIEW`，核對私人報表 |
| 要查國外權益、部位或沖銷 | [第 11A 課](foreign.md)用合成回覆先練習 | 明確選擇一項作業與國外帳戶。`QBalF` 選幣別，`QHOIF` 選日期 |
| 手上有 API 名稱、欄位或錯誤碼 | [搜尋指令](reference.md)與[兩平台選單](commands.md) | 辨認[行情回呼](mdcapi.md)、[帳務作業](sorapi.md)和[可用範圍](coverage.md) |
| Mac 與 MDC 或 SorAPI 的 Linux 元件 | [第 9 課](mac.md)準備本機容器，只試載手上的服務 | 確認為 Linux amd64，在禁網環境看到 `PROBE OK` |
| 僅有 API Key 與 Secret Key | [看 Shioaji 申請與測試說明](application.md)，再確認自己辦的是哪項服務 | 能說明金鑰用途，知道到哪裡查同一個期貨帳號的測試狀態 |
| 已經完成第 14 課 | [第 15 課研究報告實作](review.md) | 用合成資料核對收盤數，能說明報告的限制與成本 |
| 想學回測、模擬成交 | [第 16 課寫策略](strategy.md)，先看[合成報告](https://billiswen-png.github.io/sor-mdc-guide/example.html) | 不需要帳戶即可比較兩種成交價格。已有 MDC 授權再接即時更新 |
| 想加入風控 | [第 20 課](stops.md)、[試算口數](sizing.md) | 先看[風控前後比較](https://billiswen-png.github.io/sor-mdc-guide/risk-example.html)，再做單日虧損練習 |
| 想看參數換到下個時段是否有效 | [第 24 課](optimize.md)、[切窗練習](walk.md) | 比較[原策略、固定參數和重選](https://billiswen-png.github.io/sor-mdc-guide/study-example.html)的樣本外成績 |

## 登入前先分清三件事

1. **簽署與測試紀錄。** 到[永豐期貨 API 簽署頁](https://www.sinotrade.com.tw/newweb/signCenter/F_openApi/)查看本人適用的文件與測試狀態。請依實際簽署中心畫面及券商通知核對。課程測試不會替你完成券商審核。
2. **使用哪一套介面。** Shioaji 用金鑰登入。這份手冊的 Windows PySor 與 Mac Linux 介面使用券商核發的服務連線資料。請勿把 API Key 當作 MDC 密碼，也不要把 SOR 資料貼進其他套件。
3. **你要讀取什麼。** MDC 供行情，SOR 供本教材的唯讀帳務查詢。即時行情、歷史分鐘資料、即時歷史及帳務可能各有授權。先確認要做的項目，缺哪一項就停在那一步。

## 帶著這份清單向券商確認

在[永豐期貨聯絡窗口](https://www.spf.com.tw/contactUs/list.html)說明平台與用途。以下文字可以直接改寫。請勿傳送密碼、金鑰、簡訊驗證碼或憑證。

> 我使用 Windows x64 的 PySor，或 Mac 上的 Linux amd64 元件，想唯讀查詢 TAIFEX 即時行情、歷史一分 K、接續即時分 K，另需查國內權益、未平倉，以及國外期權權益、部位和沖銷。請協助確認適用的申請、聲明與測試方式，既有測試紀錄是否適用，以及可用的版本、服務環境、資料權限、使用限制與安全取得連線設定的管道。

只練行情可以刪除帳務需求。Mac 若需查 SOR，再確認應用程式識別資料及授權解壓方式。若尚未取得授權，仍可完成離線部分。

## 每日合計不超過 1,000 次

這是課程暫行上限。登入前請先看[每日用量與離線試算](usage.md)。Windows 與 Mac 的新版教材各自在主機計數，其他電腦和程式不會自動合併。已達上限請改做合成練習。

## 從學習目標選課

| 目標 | Windows | Mac | 過關證據 |
| --- | --- | --- | --- |
| 即時行情 | [07](quotes.md) | [10](macquotes.md) | 主檔已核對，能區分初始快照與後續有效更新 |
| 唯讀帳務 | [08](ledger.md) | [11](macledger.md) | 帳戶與查詢回覆相符，分得出零與未知 |
| 建立 K 線 | [12 歷史](history.md) | [12 歷史](history.md) | 接著做 [13 儲存](candles.md)、[14 即時更新](follow.md)，保留未確認的棒 |
| 解讀報告 | [15 專題](review.md) | [15 專題](review.md) | 分清資料品質、模擬結果與真實成交 |
| 策略實驗 | [16 寫策略](strategy.md) | [16 寫策略](strategy.md) | 從[回測](backtest.md)到[即時模擬](paper.md)，用[績效報告](performance.md)核對成交和費用 |
| 風控與資金 | [20 保護線](stops.md) | [20 保護線](stops.md) | 依[單口風險](sizing.md)算口數，核對[日損限制](daily.md)和[前後差額](compare.md) |
| 最佳化與驗證 | [24 參數搜尋](optimize.md) | [24 參數搜尋](optimize.md) | 用 [MDC 檔案切樣本](split.md)，跑[滾動驗證](walk.md)，再查[過度擬合](audit.md) |

**課堂界線**　不用提供登入資料、授權畫面或帳務截圖，只交合成案例和判讀。範例沒有送單功能。

[開始離線實作](setup.md)　·　[查核申請步驟](application.md)　·　[核對官方發行包](sdk.md)
