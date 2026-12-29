# 01A　用 pip 安裝 SOR 與 MDC 工具

下載永豐期貨套件後，讓 `sormdc setup` 辨識檔案、配置元件並試載。最後執行 `sormdc doctor`，看到 **DOCTOR OK** 就能進入[下一課](terminal.md)。本課不需輸入交易帳密，券商電文 0 次。

想在 Python 程式內取得行情與帳務，安裝後請接著閱讀 [01C　Python 唯讀 API](pythonapi.md)。

只要讀取已下載的 K 線、做回測或用現有批次對帳，完成第 2 步就能使用[本機指令](terminal.md)。

## 1. 準備原廠檔案

已裝好 Rosetta 版並通過 `doctor` 的學員，可直接從[行情與帳務實測](verification.md)開始。

到[永豐期貨下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)搜尋下表中的名稱，依帳戶授權下載到使用者的 `Downloads` 資料夾。請保留 ZIP 原檔。工具會比對檔案內容及版本，無須自行把 DLL 放進系統目錄。

| 電腦 | 需要下載的項目 | 安裝前先確認 |
| --- | --- | --- |
| Windows x64 | **PySor** 一份就包含 SOR 和 MDC | 使用 64 位元 x64 Python。保留整份 ZIP，無須執行包內範例 |
| M 系列 Mac，macOS 15 以上 | **MDC報價1151109** 與 **SorAPI-20231208** | [Rosetta 版](rosetta.md)需 arm64 Python 及系統 Rosetta，不必啟動 Docker |
| Mac 容器版，Intel 或 Apple Silicon | **MDC報價1151109** 與 **SorAPI-20231208** | 依[第 9 課第 2 節](mac.md)安裝並啟動 Docker Desktop 或 Colima，本機須能執行 `linux/amd64` |
| Mac 只需行情或帳務 | 行情只取 MDC，帳務只取 SorAPI | 第 3 步分別選 `--mdc-only` 或 `--sor-only` |

Mac 使用 Linux 元件。Safari 若自動展開 ZIP，請保留下載的原始檔或依第 4 步選取已解壓的 Linux 目錄。SorAPI ZIP 需要永豐提供的**解壓密碼**，請在私人終端機的提示中輸入。切勿輸入交易密碼。程式不保存解壓密碼。

## 2. 安裝 Python 工具

本工具由教學專案透過 [GitHub 發行頁](https://github.com/billiswen-png/sor-mdc-guide/releases/tag/v2.6.0)提供，套件名稱是 `sor-mdc-guide`，安裝後的指令叫 `sormdc`。請使用下方完整網址，避免誤裝其他同名套件。需要 Python 3.11 以上，建議 3.13。

**已在虛擬環境中的讀者**，只需執行自己平台的 `python -m pip install` 那一行。第一次使用 Python 的讀者依序執行以下各行，擇一平台即可。網址尾端的 SHA-256 讓 pip 核對下載內容。

### Windows PowerShell

先安裝 [Python 3.13 x64](https://www.python.org/downloads/windows/)。第二行只調整目前 PowerShell 的指令搜尋路徑，無須變更系統執行原則。

```powershell
py -3.13 -m venv "$HOME\.venvs\sormdc"
$env:Path = "$HOME\.venvs\sormdc\Scripts;$env:Path"
python -m pip install --no-index "https://github.com/billiswen-png/sor-mdc-guide/releases/download/v2.6.0/sor_mdc_guide-2.6.0-py3-none-any.whl#sha256=df9fd0cabe988ed7a2da9a0364d419dc38b3e901dde6b920f6e31910b3bf1192"
sormdc --version
```

### Apple Silicon 終端機

確認 `python3 -c "import platform; print(platform.machine())"` 顯示 `arm64`。本版使用系統 Rosetta 和官方 Linux SDK。[完整教學與疑難排解](rosetta.md)說明系統需求和分 K 試載方式。

```bash
python3 -m venv "$HOME/.venvs/sormdc-rosetta"
source "$HOME/.venvs/sormdc-rosetta/bin/activate"
python -m pip install --no-index "https://github.com/billiswen-png/sor-mdc-guide/releases/download/v2.6.0/sor_mdc_guide-2.6.0-py3-none-macosx_15_0_arm64.whl#sha256=50e331c51cdba0bf3a7c174f20b962a8341bcbbe8bc631418ad56fa550df8475"
sormdc --version
```

### Mac 終端機，使用 Docker 的通用版

安裝 [Python 3.11 以上版本](https://www.python.org/downloads/macos/)。開啟「終端機」後執行。

```bash
python3 -m venv "$HOME/.venvs/sormdc"
source "$HOME/.venvs/sormdc/bin/activate"
python -m pip install --no-index "https://github.com/billiswen-png/sor-mdc-guide/releases/download/v2.6.0/sor_mdc_guide-2.6.0-py3-none-any.whl#sha256=df9fd0cabe988ed7a2da9a0364d419dc38b3e901dde6b920f6e31910b3bf1192"
sormdc --version
```

應顯示 `sormdc 2.6.0`。以後開新終端機，只要重做自己平台的**第二行**即可。無須每次安裝、切到教材目錄或重新下載 SDK。

### 離線電腦

先下載[Apple Silicon 版](https://github.com/billiswen-png/sor-mdc-guide/releases/download/v2.6.0/sor_mdc_guide-2.6.0-py3-none-macosx_15_0_arm64.whl#sha256=50e331c51cdba0bf3a7c174f20b962a8341bcbbe8bc631418ad56fa550df8475) 或[通用版](https://github.com/billiswen-png/sor-mdc-guide/releases/download/v2.6.0/sor_mdc_guide-2.6.0-py3-none-any.whl#sha256=df9fd0cabe988ed7a2da9a0364d419dc38b3e901dde6b920f6e31910b3bf1192)，核對發行頁摘要後，將檔案帶到目標電腦。在已啟用的虛擬環境內，切換到含有檔案的資料夾。下方以通用版為例，Rosetta 版請換成已下載的檔名。首次設定需先連網準備 Linux 執行檔案。安裝檔 不含券商程式庫，也不需另抓其他 Python 套件。

```bash
python -m pip install --no-index ./sor_mdc_guide-2.6.0-py3-none-any.whl
```

若是下載整份[教材 ZIP](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)，亦可在解壓後的根目錄把各行的 `sormdc` 換成 `python -m sormdc`。兩種方式共用本機設定。

## 3. 自動配置並試載

在同一個終端機執行。首次設定時以下載資料夾為起點，只比對符合套件名稱或官網檔案代號的 ZIP。找不到時會提示輸入或拖入檔案。實際資料夾若有重新導向，可用第 4 步指定。

<!-- setup-picker -->

Windows 或 Mac 同時需要兩套服務時，使用下面兩行。Mac 僅需單一服務時，第一行改用 `sormdc setup --mdc-only` 或 `sormdc setup --sor-only`。單一服務設定會成為目前啟用的設定，日後要同時使用兩套服務請重新設定兩者。

```bash
sormdc setup
sormdc doctor
```

**Rosetta 版**首次設定會下載所選服務的執行檔案並核對摘要。SOR 約 42 MB，MDC 約 44 MB。從 v2.4.3 升級可以沿用現有檔案。從 v2.4.2 升級的 SOR 使用者請依[升級步驟](rosetta.md)連網重跑一次 `setup`。備齊此版本的快取後可用 `sormdc setup --offline`。請勿加上 `--context`。

**Mac 容器版**第一次使用若缺少指定版本的 Python 映像，會透過本機 Docker 下載。要完全離線時，請先依[第 9 課](mac.md)備妥固定映像，再執行 `sormdc setup --offline`。試載使用停用網路的暫存容器，不掛載家目錄。

| 看到的結果 | 可以確認什麼 |
| --- | --- |
| `MATCH` | Windows 核對 7 個必要檔案。Mac 完整設定核對 4 個，單獨 MDC 為 1 個，單獨 SOR 為 3 個 |
| `MDC handle OK`、`SOR client OK` | 所選元件可建立物件。只設定一項服務時只會顯示該項 |
| `PROBE OK` 與 `SETUP OK` | 元件已試載並釋放，設定已啟用。失敗時不切換到新設定 |
| `DOCTOR OK` | 已從儲存位置重新驗證並試載。帳戶權限及連線仍需下一課另行確認 |
| `FILES OK` | 只執行了 `sormdc doctor --files-only`。適合先排查檔案，尚未確認可以載入 |

## 4. 自訂下載資料夾或元件路徑

下列是不同的操作選項，選符合情況的一組即可。路徑含空格要保留指令內的雙引號，依提示輸入時請使用完整路徑。

### Windows 指定 PySor

```powershell
$SDK = Read-Host "PySor ZIP 或含七個必要檔案的目錄"
sormdc setup --sdk "$SDK"
sormdc doctor
```

若要搜尋另一個下載資料夾，使用下列指令。

```powershell
$DIR = Read-Host "存放官方 ZIP 的資料夾"
sormdc setup --downloads "$DIR"
```

### Mac 容器版指定兩個套件與本機引擎

[Rosetta 版的自訂路徑](rosetta.md)只需提供官方元件位置。

若已有授權解壓目錄，MDC 填含 `libMDCApi.so` 的 `lib64`，SOR 填含 `libSorApi.so.0` 及相依檔案的 `C++-64`。兩者也都可選原始 ZIP。`docker context ls` 只需確認一次，請選擇本機引擎。

```bash
docker context ls
printf 'Docker context 名稱 ' && read -r CTX
printf 'MDC ZIP 或 lib64 目錄 ' && read -r MDC
printf 'SorAPI ZIP 或 C++-64 目錄 ' && read -r SOR
sormdc setup --context "$CTX" --mdc-sdk "$MDC" --sor-sdk "$SOR"
sormdc doctor
```

若兩個 ZIP 放在相同目錄，可一次指定。

```bash
printf '存放官方 ZIP 的資料夾 ' && read -r DIR
sormdc setup --downloads "$DIR"
```

## 5. 找不到指令或試載失敗

| 現象 | 處理方式 |
| --- | --- |
| 找不到 `sormdc` | 重做第 2 步的第二行，再用 `python -m pip show sor-mdc-guide` 確認環境。也可用 `python -m sormdc doctor` |
| pip 顯示雜湊不符 | 停止安裝。回發行頁核對版本與摘要，重新下載同一版本。保留 SHA-256 檢查 |
| `REVIEW` 或版本不符 | 檢查是否重新壓縮、平台混用或官網換版。先核對[套件版本](sdk.md)，不要用改檔名的方式跳過檢查 |
| 缺少檔案或讀取失敗 | 關閉正在解壓或占用檔案的應用程式。確認本機私人目錄的讀寫權限，以第 4 步明確指定原件重建 |
| Windows 架構不合或 DLL 無法載入 | 確認 Python 是 x64，保留完整 PySor ZIP。若安全軟體攔截，向資訊人員確認檔案來源和允許方式 |
| Apple Silicon 版試載失敗 | 核對 [Python 架構、系統 Rosetta 和檔案快取](rosetta.md) |
| Mac 容器版 Docker 未就緒 | 先啟動引擎，用 `docker context ls` 和 `docker version` 確認本機 Server 正常。多個引擎時以 `--context` 指定，不能使用遠端引擎 |
| Mac 顯示 `exec format error` 或映像錯誤 | 依[容器建置](mac.md)確認支援 Linux amd64，必要時重新準備指定映像。檢查網路後再執行 setup |
| 查帳時提示服務未設定 | 確認是否只裝 MDC。改用第 4 步同時指定兩套元件，通過 doctor 後再查詢 |
| `DOCTOR OK` 但無法登入 | 試載沒有驗證帳密、服務端點和帳戶權限。請查[登入與授權排查](troubleshooting.md)，避免反覆登入 |

## 6. 更新與移除

工具將通過檢查的必要元件及目前設定保存在家目錄的 `.sor-mdc-guide/sdk`。不保存交易帳密、券商連線資訊或 ZIP 解壓密碼。請勿將此目錄提交到 Git、傳給同學或放進共用映像。

- **日常使用**　同一組元件重跑 `setup` 會沿用已驗證的副本。收到官方新檔時，先確認教材支援該版本，再指定第 4 步的路徑。若新設定失敗，先前的設定仍保留。
- **更新 Python 工具**　從[發行頁](https://github.com/billiswen-png/sor-mdc-guide/releases)取得新版 wheel 與當版安裝指令。裝好後核對 `sormdc --version` 並重跑 `sormdc doctor`。
- **移除工具**　在相同虛擬環境執行 `python -m pip uninstall sor-mdc-guide`。此動作保留 SDK、計數與自己的行情及帳務。若要移除快取，先關閉使用中的程式，只移除 `.sor-mdc-guide/sdk` 子目錄，保留上層每日用量。

[下一課　第一次使用 sormdc](terminal.md)　·　[以原始碼執行](setup.md)　·　[每日用量](usage.md)
