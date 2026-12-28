# 06　準備官方 PySor 與測試登入

在 [Windows 與 Mac 指令選單](commands.md)找出所需動作、先決條件與預留次數。[版本稽核](coverage.md)可用來比對手上的官方檔案。

> **[每日用量](usage.md)**　課程暫定每天合計最多 1,000 次。請先看[第 00 課](start.md)確認使用的是 PySor。單一服務只登入預留 1 次，預設完整的雙服務流程預留 7 次。

本章適用於 Windows x64。使用 Mac 請直接前往 [第 9 課](mac.md)，兩種平台使用不同的發行包。

這一課會在自己的 Windows 電腦上載入永豐期貨的程式庫。第 1 至 4 步不會登入。到第 5 步，請先確認你已獲得對應環境的使用權限，再執行連線指令。

> **請用教材的 `python -m live`。** 官方範例 `PySorConsole.py` 內含委託呼叫，不要用它測試登入。教材只載入必要的介面宣告與 DLL，不會執行那支示範程式。

## 1. 準備三樣東西

1. [完整教材 ZIP](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)。完整解壓，在能看見 `live`、`lab`、`tests`、`monitor.py` 的資料夾內開啟 **Windows PowerShell**。請勿只複製單一 Python 檔案。
2. [永豐期貨下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html) 的原始 ZIP。在網頁搜尋 `PySor`。檔名可能是一串數字，下載後可改名為 `PySor.zip`，請勿解壓後重新壓縮。
3. 取得券商提供的 **MDC 與 SOR 各自的主機、埠、登入代號與密碼**。先依[期貨 API 使用約定](https://www.sinotrade.com.tw/newweb/signCenter/F_openApi/)核對資格與測試程序。缺少端點、權限或不確定是正式或測試環境時，請由[永豐期貨窗口](https://www.spf.com.tw/contactUs/list.html)確認。教材沒有預設主機，不會替你判定環境。

| 你下載的檔案 | 本課怎麼用 |
| --- | --- |
| [PySor 原始 ZIP](https://www.spf.com.tw/upload/sinopac/spfDownloadContent/19b2124528a0000057f1.zip) | 本課唯一需要傳給 `--sdk` 的檔案。包含 SOR 與 MDC 的成套 Windows x64 元件 |
| [SorAPI-20231208](https://www.spf.com.tw/upload/sinopac/spfDownloadContent/18c5c1d354500000698f.zip) | 選讀。參閱授權文件、登入設定與其他語言範例。加密內容依官方指示取得 |
| [MDC報價1151109](https://www.spf.com.tw/upload/sinopac/spfDownloadContent/1a1bf41478b000008247.zip) | 選讀。參閱行情技術文件與 `MDC API IPPort.txt`。依所獲授權確認適用端點，勿自行照搬其他環境設定 |

手上若只有後兩個獨立包，請再取得 PySor。獨立 MDC 套件的版本標籤是 0.9.14.10，隨附手冊封面為 0.9.14.9。本課的 PySor 所載入的 MDC DLL 是 [0.9.14.8](https://github.com/billiswen-png/sor-mdc-guide/actions/runs/52217660110)。不要把獨立包的同名 DLL 複製到 PySor。

## 2. 建置 Windows x64 Python

建議用 [Python 官方 Windows 版](https://www.python.org/downloads/windows/) 的 **Python 3.13 x64**。在同一個 PowerShell 視窗逐行執行。以下以原始 ZIP 位於下載資料夾為例。

```powershell
py -3.13 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
$sdk = "$HOME\Downloads\PySor.zip"
Test-Path -LiteralPath $sdk
& $py -c "import sys,sysconfig; print(sys.version.split()[0], sysconfig.get_platform())"
& $py -m live --help
```

`Test-Path` 應顯示 `True`，版本後面應是 `win-amd64`。若檔案在別處，將 `$sdk` 改為自己的完整路徑，保留雙引號。也可以指向直接包含 `PySorApiC.py` 和 `PyMdcApiC.py` 的解壓資料夾。範例只用 Python 標準函式庫，不必安裝其他券商 API。

若在新視窗繼續，回到教材根目錄，再設定 `$py`、`$sdk` 即可。若電腦沒有 `py` 指令，可用已確認為 3.13 x64 的 `python -m venv .venv` 建立環境。

如果也下載了兩份選讀套件，保留官網原始檔名，可分別用以下兩行比對檔案版本。這兩行只檢查 ZIP，不需要解密或執行裡面的程式。未下載選讀套件可直接跳到第 3 步。

```powershell
& $py -m lab check-sdk "$HOME\Downloads\18c5c1d354500000698f.zip"
& $py -m lab check-sdk "$HOME\Downloads\1a1bf41478b000008247.zip"
```

## 3. 核對檔案並重播一次回呼

```powershell
& $py -m live check --sdk $sdk
& $py -I tests\binding_replay.py $sdk
```

第一行應看到 `MATCH PySor`。第二行會以官方 Python 宣告和模擬函式完成一次合成行情與帳務回覆，最後應看到 `OK`。這一步不用登入，也不會載入 DLL。

| 核對檔案 | 用途 |
| --- | --- |
| `PyMdcApiC.py`、`PySorApiC.py` | 型別、函式參數與回呼宣告 |
| `libMDCApi.dll`、`SorApi.dll` | 行情和帳務程式庫 |
| `libns.dll`、`msvcp100.dll`、`msvcr100.dll` | 本版相依元件 |

指定 ZIP 會先比對整份下載包，再核對七個檔案。指定解壓資料夾時直接比對七個檔案。`REVIEW` 表示版本或內容不符，程式會在載入前停止。[版本依據](sources.md) 與 [檢查程式](../live/sdk.py) 可供比對。指紋只用來辨認取樣版本，請一律從官方網站取得套件。

macOS 或 Linux 學員也可在教材根目錄執行以下兩行。第 4 步以後的 Windows DLL 實作需移到符合條件的 Windows 環境。

```bash
python3 -m live check --sdk "$HOME/Downloads/PySor.zip"
python3 -I tests/binding_replay.py "$HOME/Downloads/PySor.zip"
```

## 4. 載入原生元件，還不登入

```powershell
& $py -m live probe --sdk $sdk
```

下列輸出來自 Windows x64、Python 3.13 的未登入測試。這一步會在獨立子程序中開啟元件，建立及釋放兩種連線物件。若此步失敗，先解決環境問題，不要嘗試登入。

```text
MATCH PySor | 7 個必要檔案符合教材版本。
MDC DLL 0.9.14.8
MDC handle OK
SOR client OK
PROBE OK | 已建立及釋放兩個元件，未發出登入請求。
```

- Windows 代碼 126 可能是相依元件缺少或被封鎖。請從官網重新取得完整 PySor，核對檔案來源及系統安全通知。
- Windows 代碼 193 請先比對 Python 與 DLL 的架構，確認顯示 `win-amd64`。
- 只有 `MATCH` 還不能證明 DLL 能載入。看到 `PROBE OK` 才進行下一步。

## 5. 選擇登入練習或完整流程

**第一次建議逐步做第 7、8 課**，兩課都會自行登入。若只想定位登入問題，可單獨選擇以下任一行，驗證完即斷線。同一個帳戶不要為了跑完所有示範而反覆登入。

```powershell
& $py -m live mdc --sdk $sdk --login-only
& $py -m live sor --sdk $sdk --login-only
```

每次會依序提示輸入一組 `host:port`、登入代號和密碼。三項皆不回顯，輸入後按 Enter。代號是該服務的登入身分，交易帳戶會從登入結果另行選取。程式不讀取環境變數或現有交易軟體保存的密碼。不要把資料填進網頁、聊天訊息、程式碼或指令列。

| 畫面 | 代表什麼 |
| --- | --- |
| `MDC state=3`、`MDC state=5` | 連線及登入過程中的通知，仍需等資源準備完成 |
| `MDC Complete (20)` | 這次行情工作階段已就緒 |
| `SOR ApReady` | SOR 已就緒。後面的數字是可供此例選用的國內期權帳戶數 |
| `SOR ApReady` 但帳戶數為 0 | 未找到適用帳戶，請核對市場資格與帳務權限，不能解讀為零部位 |

**已熟悉操作的人** 可用以下一行依序執行行情和帳務。先完成行情，解除訂閱並釋放 MDC，接著提示輸入 SOR 登入資料。兩個工作階段各登入一次。

```powershell
& $py -m live both --sdk $sdk --root TXF --seconds 30
```

執行結果預設遮蔽行情與帳務數值。主檔合約代碼、到期日、遮蔽後的帳戶尾碼及結果筆數仍會顯示。請在私人環境操作。若連線失敗，程式不自動重試。請依個人授權限制安排登入和查詢間隔。

[下一課　訂閱即時行情](quotes.md)　·　[直接看帳務](ledger.md)　·　[SDK 介面對照](sdk.md)
