# 12　下載 MDC 歷史行情

查原生參數、回傳碼和事件順序，可對照 [MDC 函式與回呼](mdcapi.md)及[指令速查](reference.md)。

> **[每日用量](usage.md)**　課程暫定每天合計最多 1,000 次。離線練習與試載不計次。每次 history 含登入、主檔、歷史請求，預留 3 次。

這一課讓你從臺灣期貨交易所（TAIFEX）的有效月份合約，下載一段**已結束的一分 K**。下一課用 SQLite 核對資料並製作 5、15 分 K，最後再接即時更新。整個練習只用 MDC，不需要 SOR 帳戶設定，也沒有委託功能。

**先看成品**　[打開互動 K 線圖](https://billiswen-png.github.io/sor-mdc-guide/chart.html)，按「開棒 → 更新 → 換分」。圖上的 `SIM.01` 和所有價量都是合成資料。

## 1. 準備教材與權限

1. [下載完整教材](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)，完整解壓。在同時看得到 `bars`、`live`、`maclab` 資料夾的位置開啟終端機。範例是[可執行的 Python 模組](../bars/__main__.py)，請在這一層執行 `-m bars`。
2. 若只想練習，安裝 Python 3.11 以上版本，做完第 2 步即可前往[第 13 課](candles.md)。無須安裝繪圖套件、資料庫伺服器或券商元件。
3. 若要實際查詢，先確認[永豐期貨授權](https://www.sinotrade.com.tw/newweb/signCenter/F_openApi/)涵蓋你的平台、商品、歷史分鐘資料、可查區間、頻率與本機儲存。下一階段還需要即時歷史訂閱權限。請向[券商窗口](https://www.spf.com.tw/contactUs/list.html)確認 MDC 主機、埠和登入資料。
4. 從[官方下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)取得對應版本。Windows 跟著[第 6 課](connect.md)準備 PySor 原始 ZIP。Mac 跟著[第 9 課](mac.md)準備「MDC報價」的 Linux x86-64 元件和本機 Docker。官網 ZIP 請放在教材資料夾以外。

> **請保護下載的行情。** 接下來的 `history`、`follow` 會把實際價格、成交量、代碼及時間寫入個人電腦。選用自己可存取、未同步上雲端的資料夾。不要公開分享 CSV、SQLite、圖檔或螢幕。課堂展示只用 `demo`。

## 2. 先跑一次離線練習

只選自己的平台，逐行執行。已建過 `.venv` 可以略過建立那一行。保留同一個終端機視窗。

### Windows PowerShell

```powershell
py -3.13 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m bars demo
& $py -m bars inspect --out "$HOME\MDC-Classroom\demo"
Start-Process "$HOME\MDC-Classroom\demo\chart.html"
```

### Mac 終端機

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m bars demo
python3 -m bars inspect --out "$HOME/MDC-Classroom/demo"
open "$HOME/MDC-Classroom/demo/chart.html"
```

看到 `CLOSED 60`、`STALE 1` 代表已保存 60 根確認收盤的合成棒與 1 根停止接收時尚未收盤的棒。圖表從歷史階段開始，按「4 換分」才會顯示最後一根。可離線重跑，資料表中的分鐘不會增加。

## 3. 試載官方 MDC，不登入

### Windows PowerShell

以下假設下載的 PySor 原始檔已改名為 `PySor.zip`。本課只載入其中的 MDC 宣告與相依 DLL。

```powershell
$sdk = "$HOME\Downloads\PySor.zip"
$data = "$HOME\MDC-Classroom\txf-study"
& $py -m bars probe --sdk $sdk
```

### Mac 終端機

先啟動 Docker Desktop 或 Colima。以下以 Docker Desktop 為例，若依第 9 課建立 Colima 環境，請將 `CTX=desktop-linux` 換成 `CTX=colima-sorclass`，並核對 `docker context ls`。已準備好映像可略過 `prepare`。`MDC` 可指向原始 ZIP 或直接包含指定程式庫的 `lib64` 目錄。

```bash
docker context ls
CTX=desktop-linux
MDC="$HOME/sor-mdc-sdk/MDC.zip"
DATA="$HOME/MDC-Classroom/txf-study"
python3 -m maclab prepare --context "$CTX"
python3 -m bars probe --mdc-sdk "$MDC" --context "$CTX"
```

核對 `ABI OK` 和 `PROBE OK`。ABI 是 Python 與原生元件約定的記憶體格式。這兩個版本的查詢結構大小不同，回傳的分 K 結構相同。

| 環境 | request | candle |
| --- | --- | --- |
| Windows x64 / PySor | 100 | 100 |
| Mac / Linux amd64 | 104 | 100 |

`probe` 建立及釋放未登入的連線物件，另以合成的兩筆分 K 測試回呼。看到 `REVIEW` 或版號不符，先核對[版本與來源](sources.md)，不要跳過檢查。

## 4. 查最近 60 個完整分鐘

選一段有成交的時間。先結束其他 MDC 示範程式。`$data` 或 `$DATA` 指向新的專用資料夾，程式會自動建立。不要使用 `demo` 目錄。

### Windows PowerShell

```powershell
& $py -m bars history --sdk $sdk --root TXF --minutes 60 --out $data
```

### Mac 終端機

```bash
python3 -m bars history --mdc-sdk "$MDC" --context "$CTX" --root TXF --minutes 60 --out "$DATA"
```

1. 在私人終端機依序輸入券商核發的 `host:port`、MDC 代號與密碼。三項都不回顯。請勿放進命令列。
2. 等待 `MDC Complete (20)` 與商品檔。按清單上的最後交易日和完整合約代碼，輸入要查的**編號**。`TXF` 是商品根。若已確認代碼，也可加 `--symbol` 並接上完整代碼，程式仍會核對主檔。
3. 看到 `已受理 RequestId=101`，表示已提出請求。再等回呼和寫入結果。假設現在是 10:07:42，範圍就是台北時間 09:07 至 10:07，最後一根開在 10:06。這是連續的鐘錶時間，遇休市不會往前湊滿 60 根。
4. `HISTORY` 表示本次每個指定分鐘都有收到且範圍內無收盤衝突。`EMPTY` 表示該回覆零筆。`INCOMPLETE` 表示仍有待核對之處，已通過檢查的資料會保留。別把零筆當成價格為零或該合約沒有更早資料。

## 5. 改查指定日期或補一段缺口

若是盤後上課，可直接用這個方法取代第 4 步。選一個**已結束、該合約已上市且有授權**的交易日。兩端都用台北時間，精確到分鐘。以下會在終端機請你填日期，查 09:00 至 09:59 的 60 個開盤分鐘。

### Windows PowerShell

```powershell
$day = Read-Host "交易日 YYYY-MM-DD"
& $py -m bars history --sdk $sdk --root TXF --from "$day 09:00" --to "$day 10:00" --out $data
```

### Mac 終端機

```bash
printf '交易日 YYYY-MM-DD > ' && read -r DAY
python3 -m bars history --mdc-sdk "$MDC" --context "$CTX" --root TXF --from "$DAY 09:00" --to "$DAY 10:00" --out "$DATA"
```

- 區間是 `[起點, 終點)`，下一段可以從 10:00 開始。跨午夜須把終點日期也改成隔日。不要同時使用 `--minutes`。
- 單次限定 1 至 1,440 分鐘，這是教學程式的限制。依個人權限分段，每次先核對結果再決定下一段。若服務拒絕，請先確認可查範圍與頻率。
- 同一個 `--out` 會沿用前次實際合約。換月請換新資料夾。範例只選當次主檔中日期有效的契約，沒有自動拼接連續月、查已下市商品或下載逐筆成交。
- 省略 `--out` 時，正式行情預設放在家目錄下的 `MDC-Classroom/TAIFEX-合約代碼`。接下來的指令假設你使用本課指定的 `txf-study`。

## 程式做了什麼

[連線程式](../bars/link.py)在主機處理輸入，由[子程序](../bars/worker.py)載入核對過的元件。[歷史介面](../bars/native.py)用 `mdca_history_request` 設定 `Realtime=0`，要求一分 K。`history_response` 先核對 handle、請求編號、商品、錯誤碼與筆數，再核對非空回覆的 `RespDataType=3`。程式在回呼返回前複製 `Count` 筆分 K 的時間、價格、成交量和狀態，避免稍後讀到已失效的指標。

[下一課　儲存資料與建置 K 線](candles.md)　·　[常見問題](troubleshooting.md)　·　[SDK 對照](sdk.md)
