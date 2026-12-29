# 09R　Apple Silicon 用 pip 安裝 SOR 與 MDC

在 M 系列 Mac 上，先用 `pip` 安裝 `sormdc`，再讓 `setup` 設定永豐期貨的 Linux x86-64 程式庫。Python 程式可直接 `import sormdc`。這條路徑使用系統的 Rosetta 與 [elfuse](https://github.com/sysprog21/elfuse) 執行 SDK，無須啟動 Docker Desktop、Colima 或 Windows。

## 1. 確認電腦和檔案

打開「終端機」並執行以下指令。預期依序看到 `arm64`、macOS 15 以上，以及 Python 3.11 以上與 `arm64`。

```bash
uname -m
sw_vers -productVersion
python3 -c "import platform, sys; print(sys.version.split()[0], platform.machine())"
```

- 若是 Intel Mac，請用[容器版](mac.md)。若是 M 系列但 Python 顯示 `x86_64`，請用 [macOS universal2 Python](https://www.python.org/downloads/macos/) 及一般的終端機重建環境。
- 需要系統提供的 [Rosetta for Linux](https://developer.apple.com/documentation/virtualization/running-intel-binaries-in-linux-vms)。macOS 27 起內建 Linux 翻譯支援，較早版本若提示缺少元件，請依 [Apple 的安裝說明](https://support.apple.com/zh-tw/102527)處理。受管理的電腦請先確認可使用虛擬化功能。
- 從[永豐期貨下載專區](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)取得獲授權的 **MDC報價1151109**、**SorAPI-20231208**。將兩個原始 ZIP 放入「下載項目」。若 Safari 自動解壓，可在第 3 步指定元件目錄。

## 2. 安裝 Apple Silicon 版

為這個版本建立獨立的 Python 環境，方便和其他專案分開。安裝檔由 GitHub Releases 提供。請完整複製含 SHA-256 的網址。

```bash
python3 -m venv "$HOME/.venvs/sormdc-rosetta"
source "$HOME/.venvs/sormdc-rosetta/bin/activate"
python -m pip install --no-index "https://github.com/billiswen-png/sor-mdc-guide/releases/download/v2.8.0/sor_mdc_guide-2.8.0-py3-none-macosx_15_0_arm64.whl#sha256=66adda21a21266d24b22306a3f0fe2025ce1c8bfd17bc41e55d298f77a9755d4"
sormdc --version
```

看到 `sormdc 2.8.0` 後進入下一步。之後重開終端機，只要重做 `source` 那行。離線安裝 wheel 時可先下載[Apple Silicon 安裝檔](https://github.com/billiswen-png/sor-mdc-guide/releases/download/v2.8.0/sor_mdc_guide-2.8.0-py3-none-macosx_15_0_arm64.whl#sha256=66adda21a21266d24b22306a3f0fe2025ce1c8bfd17bc41e55d298f77a9755d4)，再執行 `python -m pip install --no-index "$HOME/Downloads/sor_mdc_guide-2.8.0-py3-none-macosx_15_0_arm64.whl"`。首次建置仍須取得第 3 步的執行檔案。

**已使用 v2.4.3、v2.4.4、v2.5.0、v2.6.0 或 v2.7.0**　啟用原本的虛擬環境，執行上面的 `pip install` 和版本檢查即可升級。保留原有 SDK 和執行檔案，先跑 `sormdc doctor`，通過後可直接到第 4 節。若檔案不全，再依第 3 節補齊。

若要核對收盤缺口，請依 [09W](postclose.md)另存結果，正式操作每輪預留 6 次。[09X](memory.md)提供不登入的記憶體檢查。

[12A 期交所驗證](taifex.md)可直接使用現有日盤資料夾，執行 `sormdc taifex --help` 檢視自動下載流程。

## 3. 配置官方 SDK

```bash
sormdc setup
sormdc doctor
sormdc bars probe
```

`setup` 先核對 SDK。若需開啟 SorAPI ZIP，請在提示時輸入原廠提供的**壓縮檔密碼**。此步驟不需要交易帳號或登入密碼。第一次會從 Docker Hub 的官方 Python 映像取得固定版本的檔案層，SOR 約 42 MB、MDC 約 44 MB，兩項合計約 86 MB。工具核對每一份 SHA-256，僅取出該服務所需的 Python 和系統程式庫。下載和試載都不送券商電文。

**從 v2.4.2 升級**　安裝新版 wheel 後，請連網執行一次 `setup`，保持原來的服務選擇。已有雙服務設定時，只需補下載 SOR 的兩個檔案層。請保留原本的 SDK 目錄。若只裝 SOR，請用 `sormdc setup --sor-only` 並略過 `bars probe`。

遇過斷線後逾時的讀者，可先做五次獨立試載。看到 `SOR 試載 OK 5/5` 再進入 [09S 帳務實測](verification.md)。這個指令只檢查建立、釋放和程序退出，無須輸入登入資料。

```bash
python -I -m sormdc.verify --service sor --repeat 5
```

| 看到的結果 | 可以確認的事 |
| --- | --- |
| `MATCH` | 雙服務共 4 個 SDK 檔案符合版本，單裝行情 1 個、帳務 3 個 |
| `Apple Silicon`、`Rosetta + elfuse` | 正在使用本章的執行方式 |
| `MDC handle OK`、`SOR client OK` | 各服務可建立連線物件 |
| `PROBE OK`、`DOCTOR OK` | 所選服務已完成離線試載及資源釋放 |
| `request=104 candle=100` | Linux 版歷史查詢及分 K 結構大小符合預期 |

只使用行情請執行 `sormdc setup --mdc-only`。只使用帳務請執行 `sormdc setup --sor-only`，並略過 `bars probe`。已有完整快取，可用 `sormdc setup --offline`。不必指定 `--context`。

**自訂路徑。** 已解壓的 MDC 請選含 `libMDCApi.so` 的 `lib64`，SOR 請選含 `libSorApi.so.0` 等三個程式庫的 `C++-64`。以下兩個提示也可以輸入完整 ZIP 路徑。

```bash
printf 'MDC 完整路徑 ' && read -r MDC
printf 'SorAPI 完整路徑 ' && read -r SOR
sormdc setup --mdc-sdk "$MDC" --sor-sdk "$SOR"
sormdc doctor
```

## 4. 在 Python 做第一次檢查

把下列程式存為 `check_sdk.py`，在已啟用的環境執行 `python -I check_sdk.py`。不要將程式命名為 `sormdc.py`。只有一套 SDK 時，保留對應的那行即可。

```python
import sormdc

with sormdc.Client() as api:
    print("MDC", api.probe("mdc"))
    print("SOR", api.probe("sor"))
```

兩行回傳 `True` 代表離線檢查完成。登入、行情權限與帳務回覆需要另外核對。

## 5. 依需求連線

要從行情到帳務做一次完整核對，請選[09S　行情與帳務實測](verification.md)。兩項服務各登入一次，合計最多 8 次。下表提供個別練習，無須再逐行重做。

早盤剛開市時，可用 `--start`、`--end` 指定已交易時段下載歷史資料，再訂閱現在的行情。09S 也示範如何區分「SOR 權益查詢成功」、「SDK 回報斷線」及「物件釋放完成」。

先執行 `sormdc usage`，確認[每日上限與其他裝置用量](usage.md)。下表各行都會重新登入，只選需要的一行即可。請在私人終端機操作，依提示輸入券商提供的主機與埠、登入代號和密碼。SOR 還會要求 `AppName`、`AppVersion` 與 `SysId`。

| 目的 | 指令 | 預留次數 |
| --- | --- | ---: |
| 僅確認行情登入 | `sormdc mdc --login-only` | 1 |
| 僅確認帳務登入 | `sormdc sor --login-only` | 1 |
| 選取 TXF 合約並觀察即時行情 | `sormdc mdc --root TXF --seconds 30` | 4 |
| [09T 盤中觀察，最多恢復一次原契約](reconnect.md) | `python -I -m sormdc.watch --live --nearest --seconds 120 --reconnects 1` | 6 |
| [09U 日盤試載](day.md) | `python -I -m sormdc.day` | 0 |
| 下載最近 60 分鐘已結束的一分 K | `sormdc bars history --root TXF --minutes 60` | 3 |
| 查國內權益 | `sormdc sor --task QBal` | 2 |
| 查國外美元權益 | `sormdc sor --task QBalF --currency USD` | 2 |

看到行情 `Complete (20)` 或帳務 `ApReady` 後，請依提示選擇合約或帳戶。若遮蔽後無法辨認帳戶，按 Ctrl+C 中止。每日教材用量合計最多 1,000 次。所有範例均為唯讀，沒有下單指令。

[完整 Python 範例](pythonapi.md)涵蓋訂閱、歷史行情和國內外帳務。若要在同一次登入內取得多項資料，請使用 `with sormdc.Client()`。其他章節的 `python3 -m maclab` 是容器版操作。安裝本章的 wheel 後，請直接使用[對照表中的 sormdc 指令](terminal.md)，省略容器及 SDK 路徑參數。

## 6. 常見狀況

| 狀況 | 檢查方式 |
| --- | --- |
| `not a supported wheel` | 確認系統版本及 Python 架構。用 `python -m pip --version` 核對目前的虛擬環境 |
| 提示找不到 Docker | 執行 `python -m pip show sor-mdc-guide` 確認路徑。在專用環境安裝檔名含 `macosx_15_0_arm64` 的版本。若已安裝同版通用 wheel，可在第 2 步的安裝指令加上 `--force-reinstall` |
| 無法下載檔案層 | 檢查可否存取 Docker Hub 公開映像，修復網路後再執行 `sormdc setup`。保留摘要核對，不要改用來路不明的元件 |
| 缺少系統元件、簽章失敗或系統封鎖執行 | 核對 Apple 的系統支援和 GitHub 發行檔摘要。請洽管理員確認執行權限，保留 macOS 安全設定 |
| `doctor` 通過但登入未成功 | 確認端點、服務時段、應用識別、網路與帳戶授權。不要連續嘗試。參考[異常排查](troubleshooting.md) |

**本機檔案。** 官方元件放在 `~/.sor-mdc-guide/sdk`，下載快取放在 `~/.sor-mdc-guide/rosetta-layers`。兩種 Mac 安裝方式分開保存設定，共用每日計數。程式啟動時在私人暫存目錄準備工作檔，工作程序結束後清理。套件未內附永豐 SDK、Apple Rosetta、連線端點或帳密。
