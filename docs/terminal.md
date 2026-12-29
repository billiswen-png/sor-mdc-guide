# 01B　使用 sormdc 查行情與帳務

先完成[安裝](install.md)。Windows、[Apple Silicon Rosetta 版](rosetta.md)和 Mac 容器版使用同一組指令。只讀既有資料時不需要載入券商元件。要取得新資料，先確認 `sormdc doctor` 顯示 `DOCTOR OK`。

想在自己的程式內重用同一次登入，請接續 [01C　Python 唯讀 API](pythonapi.md)。

## 1. 先確認環境與今日用量

下列指令都不登入。確認正在使用的版本、台北日期和剩餘用量。最後一行可直接查詢國外歷史沖銷的欄位與注意事項。

```bash
sormdc --version
sormdc usage
sormdc reference QHOIF
```

**每一行連線指令都會開啟新的工作階段**，只選需要的操作即可。教學設定為每日合計不超過 1,000 次，登入也計入。本機多個虛擬環境與原始碼版共用同一計數。其他軟體、帳戶使用的其他電腦不會自動同步，請依[每日用量說明](usage.md)先行計入。

## 2. 確認登入

Mac 可先用 `python -I -m sormdc.verify` 離線試載。要同時驗證訂閱、分 K 與同戶權益，請見 [09S　行情與帳務實測](verification.md)。

只觀察 MDC 時，執行 `python -I -m sormdc.watch` 可離線檢查。盤中若要演練重新登入或在中斷後恢復原契約，依 [09T　MDC 斷線與恢復訂閱](reconnect.md)選擇一種模式。

若要同時保存分 K 和成交更新計數，請用 `python -I -m sormdc.day` 離線試載，再依 [09U](day.md)設定時長、資料夾與重連上限。

收盤後執行 `python -I -m sormdc.postclose --help` 查看參數。先用 [09W 的離線預檢](postclose.md)確認日期及資料夾，只有 `--live` 搭配新的 `--out` 會登入。

v2.8.0 新增 [夜盤逐筆與重連核對](night.md)，可用 `sormdc night --help` 查看 `watch`、`collect`、`check` 三個步驟。

從 v2.7.0 起也能執行 `sormdc postclose --help`。已有 300 根完成列時，請用 `sormdc taifex --help` 查看[期交所核對參數](taifex.md)，無須再次登入。

請在自己的電腦關閉螢幕分享，向永豐期貨核對服務端點、測試程序、登入資料及授權。若只需查詢一項服務，可以略過單獨登入，直接使用第 3 或第 4 節。

| 指令 | 操作 | 預留 |
| --- | --- | ---: |
| `sormdc mdc --login-only` | 登入行情服務，完成後斷開 | 1 次 |
| `sormdc sor --login-only` | 登入帳務服務，完成後斷開 | 1 次 |
| `sormdc sor --task QINVF --login-only` | 登入並檢查國外期權帳戶資格，不發帳務查詢 | 1 次 |

請在提示時輸入對應服務的 `host:port`、登入代號及密碼。Mac 的 SOR 會先要求授權環境的 `AppName`、`AppVersion` 和 `SysId`。看到登入完成後，再看帳戶資格或行情權限。一次登入成功不會讓下一行免登入。不要把密碼寫入參數、程式碼或網站。

## 3. 觀察即時成交

在交易時段選擇可查的商品。下方指令以臺股期貨為例，預留 4 次。從當前主檔挑選實際月份合約，記下選擇的商品代碼並對照授權報價視窗。

```bash
sormdc mdc --root TXF --seconds 30
```

先辨認快照，再確認有後續成交量更新。只有快照或顯示 `INCOMPLETE` 時，先查開盤時間、合約及資料權限。行情數值預設不直接顯示。需要在私人終端機檢視時，參考 [Windows](quotes.md) 或 [Mac](macquotes.md) 的 `--show-values` 說明。

## 4. 查詢權益或未平倉

以下每行各預留 2 次，包含登入與一次查詢。請只複製要做的一行。等候 SOR 就緒，依權限核對帳戶及子帳後才選取。若清單與預期不符請中止。

| 查詢 | 指令 |
| --- | --- |
| 國內權益 | `sormdc sor --task QBal` |
| 國內未平倉 | `sormdc sor --task QINV` |
| 國外美元權益 | `sormdc sor --task QBalF --currency USD` |
| 國外未平倉 | `sormdc sor --task QINVF` |

例如查國內未平倉時，執行下列指令。

```bash
sormdc sor --task QINV
```

若是零列或狀態未知，請參考[七項國外帳務](foreign.md)和[空表排查](diagnose.md)。不需要藉由新增委託來測試。

## 5. 下載最近的歷史 K 線

先用 `sormdc bars probe` 試載歷史介面，電文 0 次。第二行含登入、主檔與一次歷史請求，預留 3 次。請依權限選擇已開盤的合約，等收到完成狀態才開啟程式顯示的本機報告。

```bash
sormdc bars probe
sormdc bars history --root TXF --minutes 60
```

60 分鐘指時間範圍，遇到休市或沒有成交時，可能少於 60 根。下載後可依[第 12 課](history.md)檢查 SQLite 和 CSV。延續同一合約的即時資料時，請依[第 14 課](follow.md)沿用剛才的資料夾。

## 6. 將各課指令換成安裝版

從下表替換每行的開頭。連線指令中省略 `--sdk`、`--mdc-sdk`、`--sor-sdk` 和 `--context` 及各自緊接的參數值，其他日期、資料夾、研究條件與旗標照原課程保留。需要改元件或引擎時請回到 `sormdc setup`。在底層工具的 `--help` 若看到平台路徑參數，安裝版已自動帶入。

| 課程指令 | 安裝後 |
| --- | --- |
| `python -m live mdc` 或 `python3 -m maclab mdc` | `sormdc mdc` |
| `python -m live sor` 或 `python3 -m maclab sor` | `sormdc sor --task` 後接查詢名稱。原指令已有 `--task` 時只保留一份 |
| `python -m live.usage`、`python -m reference` | `sormdc usage`、`sormdc reference` |
| `python -m bars`、`python -m lab.review` | `sormdc bars`、`sormdc review` |
| `python -m reconcile` | `sormdc reconcile`，含[歷史沖銷下載](reconcile.md)、[帳單匯入](statement.md)與[差異報表](exceptions.md) |
| `python -m paper`、`python -m study` | `sormdc paper`、`sormdc study`，含[回測](backtest.md)、[即時模擬](paper.md)及[參數驗證](optimize.md) |
| `python monitor.py`、`python -m lab` | `sormdc monitor`、`sormdc lab` |

例如已有 QHOIF 批次與獨立帳單時，先依[第 11D 課](statement.md)設定 `OUT`、`BILL`、`FIRST` 及 `LAST`，再執行下列指令。只在確認同一帳戶及子帳後執行第三行。整組指令使用本機檔案。

```bash
sormdc reconcile preflight --out "$OUT" --basis close --start-date "$FIRST" --end-date "$LAST"
sormdc reconcile inspect --statement "$BILL"
sormdc reconcile audit --out "$OUT" --statement "$BILL" --basis close --start-date "$FIRST" --end-date "$LAST" --confirm-account
```

`PRECHECK_ONLY` 代表尚未匯入獨立帳單。對帳時若有指定欄位對應、工作表等參數，請同樣帶入 `audit`。完成日期範圍核查後再決定是否加上 `--confirm-coverage`。

## 7. 查閱指令說明與結束狀態

```bash
sormdc --help
sormdc setup --help
sormdc reconcile download --help
sormdc paper backtest --help
sormdc study fit --help
```

執行後在 Windows 看 `$LASTEXITCODE`，Mac 看 `echo $?`。0 代表該步驟成功，2 通常為參數、環境或檔案錯誤，3 代表資料仍待查核，130 為使用者中止。操作前可先使用[用量試算](usage.md)。

[繼續學習行情更新](mdc.md)　·　[查詢 SOR 帳務](sor.md)　·　[返回安裝頁](install.md)
