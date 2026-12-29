# 09U　日盤監測與分 K 回補

中斷後先檢查兩件事。**同一契約有沒有新成交？缺少的分鐘有沒有補齊？** 這兩件事分開驗證。這一課會留下可以逐筆核對的本機一分 K，並在結束時再查一次同一段歷史。

[安裝](install.md) · [短時間斷線練習](reconnect.md) · [Mac 效能與驗證](timing.md) · [Python 原始碼](../sormdc/daybook.py)

## 1. 先離線試載

使用 Windows 版或 [Apple Silicon Rosetta 版](rosetta.md) v2.8.0，完成 MDC 配置，啟用對應的 Python 環境。這一課只用 MDC。容器版有單次執行時間限制，請改用[短時間觀察](follow.md)。

```bash
sormdc --version
sormdc doctor
sormdc usage
python -I -m sormdc.day
```

看到 `MDC 試載 OK` 表示接收元件可以載入並釋放。以上用量為 0。請先校時、接上電源，確認今天是[期交所交易日](https://www.taifex.com.tw/cht/4/calendar)且有[臺股期貨一般交易時段](https://www.taifex.com.tw/cht/2/tX)。程式限制台北時間平日 08:45 到 13:45，不會自動查假日或臨時公告。需能唯一選定未到最後交易日的 TXF 近月。

## 2. 先觀察 15 分鐘

在自己的終端機逐項輸入 MDC 主機與埠、代號及密碼。不要將帳密放入指令、程式或截圖。請選一個空的私人資料夾，勿與其他寫入程式或雲端同步共用。以下路徑在 PowerShell 與 Mac 終端機都適用。

```bash
python -I -m sormdc.day --live --nearest --out "$HOME/MDC-Classroom/txf-session" --minutes 15 --reconnects 2 --wait-minutes 20
```

程式從當日 08:45 補到目前已收盤的分鐘，然後持續接收。**15 分鐘包含等待重連的時間**，從第一段選約後開始算。若要觀察到當日收盤，改用下一行，兩個指令擇一執行。請在開盤後自行啟動，程式不會替電腦排程或修改睡眠設定。

```bash
python -I -m sormdc.day --live --nearest --out "$HOME/MDC-Classroom/txf-session" --until-close --reconnects 2 --wait-minutes 60
```

`--until-close` 會將收盤後 10 秒留給最後的更新，再進行結束核對與釋放。`--minutes` 限 1 到 300 分鐘。兩種模式都不會延續到夜盤。`--wait-minutes` 預設 20，限 1 到 60，代表每次等待本機網路的上限，仍受觀察期限限制。`--reconnects` 預設 0，最多 4 次。

## 3. 判讀狀態

| 看到的訊息 | 可以確認的事 |
| --- | --- |
| `READY`、`BASELINE` | 已就緒並收到訂閱基準。基準只更新累計量 |
| `LIVE` | 第一段出現符合時間及成交量條件的新成交 |
| `HISTORY_READY` | 首次啟動時待補的已結束分鐘都已寫入。原本無缺口時可略過 |
| `HEARTBEAT` | 每約一分鐘報告接收迴圈仍在運作。請另看成交及分 K 是否更新 |
| `GAP`、`BACKOFF` | 已結束中斷的連線，等候下一次重連 |
| `OFFLINE`、`ROUTE_AVAILABLE` | 本機路由檢查從失敗轉為可用。仍需等候正式登入 |
| `CONNECT_FAILED` | 重連時只觀察到 1 → 2。前一程序已結束，在原有次數與時間內等候下一次機會 |
| `SAME_CONTRACT` | 重新查詢主檔後，商品、月份代號及最後交易日都相符 |
| `RESTORED` | 新基準後，收到符合條件的同約新成交 |
| `BACKFILLED` | 重連時記錄的待補分鐘都已寫入。這件事可能先於新成交完成 |
| `CHECKED`、`CLOSED` | 完成最後一次歷史比對及結束程序，接著查看結果 |

新成交需要有效日期、正價格、單筆量大於零、累計量增加及時間不倒退。事件時間相對本機可快 2 秒或慢 30 秒。只有快照、重複通知或舊事件，都不能證明訂閱恢復。若重新取得的基準累計量倒退，程式會停止。換月時另開資料夾。

本機路由檢查依序等候約 2、4、8、16、30 秒，之後每次約 30 秒，另加最多半秒的隨機延遲。檢查可能查詢 DNS，不送出行情查詢。路由可用時仍可能遇到券商維護或防火牆阻擋。**登入逾時、權限不足、契約不符或資料異常會停止**，請核對原因後再處理。沒有成交本身不會觸發重新登入。若只有封包無回應而 SDK 未通知斷線，不能保證立即發現。

### 哪些失敗可以再試一次

首次連線失敗就會停止。若曾收到有效成交，斷線後的新連線只回報 `Connecting (1) → ConnectFail (2)`，且已確認關閉連線、釋放元件及工作程序正常退出，日盤功能才會等候至少 15 秒，從剩餘的重連次數再用一次。每次缺口最多這樣處理一次，不延長原本的等待及收盤期限。`--reconnects 1` 已用完機會時不會多試。

若已回報交握成功、正在登入、登入失敗、伺服器踢退，或無法確認失敗階段，就停止這條重試路徑。`READY` 計入已就緒的連線段數，失敗的嘗試仍計入用量，因此狀態前面的嘗試編號可能大於 `SESSIONS`。

## 4. 核對缺口與重複

每個資料夾綁定一個 MDC 契約，每個分鐘起點在 `mdc.sqlite3` 只有一列。重連時從最早缺口往前重疊一分鐘，最早到當日開盤。新舊資料的開、高、低、收、量完全相同就略過，不累加成交量。相同已收盤分鐘若內容不同，保留原值並標記 `CONFLICT`。即時成交只交給回呼，不拿來疊加歷史量，也不會把缺口中的歷史 K 線轉成成交事件。

自然結束時再向同一 MDC 服務查詢當日開盤到最後完整分鐘的歷史。結束時間不含在區間內。若是一般完整日盤，共有 300 個一分鐘的位置。核對可以補入遲到的分鐘，但無法獨立驗證交易所的原始成交。

v2.8.0 起，訂閱起始分鐘的即時收盤量先存入 `join_bars`。完整歷史回覆按整根寫入，不與即時量相加。若在收盤核對前停止，這個分鐘會保持待核對。`feed_tape` 與 `candle_tape` 保留即時更新和分 K 變化，含行情的資料庫請留在私人資料夾。另見 [13:01 回放與去重規則](night.md)。

| 結果欄位 | 如何使用 |
| --- | --- |
| `GAPS`、`RESTORED` | 中斷數和實際恢復次數應相等 |
| `FRESH`、`DISCARDED` | 通過檢查的成交更新數與略過的異常、舊值或重複更新數。更新可能彙整多筆成交 |
| `REPAIRED` | 重新登入後，靠歷史訂閱補進的原缺口分鐘數 |
| `REPEATS`、`MATCHED` | 全程略過的相同分鐘數，以及最後查詢與本機原值相同的分鐘數。後者已包含在前者 |
| `CLOSED_BARS`、`MISSING`、`CONFLICT` | 有效分鐘與預期分鐘、未確認分鐘、衝突分鐘。`MISSING` 已包含衝突，不要再相加。無成交造成的空格也會列缺口，不填假價格 |

**只有 `COMPLETE` 才表示本次檢查通過。** 如果 `MATCHED` 小於預期分鐘，表示部分分鐘由最後查詢補進，請另核對。`INCOMPLETE`、`WAIT_EXPIRED`、`STOPPED` 或非零退出碼都需保留資料檢查。主動中止會略過結束核對。已知衝突時，不要用匯出檔蓋掉原資料。

## 5. 檢查和匯出

等程序結束後檢查資料庫，確認無衝突再匯出。這三行不新增券商查詢。

```bash
sormdc bars inspect --out "$HOME/MDC-Classroom/txf-session"
sormdc bars export --out "$HOME/MDC-Classroom/txf-session"
sormdc usage
```

打開 `bars-1m.csv` 檢查 `start`、`end`、`volume` 和 `state`。資料夾也會有 `bars-5m.csv`、`bars-15m.csv` 及 `chart.html`。沿用資料夾會保留其他交易日，核對本次結果時請先篩選當日。所有行情檔案都應留在本機。

### 讓電腦逐列重算

在[教材 ZIP](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)解壓縮後含有 `tools` 的目錄執行下列指令。只需 Python 標準函式庫，無須登入。

```bash
python -I tools/check_day.py --out "$HOME/MDC-Classroom/txf-session"
```

[核對程式](../tools/check_day.py)以唯讀模式開啟 SQLite，按分鐘重新分組，逐列核對三份 CSV 的契約、時段、開高低收、總量和狀態，也會比較資料庫中的重複回覆與保留值。只要多一列、漏一列、數值不符或有衝突，核對就會停止。`CSV OK` 表示檔案與資料庫一致，整個交易時段的完整性仍須看第 4 節的結果。

一般日盤結束後，還可檢查指定日期。將日期換成當天的交易日，再執行下方指令。盤中執行會把尚未結束的分鐘也列入缺口。

```bash
python -I tools/check_day.py --out "$HOME/MDC-Classroom/txf-session" --date 2026-12-29
```

以[實測紀錄](timing.md)為例，`CLOSED 298/300` 下方列出 `13:01 CONFLICT VOLUME` 和 `13:44 ABSENT`。第一個分鐘有兩種不同的成交量，第二個分鐘沒有已收盤資料。兩項合計就是 `MISSING 2`，不能把衝突算第三次。遇到這種情況請依下列順序處理。

使用 v2.8.0 時，先讀 [09W 收盤覆核](postclose.md)。這一天另存的 300 根當中，299 根有原廠收盤旗標，另 1 根由逐筆重建。原資料夾仍會顯示上述兩項差異。

[12A](taifex.md)接著用期交所逐筆重算，確認 13:01 的歷史量和 13:44 的重建列。同一批完成列重查期交所不必重新登入 MDC。

1. 保留原資料夾。先檢查 `sormdc bars inspect` 和差異時間。收盤後若獲准重新查詢，使用[歷史查詢](history.md)將相同契約、台北日期與區間另存至新的資料夾，每次另計用量。
2. 逐一核對原始標籤、收盤狀態和 OHLCV。13:44 的一分 K 以 13:45 為結束標籤。末列若標為形成中，即使已過收盤時間也不能自行改成 `CLOSED`。
3. 在確認前，保留 `CONFLICT` 及 `PARTIAL` 標記，該區間暫不納入策略或績效計算。兩個版本的成交量不能相加，也不要用最新成交價補一根。

## 6. 在 Python 中接收新成交

將下列完整程式存成 `observe_day.py`。這是上面連線指令的另一種用法，每次執行都會另外計入用量。回呼只做計數，避免輸出逐筆行情或阻塞接收。若想提前結束，可讓 `on_tick` 回傳 `False`。

```python
from pathlib import Path
import sormdc


def main():
    count = 0

    def on_tick(tick):
        nonlocal count
        count += 1

    def report(event, session):
        print(session, event, flush=True)

    result = sormdc.watch_day(
        Path.home() / "MDC-Classroom" / "txf-session",
        on_tick, minutes=15, reconnects=2, wait_minutes=20,
        on_status=report,
    )
    print(result.status, count, result.closed, result.expected)
    print("回補", result.repaired, "缺少", result.missing, "衝突", result.conflicts)
    return 0 if result.status == "COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

```bash
python -I observe_day.py
```

`minutes=None` 可觀察到收盤。`PAUSE` 表示接收迴圈曾長時間停滯或時鐘有顯著變化。已收到有效成交且仍有重連額度時，程式會重新取得基準。整機休眠喚醒仍待實機驗證。

## 7. 算出請求上限

每段正式連線依序計登入、主檔、成交訂閱、歷史與即時分 K 訂閱共 4 次。自然結束最多再查 1 次。重連上限從 0 到 4 次，整次上限依序為 **5、9、13、17、21**。收取推播、本機路由檢查、匯出與登出不另計。登入前確認足夠的額度，發送前逐筆登記。教材每日合計最多 1,000 次，請另外計入其他電腦和應用程式的用量。[用量說明](usage.md) · [實測紀錄與效能](timing.md)
