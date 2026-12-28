# 功能覆蓋與版本稽核

在 Windows 或 Mac 上，你可以從登入開始，取得期貨快照、訂閱成交、建立分 K，並查詢國內權益、未平倉與[國外七項帳務](foreign.md)。需要核對已實現損益時，接著看[跨月沖銷對帳](statement.md)。本頁列出範例支援的操作與可查閱的 API，實際可用功能依套件版本和帳戶授權而定。

[查 API](reference.md)　·　[查執行指令](commands.md)　·　[套件比對](sdk.md)　·　[來源及版本](sources.md)

## 1. 依問題選擇查核入口

| 學員容易卡住的地方 | 目前的入口 | 範圍與限制 |
| --- | --- | --- |
| 把終端機指令、封裝方法和 C 函式混在一起 | [雙平台選單](commands.md)和[指令速查](reference.md) | 依目的找指令，另外查參數、事件與回傳值 |
| 已連上卻查不到行情 | [MDC 接收流程](mdcapi.md) | 區分就緒、快照、初始化、即時更新、歷史訂閱及各自解除方法 |
| 忽略錯誤和筆數上限 | [SOR 作業與回覆](sorapi.md) | `MSG` 非空時整批保留未知。需確認表格與筆數完整後再採用 |
| 以帳戶清單推論可用作業 | [查詢清單與動態表](sorapi.md) | 九個文件作業均提供查詢程式。表 ID、欄位順序、實際權限登入後逐一確認 |
| 套件升級時只更新版本號 | [宣告比對工具](../reference/check.py) | 先查 ZIP 取樣指紋，再查名稱和參數順序，最後才校驗載入、回呼與帳戶授權 |

[Python API](pythonapi.md)列出可執行的高階方法。下表區分官方 C 介面與 Python 可呼叫的方法。

## 2. 170 筆索引怎麼計算

| 類別 | MDC | SOR | 依據 |
| --- | ---: | ---: | --- |
| 公開 C 介面函式 | 26 | 53 | Linux 版 `mdcapi.h` 及 `SorApi.h`，另比對 Windows 對應函式名稱 |
| 回呼 | 7 | 9 | MDC listener 7 個。SOR 用戶端 8 個，流控物件 1 個 |
| PySor 高階公開方法 | 4 | 5 | `MdcClient` 和 `SorClient`，略過底線開頭的內部方法 |
| 連線狀態 | 12 | 11 | 各自的狀態列舉。起始常數與別名不重複計 |
| 函式結果 | 13 | 0 | 只計 `Mdca_Result`，不包含任何伺服端回覆內的業務錯誤碼 |
| 作業／結果格式 | 0 | 10 | 九個查詢加一份只有結果欄的商品資訊表 |
| 訊息類別 | 0 | 4 | `0x80`、`0x81`、`0x83`、`0x84` |
| 動態期權表名 | 0 | 16 | `REQ` 六個、`RPT` 六個、`ORD` 兩個、`DDS` 兩個 |
| 合計 | 62 | 108 | 每筆只計入一個類別 |

**分母是這版列出的公開介面。** 並未把 DLL 的所有匯出符號當成文件承諾。Windows SorApi.dll 的九個 `_B` 後綴符號不在本次 C 標頭公開清單。內部輔助、其他語言多載、FIX／Socket、第三方軟體快捷鍵、簽章與憑證機制不列入。登入表格也無法列舉所有後端服務。數量不等於可發出的電文數或已核准的作業數。

## 3. 技術文件和可執行功能的邊界

| 功能 | 目前教學程式 | 需要另外確認 |
| --- | --- | --- |
| 主檔、快照、成交訂閱 | 選擇一個 TAIFEX 月份合約，先取得基準再讀更新 | 其他市場、Depth、持續維護主檔和自動換月僅供參考 |
| 歷史資料 | 一分 K、回補後即時更新，離線重組 5／15 分 K | 服務保留期、回覆是否截斷、可見商品及交易日範圍 |
| 帳務 | 國內 `QBal` 用 NTX、`QINV` 用彙整。[國外七項](foreign.md)各自查詢，有[空表及跨期排查](diagnose.md)與解析驗證 | 每個帳戶的國外作業、幣別、日期區間及子帳識別仍須核對。國內明細及 `QmgCommInfo` 未開放 |
| 委託、回補與帳密異動 | [回報狀態核對](reports.md)及名稱辨識 | 未提供實際下單、改刪單、實際回補、變更密碼或任意電文入口 |
| 逐筆對帳 | [國外沖銷與帳單](statement.md)使用本機 CSV 或 XLSX，支援跨月及多批次 | 需自行確認帳單來源和日期口徑。不能用彙總數取代逐筆明細 |
| 用量 | 主機按台北日期預留。離線搜尋、測試及比對 0 次 | 外部程式、其他主機及券商計法不同。[合計上限與外部用量](usage.md) |

## 4. 如何自行重作版本稽核

**第一步，拿到正確檔案。** 從[永豐期貨下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)找 PySor、SorAPI-20231208 和 MDC報價1151109。先照 [SDK 核對](sdk.md)執行 `lab check-sdk`。MDC 的原生標頭在套件內的 Linux 壓縮檔中，SOR 使用合法解壓的 `SorApi.h`。不能取得授權時可單獨檢查已有的檔案。

**第二步，對照宣告。** 下列路徑假設原始 PySor ZIP 放 Downloads，兩份已解壓標頭放在個人 `sor-mdc-sdk` 目錄。每個旗標可單獨使用。程式只讀靜態文字，沒有匯入 PySor 或執行券商程式。

### Windows PowerShell

```powershell
py -3.13 -m reference.check --pysor "$HOME\Downloads\PySor.zip"
py -3.13 -m reference.check --mdc "$HOME\sor-mdc-sdk\mdcapi.h" --sor "$HOME\sor-mdc-sdk\SorApi.h"
```

### Mac 終端機

```bash
python3 -m reference.check --pysor "$HOME/Downloads/PySor.zip"
python3 -m reference.check --mdc "$HOME/sor-mdc-sdk/mdcapi.h" --sor "$HOME/sor-mdc-sdk/SorApi.h"
```

這版預期 `PYSOR MATCH 9`、`MDC MATCH 33`、`SOR MATCH 62`。後兩個數字只合計函式與回呼。Windows 高階方法比對類別與方法名稱、參數順序、同步或非同步。C 介面比對識別字、參數名稱及順序與回傳型別，未比對參數的完整型別、指標生命週期、巨集展開、結構布局或呼叫慣例。`REVIEW` 時保留舊版，逐一核對增刪和變更。

**第三步，分開驗收。** 依序檢查平台位元、動態載入、帳戶登入、必要的單項唯讀功能。前一步通過不保證下一步。介面測試無法證明真實行情連續、券商權限或金額正確。

## 5. 維護架構

- [宣告基準](../reference/signatures.py)僅列識別字、參數順序及結果類別，不含供應商程式。介面語意分放 [MDC](../reference/mdc.py)、[SOR](../reference/sor.py)、[作業與表格](../reference/topics.py)。
- [索引](../reference/catalog.py)提供命令列和網站共用的資料。平台的實際呼叫則留在 [live](../live/sor.py)、[maclab](../maclab/abi.py)、[bars](../bars/native.py)。新增說明不會打開任何交易功能。
- 新版發布前以自動測試確認覆蓋數、禁用入口、跨平台指令和計數。只提交原創說明和程式碼，SDK、登入原文、帳戶資訊與個人檔案都留在本機。
