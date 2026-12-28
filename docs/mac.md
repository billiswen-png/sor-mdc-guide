# 09　Mac 容器環境與元件驗證

**M 系列 Mac 可直接選用 [Rosetta 安裝指南](rosetta.md)**，透過 `sormdc setup` 完成配置。以下步驟供 Intel Mac 或選用 Docker 的讀者使用。

使用 [通用 wheel](install.md)的讀者，先依下方第 2 節備妥本機 Docker。`sormdc setup` 會準備映像並試載元件，完成後看[共用指令](terminal.md)。

在 [Windows 與 Mac 指令選單](commands.md)找出所需動作、先決條件與預留次數。[版本稽核](coverage.md)可用來比對手上的官方檔案。

> **[每日用量](usage.md)**　課程暫定每天合計最多 1,000 次。開始前可先看[第 00 課](start.md)。本機試載不計次，連線用量留在 Mac，刪除容器不會清除紀錄。

在 Mac 的「終端機」輸入 Python 指令，用本機 Linux 容器載入永豐期貨的 SOR 和 MDC。這一課結束時，你將確認程式庫能建立並釋放連線物件，全程不需要登入券商。只有行情授權的人可以只做 MDC。

> **先選對套件。** 本課使用兩份官方發行包中的 Linux x86-64 程式庫。無須 Windows、PySor、Xcode 或自行編譯。這是非官方教學適配，並未取得供應商對特定 Mac 或虛擬化環境的相容性保證。請先核對[使用同意書](https://www.sinotrade.com.tw/newweb/signCenter/F_openApi/)與帳戶授權。

```text
Mac 終端機
  ↓ python3 -m maclab
核對官方 ZIP 或 Linux 程式庫
  ↓ 本機 Docker
Linux amd64 暫存容器
  ├─ MDC → 快照與即時行情
  └─ SOR → 權益與未平倉
```

完成試載後，可用 [Python API](pythonapi.md) 連接 MDC 與 SOR。

## 1. 解壓教材並確認 Python

1. 下載[完整教材 ZIP](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)。若 Safari 已自動解壓，直接使用解壓後的資料夾。
2. 安裝 [Python 官方 macOS 版本](https://www.python.org/downloads/macos/)。建議 3.13 的 universal2 安裝程式，本機至少需 3.11。已裝合適版本可略過。只用標準函式庫。
3. 在 Finder 選取教材資料夾，按右鍵，選「服務」中的「新增位於檔案夾位置的終端機視窗」。也可以開啟「終端機」，輸入 `cd ` 後把資料夾拖進視窗，再按 Return。
4. 每行指令分別執行。若看不到 `maclab`，先確認所在目錄與教材版本。

```bash
pwd
ls -d maclab lab live reconcile
uname -m
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python3 -m maclab --help
```

最後應顯示可用子命令，尚未載入任何券商檔案。`arm64` 通常是 Apple Silicon，`x86_64` 通常是 Intel。若終端機以轉譯模式執行，請用「 → 關於這台 Mac」的晶片資訊選安裝包。

## 2. 選擇一種本機 Docker 環境

已安裝其中一種時，直接啟動它。以下兩種方式擇一，保留同一個終端機視窗。

### A　Docker Desktop

從 [Docker 官方安裝頁](https://docs.docker.com/desktop/setup/install/mac-install/)選 Apple silicon 或 Intel chip 版本。將 Docker 放進「應用程式」並開啟，依安裝提示完成設定，等引擎就緒。

- **Apple Silicon** 需要能執行 `linux/amd64`。若效能或啟動有問題，可在 Settings → General 選 Apple Virtualization framework，並在系統支援時啟用 [Rosetta 的 x86_64/amd64 模擬](https://docs.docker.com/desktop/settings-and-maintenance/settings/)。Docker VMM 的選項不同。
- **Intel Mac** 使用 Intel 版，無須啟用 Rosetta。兩種晶片都要用本機 Linux 容器，無須下載其他 CPU 版的券商檔案。

```bash
docker context ls
CTX=desktop-linux
docker --context "$CTX" version
```

若名稱不同，以清單中對應本機 Docker Desktop 的名稱替換 `desktop-linux`。應同時看到 Client 和 Server。

### B　Colima

適合慣用終端機、已使用 [Homebrew](https://brew.sh/) 的人。[Colima 安裝說明](https://colima.run/docs/installation/)及[虛擬化設定](https://colima.run/docs/configuration/)可供核對。已使用現成的本機 Colima 時直接從 `docker context ls` 查名稱，不必另開環境。

```bash
brew install colima docker
```

Apple Silicon 且系統可用 VZ 與 Rosetta 時，執行下面這一行。若系統要求安裝 Rosetta，請先閱讀 Apple 的提示。

```bash
colima start --profile sorclass --runtime docker --vm-type vz --vz-rosetta --activate=false
```

Intel Mac 使用這一行即可。

```bash
colima start --profile sorclass --runtime docker --activate=false
```

確認引擎與名稱。下列設定只影響這個終端機的變數，無須切換全域 Docker 環境。

```bash
docker context ls
CTX=colima-sorclass
docker --context "$CTX" version
```

## 3. 下載 Python 映像與驗證架構

```bash
python3 -m maclab prepare --context "$CTX"
```

`prepare` 會從 Docker Hub 下載[固定摘要的 Python 映像](../maclab/container.py)，接著用禁網容器驗證架構和型別。以後確認環境只需執行下列指令，不會主動拉取映像。

```bash
python3 -m maclab doctor --context "$CTX"
```

預期看到 `Linux x86_64 | Python 3.13.18 | ABI OK`。即使 `uname -m` 是 `arm64`，容器內也要看到 `x86_64`。ABI 是程式和程式庫對欄位大小及位置的約定。此步尚未測試券商元件。

## 4. 取得永豐期貨 Linux 套件

到[永豐期貨下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)搜尋表內名稱。只下載有權限的服務。保留官方 ZIP，存放在教材目錄以外的私人資料夾。

| 官網項目 | 本版讀取的位置 | 用途 |
| --- | --- | --- |
| [MDC報價1151109](https://www.spf.com.tw/upload/sinopac/spfDownloadContent/1a1bf41478b000008247.zip) | 內層 `mdcapi_linux_0.9.14.10.tar.gz` → `lib64/libMDCApi.so` | 行情 |
| [SorAPI-20231208](https://www.spf.com.tw/upload/sinopac/spfDownloadContent/18c5c1d354500000698f.zip) | `SorAPI.20231208/SorAPI.20170829/Linux Sample/C++-64` | 帳務，含 SOR 與兩個相依程式庫 |

若 Safari 會自動解壓，可改在終端機用下列指令下載。請勿覆蓋自己的舊檔。下列命令只在檔案不存在時下載，未取得某項授權時略過該行。

```bash
mkdir -p -m 700 "$HOME/sor-mdc-sdk"
MDC="$HOME/sor-mdc-sdk/MDC.zip"
SOR="$HOME/sor-mdc-sdk/SorAPI.zip"
test -e "$MDC" || curl -fL "https://www.spf.com.tw/upload/sinopac/spfDownloadContent/1a1bf41478b000008247.zip" -o "$MDC"
test -e "$SOR" || curl -fL "https://www.spf.com.tw/upload/sinopac/spfDownloadContent/18c5c1d354500000698f.zip" -o "$SOR"
```

若已從瀏覽器下載，將兩個變數改為實際路徑，例如在終端機輸入 `MDC=` 後直接把檔案拖進去，再按 Return。

**SOR ZIP 有加密。** 程式先核對 ZIP，才會在本機要求輸入券商提供的**解壓密碼**。此密碼只用於開啟檔案，每次使用該 ZIP 都會重新詢問。請勿輸入交易密碼。未取得解壓授權時，先向[永豐期貨](https://www.spf.com.tw/contactUs/list.html)確認。

若已依授權解壓，可將 `MDC` 指到包含 `libMDCApi.so` 的 `lib64` 目錄，`SOR` 指到包含以下三個實體檔案的 `C++-64` 目錄。程式直接比對內容，不依賴解壓軟體是否保留短檔名連結。

- `libSorApi.so.0.0.1`
- `libns.so.0.0.1`
- `libccgnu2-1.3.so.1.0.5`

## 5. 檢查並試載，還不登入

`check` 僅比對檔案。`probe` 會重新檢查，然後在**禁網**容器中建立及釋放元件。可直接選與自己授權相符的一組指令。

**同時有 MDC 和 SOR**

```bash
python3 -m maclab check --mdc-sdk "$MDC" --sor-sdk "$SOR"
python3 -m maclab probe --context "$CTX" --mdc-sdk "$MDC" --sor-sdk "$SOR"
```

**只有 MDC**

```bash
python3 -m maclab probe --context "$CTX" --mdc-sdk "$MDC"
```

**只有 SOR**

```bash
python3 -m maclab probe --context "$CTX" --sor-sdk "$SOR"
```

下面是 Apple Silicon Mac 上以 Colima、官方 MDC ZIP 和已解壓 SOR Linux 元件做雙服務試載的實測輸出。

```text
MATCH Linux x86_64 | 4 個必要檔案符合教材版本。
Linux x86_64 | Python 3.13.18 | ABI OK
MDC Linux 0.9.14.10
MDC handle OK
SOR client OK
PROBE OK | 已建立及釋放兩個元件，未發出登入請求。
```

單做 MDC 是 1 個檔案，單做 SOR 是 3 個。看到 `PROBE OK` 才繼續。若更換終端機，請回教材根目錄，重新執行 `source .venv/bin/activate` 並重設 `CTX`、`MDC`、`SOR`。

[下一課　Mac 訂閱即時行情](macquotes.md)　·　[直接查帳務](macledger.md)　·　[排除問題](troubleshooting.md)　·　[技術依據](sources.md)
