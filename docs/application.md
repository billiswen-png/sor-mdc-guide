# 申請與測試　Shioaji 怎麼查進度？

如果你拿到的是 API Key 和 Secret Key，先看這一頁。如果你的目標是跑 `python -m live`、`python3 -m maclab` 或 `python -m bars`，請先回[第 00 課](start.md)核對服務。這三個教材程式都不接收 Shioaji 金鑰。

**本頁只教你辨認流程和查核狀態。** 不會連線、蒐集金鑰、替你簽署或執行模擬及正式委託。沒有金鑰也能學習。

## 1. 確認帳戶、簽署與聲明

1. 在自己的瀏覽器開啟[永豐金簽署中心](https://www.sinotrade.com.tw/newweb/signCenter/signCenterIndex/)，確認網域與登入帳戶。選「期貨類」，先找出要核對的期貨帳號。
2. 閱讀[期貨 API 使用同意書](https://www.sinotrade.com.tw/newweb/signCenter/F_openApi/)。如果是新申請，請由申請人依頁面指示完成「API 期貨下單簽署」及適用的「API 程式來源聲明」。依自己的程式來源和實際情形填寫。畫面或資格不同時，向[券商](https://www.spf.com.tw/contactUs/list.html)確認。
3. 期貨與證券分開核對。依 [Shioaji 條款簽署與測試](https://sinotrade.github.io/zh/tutor/prepare/terms/)，簽署時間要早於測試時間。已完成其中一項，仍須核對其他欄位。

## 2. 分清金鑰與程式庫

Shioaji 使用者在[理財網 API 管理頁](https://www.sinotrade.com.tw/newweb/PythonAPIKey/)建立金鑰時，請由帳戶持有人完成雙因子驗證、選定帳戶、設定名稱、有效期、用途與 IP 限制。行情、帳務、交易與正式環境分屬不同權限。請按實際用途設定。只閱讀本課或做離線練習，無須開啟交易或正式環境權限。

依[金鑰與憑證官方說明](https://sinotrade.github.io/zh/tutor/prepare/token/)，Secret Key 只在建立成功時提供。請將金鑰存放在自己管理的安全位置。不要貼入教學網頁、公開程式碼、通訊軟體或投影片。

| 平台 | 若在學習 Shioaji | 若要做本手冊的 SOR／MDC 實作 |
| --- | --- | --- |
| Windows | [官方環境設定](https://sinotrade.github.io/zh/env_setup/)的 Windows 分頁，另建獨立 Python 專案 | [第 6 課](connect.md)使用 PySor 與 Windows x64 Python |
| Mac | [官方環境設定](https://sinotrade.github.io/zh/env_setup/)的 Linux 與 macOS 分頁，另建獨立 Python 專案 | 用 [Rosetta](rosetta.md) 或[容器](mac.md)試載 Linux x86-64 SDK |

兩套環境可以分開保留。裝好 Shioaji、取得金鑰，或看見 Python 的 `>>>`，都還無法證明 PySor／Linux 元件可用。

## 3. 看懂官方測試進度

| 你看到的訊息 | 它能證明什麼 | 下一個核對點 |
| --- | --- | --- |
| 模擬登入後，`api.futopt_account is not None` 顯示 `True` | 程式取得預設期貨帳戶物件 | 確認帳戶選擇正確，另查測試紀錄 |
| `PendingSubmit`、`Submitted`、`Failed` | 分別表示傳送中、已送出、失敗 | 這是委託流程訊息，無法單憑它判定審核通過或成交 |
| 簽署中心同一帳戶列顯示「已測試」 | 該列記錄了測試狀態 | 另核對「簽署與否」及「聲明書」是否符合該帳戶要求 |
| 本教材 `PROBE OK` | 本機 SDK可試載和釋放 | 連線授權、服務登入及訂閱結果分開核對 |

**這裡停在狀態判讀。** 官方 Shioaji 的完整測試報告涵蓋模擬登入與模擬委託測試。僅登入還沒完成整份測試。本教材沒有委託步驟或可執行的送單程式。申請確實需要該環節時，請由帳戶持有人依[官方最新程序](https://sinotrade.github.io/zh/tutor/prepare/terms/)及券商指示另行處理。

### 服務時間與更新延遲

依 2026 年 12 月 28 日查閱的官方說明，Shioaji 測試報告服務時段為週一至週五 08:00–20:00，其中 18:00–20:00 限台灣 IP。文件列出版本至少 1.2、測試委託間隔至少一秒，以及審核約需五分鐘。這些是測試報告服務的條件，和交易所交易時間、MDC 行情時段不同。操作當天請再查[官方說明](https://sinotrade.github.io/zh/tutor/prepare/terms/)。

若舊紀錄未更新，核對簽署先後、帳戶類別、同一帳號及服務時段。不要靠反覆登入或重送來驗證。已辦過 Shioaji 的學員，請另向券商確認該紀錄對自己要用的 SOR／MDC 環境是否適用。

## 4. 試算主動查詢次數

**課程暫定每天合計最多 1,000 次。** 先到[每日用量試算](usage.md)估算，再安排練習。每輪 6 次、每 5 秒一輪，即使只跑 15 分鐘也有 1,080 次，已經超額。這是反例，請勿實際執行。

請另查 [Shioaji 使用限制](https://sinotrade.github.io/zh/tutor/limit/)。短時間請求頻率、每日次數、流量和連線數是不同項目。安裝 Shioaji 或執行其他程式不會自動連到本教材的計數檔。SOR 與 MDC 的實際電文計算方式另向券商核對。盤中行情優先用訂閱，帳務按需要查詢。

[回到課前分流](start.md)　·　[Windows](connect.md)　·　[Mac](mac.md)　·　[資料來源](sources.md)
