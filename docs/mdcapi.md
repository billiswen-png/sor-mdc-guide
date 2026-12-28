# MDC 函式與回呼

**如何知道訂閱真的開始了？** 依序確認連線就緒、主檔有目標合約、一次快照配對成功、訂閱初始化、有效即時更新。只收到前面四項時，請保留「已初始化，未確認新成交」的結論。

[查 26 個函式及 7 個回呼](reference.md)　·　[兩平台指令](commands.md)　·　[版本依據](coverage.md)

## 1. 先看回傳型別

`mdca_` 開頭的是此版公開函式。`mdcal_` 開頭的是回呼型別。`mdca_listener` 需按相符版本設定，再交給 `mdca_connection_create`。表中的 `handle` 是這一次連線的識別，`rid` 是這一次請求的識別。不同種類的事件要用不同方式配對。

| 原生回傳 | 例子 | 正確判讀 |
| --- | --- | --- |
| `Mdct_Bool` | `mdca_initial`、`mdca_terminal` | 檢查布林成敗 |
| `Mdca_Handle` | `mdca_connection_create` | 大於 0 才有效，0 不能再用 |
| `Mdca_Result` | start、request、subscribe、unsubscribe | 負值先處理失敗。0 代表呼叫成功，1 為既有訂閱。還須核對後續事件 |
| 版本、字串或空指標 | `mdca_version`、`mdca_file_version`、`mdca_get_last_errmsg` | 分別是相容資訊、實際檔案版本及錯誤文字。不可一律用正負號判讀 |

## 2. 連線、查商品與收行情

沿用[Windows 第 7 課](quotes.md)或[Mac 第 10 課](macquotes.md)。兩邊共用[行情事件處理](../live/mdc.py)。以下依實際程式的順序閱讀，範例中的數字由應用程式分配。

| 步驟 | 呼叫與輸入 | 成功後還要等什麼 |
| --- | --- | --- |
| 1 | `mdca_initial()`，成功後 `mdca_log_flag(0)` | 關掉 SDK 記錄，應用端仍要遮蔽輸出 |
| 2 | `mdca_connection_create(listener, false, false)` | 教材停用自動重連與保留訂閱，保持 listener 和 Python 回呼物件存活 |
| 3 | `mdca_connection_start(handle, domain, id, password)` | 收到相同 handle 的 `mdcal_connection_state`，直到 Complete 20 |
| 4 | `mdca_commodity_request(handle, 1, exchange, root, commodity)` | `mdcal_commodity_response` 的 rid 1、ErrorCode、筆數和指標。教材以 TAIFEX、一個根代碼和空白單品篩選挑有效合約 |
| 5 | `mdca_quotation_request(handle, 2, exchange, list)` | `mdcal_quotation_response` 的 rid 2、ErrorCode 與商品一致。單次快照不需解除 |
| 6 | `mdca_quotation_subscribe(handle, exchange, list, type_flag)` | `mdcal_quotation_change` 無 rid，按 handle、訂閱狀態、交易所及完整代碼配對 |
| 7 | `mdca_quotation_unsubscribe` | 以原連線、交易所、清單及類別解除，停止消費遲到的回呼 |
| 8 | `mdca_connection_close`、`mdca_terminal` | 只回收仍有效的 handle。各工作階段都結束後才釋放共用資源 |

**訂閱前先建立接收狀態。** 原生呼叫尚未返回就可能收到回呼，必須在返回失敗時撤銷待處理狀態。回呼內確認指標、長度與欄位，再複製需要的值交給其他執行緒。不要保存借用指標、在回呼內等待使用者輸入或執行耗時分析。

### 最容易混淆的三組旗標

1. **想收到什麼**。`type_flag` 的 `Deal=1` 為成交、`Depth=2` 為委託簿，`All` 為全部群組。原生清單同一交易所以 TAB 分隔。PySor 的 `MdcClient.quotation_subscribe` 接收 Python 字串清單並指定 All，本教材只訂閱單一合約的 Deal。
2. **這是哪一種事件**。`Snapshot=0x1`、`Realtime=0x2`、`LastRecord=0x10000` 是位元，可能組合。LastRecord 是一組變更的末筆，無法表示行情中止或整段歷史下載完成。
3. **哪些欄位可用、本次改了什麼**。Deal 的 `Exist` 和 `Update` 分開檢查。Date、Time、LastPrice、Volume、TotalVolume 對應位元分別為 `0x1`、`0x2`、`0x4`、`0x200`、`0x400`。其他群組有不同定義。

```python
from lab.mapping import deal_fields
from lab.model import Feed, SNAPSHOT, REALTIME, LAST_RECORD

feed = Feed("TAIFEX", "SIM.01")
feed.connection(20)
feed.subscribe()
print(feed.change("TAIFEX", "SIM.01", SNAPSHOT, {"TotalVolume": 100}, set()))
values = dict(Date="D1", Time="09:01:03", LastPrice=101, Volume=2, TotalVolume=102)
data, changed = deal_fields(0x607, 0x400, values)
for _ in range(2):
    print(feed.change("TAIFEX", "SIM.01", REALTIME | LAST_RECORD, data, changed))
```

執行應得到 `BASELINE`、`TRADE_UPDATE`、`DUPLICATE`。把總量降成 90 再跑一次，會看到 `UNKNOWN`，需要重建基準。這個教學模型判斷成交更新，不保證還原每筆撮合。

## 3. 歷史行情是另一組回呼

[歷史下載](history.md)與[即時分 K](follow.md)共用[分 K 接收器](../bars/native.py)。`mdca_history_request(handle, request_argument)` 收到的是 `mdcal_history_response(handle, argument, response)`。訂閱報價的回呼不能代替歷史回呼。

| 欄位 | 教材使用方式 |
| --- | --- |
| `RequestId`、`ExchangeAbbr`、`CommodityCode` | 101、TAIFEX、已選定的實際代碼。跨程序的 101 不代表同一請求 |
| `DataType`、`DockMode`、`DockValue` | 4、0、1，選用此版本的分鐘、國際歸線及 1 分鐘 |
| `TimeZone`、`Condition` | 此版皆填 0。TAIFEX 範例以台北時間輸入，起訖日期和時間分欄，時間為 HHMMSSmmm |
| `StartDate/Time`、`EndDate/Time` | 有限查詢把結束標籤多留 1 毫秒，回來轉成棒首時間再裁到左含右不含的區間。這是教材的邊界策略 |
| `Realtime` | 0 取已結束區間，1 保留即時歷史訂閱。後者正常結束時以 `mdca_history_unsubscribe(handle, 101)` 解除 |
| `ErrorCode`、`RespDataType`、`Count`、`pData` | 先核對配對及錯誤。非空分 K 回覆要求型別 3、合法筆數與非空指標。查詢 DataType 4 和回覆型別 3 是不同列舉 |

限時查詢最多等待 30 秒，收到首批後短暫收取同序號其他批次，最長約 1.5 秒。這是[目前接收器](../bars/native.py)的等待策略，沒有保證所有分批都在期限內到齊。請核對請求紀錄、缺分鐘、重疊、尾端狀態與休市區段。`OPEN`、`STALE`、`CONFLICT` 不當成已確認收盤。

## 4. 進階功能與資源歸屬

- `mdca_get_account_info` 與 `mdca_get_continuous` 分別回傳連線資訊及連續代碼對應。成功配置的輸出由呼叫端使用 `mdca_free` 釋放。授權資料不要公開。連續月對應無法取代換月與歷史調整規則。
- `mdcal_commodity_change` 和 `mdcal_continuous_change` 用於主檔及連續代碼的異動。現有短時間範例不維護長駐主檔快取。長時間使用前需設計重載與重新選約。
- 價格處理包括 `mdca_price_string`、`mdca_string_price`、`mdca_pricescale_offset`、`mdca_pricescale_detail`。傳同一組根和合約規格。`mdca_pricescale_values`、`mdca_pricescale_strings` 回傳的配置結果用 `mdca_free` 釋放。不要回收其他借用位址。
- `mdca_connection_start2` 的子系統名稱依服務分配。`mdca_log_file`、`mdca_log_flag` 需顧及個資和授權。這些設定不可從舊範例猜測。

## 5. 查錯時先分清數字的來源

`mdcal_connection_state` 的 3 是完成交握，5 是登入通過，20 才可進入應用。`Mdca_Result` 的 −3 常涉及工作階段時機，−5 先查 rid，−6 先查回呼，−7 核對訂閱，−9 核對查詢權限。回覆內的 `ErrorCode` 另依資料類別與該版本文件判讀。不可把三種代碼混成同一張表。

在[指令速查](reference.md)選 MDC，再選「連線狀態」或「函式結果」可查完整對照。進一步看 [SOR 作業與動態表格](sorapi.md)及[官方依據](sources.md)。
