# 11　Mac 登入 SOR 與查詢帳務

> **Apple Silicon**　完成 [Rosetta 版安裝](rosetta.md)後，使用 `sormdc sor --task QBal`。此指令會登入並送出請求。本章的 Docker 設定只適用於容器版。其他操作請參照[指令對照表](terminal.md)。

查詢前先看 [SOR 欄位與回覆判讀](sorapi.md)。`QINV` 的 `MSG` 若非空，可能代表筆數受限。即使收到部分部位列，整批也會標為 `UNKNOWN`，不可據以推算部位。

> **[每日用量](usage.md)**　課程暫定每天合計最多 1,000 次。單一查詢含登入預留 2 次，兩項都查預留 3 次。預設雙服務完整流程預留 7 次。

本課只查一個授權帳戶的國內期權權益與未平倉。可以跳過行情課，先完成[第 9 課](mac.md)的 `SOR client OK` 即可。請勿把登入資料、帳號尾碼、金額或真實回覆貼到 GitHub。

> **本課查國內兩項。** 國外七項另看[第 11A 課](foreign.md)。兩者都使用 `0x80`。沒有新增、修改或取消委託的入口，無須用下單來測試連線。

## 1. 準備三組不同用途的資訊

| 資訊 | 從何取得 | 何時用 |
| --- | --- | --- |
| SorAPI ZIP 解壓密碼 | 由券商提供。使用已解壓目錄時不需要 | 在 Mac 端讀取加密的官方 ZIP。切勿填入交易密碼 |
| 應用程式名稱、版本與系統代碼 | 核對券商核定的 Linux SOR 連線設定。可對照隨附 Linux 範例中 `CSorClient_Connect` 的參數名稱 | 在容器內建立 SOR 工作階段時輸入 |
| SOR 主機與埠、登入代號、登入密碼 | 券商核發的對應環境連線資訊 | 在應用識別之後輸入。請勿用 MDC 的端點替代 |

若只取得帳密、缺少其餘設定，請向[永豐期貨窗口](https://www.spf.com.tw/contactUs/list.html)確認「Linux x86-64 SOR 唯讀查詢可使用的 AppName、AppVersion、SysId、服務位址、查詢權限及流量限制」。不需要把自己的密碼提供給任何人。

## 2. 確認帳務元件

新開終端機時，回教材根目錄設定路徑。使用 Colima 時將第一行換成 `CTX=colima-sorclass`。若已解壓，`SOR` 直接填 `C++-64` 目錄路徑並保留引號。

```bash
CTX=desktop-linux
SOR="$HOME/sor-mdc-sdk/SorAPI.zip"
source .venv/bin/activate
python3 -m maclab probe --context "$CTX" --sor-sdk "$SOR"
```

這次應核對到 3 個檔案，看到 `SOR client OK` 與 `PROBE OK`。即使使用 ZIP 時輸入過解壓密碼，這一步仍未登入。

只想驗證應用程式是否能登入時，可單獨使用下列指令。若要查帳，直接進第 3 步，避免為了完成每一行範例重複登入。

```bash
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --login-only
```

## 3. 選擇查詢範圍並登入

若已確認兩項查詢都可使用，以下一行會登入一次，先查權益，收到第一筆回覆後等待 3 秒，再查未平倉。請按自己的授權要求調整查詢間隔。

```bash
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR"
```

也能改選下列其中一行。`--gap` 可設 3 到 300 秒。預設只顯示筆數，最後一行會顯示帳務數值，僅限私人環境使用。

```bash
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QBal
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task QINV
python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR" --task both --gap 10 --show-values
```

1. 使用 ZIP 時先依提示輸入解壓密碼。看到 `MATCH Linux x86_64` 後，程式才會啟動本次專用的容器。
2. 逐一輸入 `AppName`、`AppVersion`、`SysId`。每欄按 Return。欄位接受英文、數字、句點、底線與連字號。請原樣保留大小寫，欄位不適用時先停止核對。
3. 依序輸入 SOR 的 `host:port`、登入代號和密碼。以上欄位均不回顯。程式沒有保存設定的功能。
4. 等 `SOR ApReady`。若本次使用 `--login-only`，列出可選帳戶數後就會斷線。一般查詢流程會列出遮蔽後的帳號末三碼及子帳尾碼。請依當次清單輸入**行首編號**。即使只有一個帳戶也要手動確認。若尾碼無法區分，按 Ctrl+C 中止。
5. 每筆查詢最多等 20 秒。正常結束時會斷線並釋放用戶端，回到終端機後立即執行 `echo $?` 查看結果碼。

## 4. 讀懂結果與私人對帳

以本機終端機收到的狀態為準。只記錄查詢種類、是否可解析與錯誤類別。

| 作業 | 教材讀取的欄位 | 逐項核對 |
| --- | --- | --- |
| `QBal` 國內權益 | 指定 `MCODE=NTX`。讀取 `MCODE` 和 `BALN` | 核對同帳戶、同幣別與相近時間的券商欄位。`BALN` 不可直接當成可用保證金 |
| `QINV` 國內未平倉 | 指定 `QSUM=Y`。讀取 `SYMB`、`SIDE`、`OQTY` | 逐列比對商品、方向與未平倉口數。兩列資料不代表兩口 |

**`UNKNOWN` 不代表零。** 當回覆只有狀態、資料表為空、欄位不合或帳號不符，教材不會將金額或部位補成零。`PARSED` 代表欄位通過程式檢查。若回覆沒有附帳號，配對只能依靠同一工作階段的 `WorkID`，仍需在私人終端機對帳。

[帳務接收器](../live/sor.py) 會從 `Accs` 選擇帳戶，只保留一筆待回覆查詢。收到回呼時比對用戶端和序號，再讀 `records` 或符合規格的單表回覆。[欄位驗證器](../live/records.py) 保留帳號前導零，阻擋額外參數，只輸出核准的欄位。

## 5. 一次完成行情和帳務

熟悉前兩課後，可用下列一行取代分開執行的兩次指令。須在同一個終端機設好 `CTX`、`MDC` 和 `SOR`。

```bash
python3 -m maclab both --context "$CTX" --mdc-sdk "$MDC" --sor-sdk "$SOR" --root TXF --seconds 30 --task both --gap 5
```

程式先核對全部檔案，依序執行 MDC 登入、選約、快照、訂閱與解除訂閱。釋放行情元件後，才要求 SOR 應用識別、登入和選帳戶。若觀察結束時只有快照，仍可繼續查帳，整體結果會保留 `INCOMPLETE`。若發生連線、權限或逾時錯誤，則中止。

| 結果碼 | 下一步 |
| --- | --- |
| `0` | 完成本次所選步驟，請區分「試載、登入、取得資料、私人對帳」 |
| `1` 或 `2` | 讀取最後提示，分別核對服務狀態或環境、參數與套件 |
| `3` | 有資料仍待確認。檢查 `INCOMPLETE`、`UNKNOWN` 與交易時段 |
| `130` | 使用者中止，未完成的資料不可採信 |

正常結束後專用容器會移除，Docker 的 Python 映像仍保留，方便下次使用。若本課專門建立了 `sorclass` 且已無其他作業，課後可用 `colima stop --profile sorclass` 關閉該虛擬機。使用 Docker Desktop 的讀者不需要執行此行。

[上一課　Mac 即時行情](macquotes.md)　·　[下一課　下載歷史行情](history.md)　·　[排除問題](troubleshooting.md)　·　[教學驗收](teaching.md)
