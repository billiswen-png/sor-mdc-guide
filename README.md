# 永豐期貨 SOR / MDC 技術手冊

用 Python 在 Windows 或 Mac 上連接永豐期貨。從第一筆行情訂閱開始，建立分 K、核對國外沖銷，並在本機進行回測與即時模擬。這份非官方手冊提供唯讀查詢與研究工具，程式不送出交易委託。

[閱讀教學網站](https://billiswen-png.github.io/sor-mdc-guide/)　·　[下載學員版 ZIP](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)　·　[匯入 CSV 與 Excel](docs/statement.md)　·　[搜尋 API](docs/reference.md)

![SOR 與 MDC 技術手冊首頁](assets/sor-mdc-guide.png)

## 用 pip 安裝 sormdc

[Windows 與 Mac 安裝步驟](docs/install.md)　·　[唯讀指令與用量](docs/terminal.md)　·　[下載 v2.8.0](https://github.com/billiswen-png/sor-mdc-guide/releases/tag/v2.8.0)

先向[永豐期貨](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)下載獲授權的 SDK，將 ZIP 原檔留在「下載項目」。兩種安裝方式都使用 Python 3.11 以上。請依電腦選擇其中一種。

### Apple Silicon｜Rosetta 版

M 系列 Mac、macOS 15 以上、arm64 Python 和系統 Rosetta。另備 MDC、SorAPI 的 Linux x86-64 套件。第一次設定需要連網下載執行檔案，無須安裝 Docker。詳見 [Apple Silicon 完整教學](docs/rosetta.md)。

```bash
python3 -m venv "$HOME/.venvs/sormdc-rosetta"
source "$HOME/.venvs/sormdc-rosetta/bin/activate"
python -m pip install --no-index "https://github.com/billiswen-png/sor-mdc-guide/releases/download/v2.8.0/sor_mdc_guide-2.8.0-py3-none-macosx_15_0_arm64.whl#sha256=66adda21a21266d24b22306a3f0fe2025ce1c8bfd17bc41e55d298f77a9755d4"
sormdc setup
sormdc doctor
```

**升級到 v2.8.0**　已配置 v2.4.3、v2.4.4、v2.5.0、v2.6.0 或 v2.7.0 的 Mac 可沿用 SDK 與執行檔案，安裝後先跑 `sormdc doctor`。若從 v2.4.2 升級或缺少檔案，請依 [Mac 安裝步驟](docs/rosetta.md)完成 `setup`。

先用 `python -I -m sormdc.verify --service sor --repeat 5` 離線檢查建立與釋放，全程不登入。[Mac 行情與帳務實測](docs/verification.md)列出正式 SOR 登入、同戶國內與國外美元權益、正常登出的結果，也示範如何驗證 MDC 訂閱與歷史一分 K。

**[日盤監測與分 K 回補](docs/day.md)**　Windows 與 Apple Silicon Rosetta 版可使用 `sormdc.watch_day` 持續接收 TXF 近月、同約重連，在本機核對並匯出 1、5、15 分 K。先用 `python -I -m sormdc.day` 離線試載。另見 [Mac 效能與驗證](docs/timing.md)。

**[收盤後核對 300 根一分 K](docs/postclose.md)**　以 `sormdc.recheck_day` 比對同約歷史和逐筆。實測 299 根具原廠收盤旗標，另 1 根以逐筆重建。保留原始資料庫，另存 1、5、15 分 K。另見 [Mac 記憶體用量與測試](docs/memory.md)。

**[期交所逐筆交叉驗證](docs/taifex.md)**　用 `sormdc taifex` 或 `sormdc.crosscheck_day` 自動下載指定日的公開成交檔，逐根比對同月份 MDC 價量。可等待一般日盤檔、離線重算、列出分鐘差異。已有完成列時，券商電文 0 次。

**[夜盤逐筆紀錄與斷線回補](docs/night.md)**　從 13:01 的成交量差異學習處理訂閱起始分鐘。用 `sormdc night` 記錄同約重連、分段保存逐筆並與期交所核對。12 月 29 日夜盤共 840 分鐘，828 根有成交的 K 線三方相符，12 分鐘無成交，三個訂閱起始分鐘的成交量差額都為零。

[MDC 斷線與恢復訂閱](docs/reconnect.md)提供可執行的 `sormdc.watch_quotes` 範例與兩次 TCP 中斷的盤中紀錄。執行 `python -I -m sormdc.watch` 可離線試載。正式觀察預設不重連，可選擇最多兩次，只恢復原契約的訂閱。

### Windows 或 Mac 容器環境｜通用版

Windows x64 請準備 PySor。Intel Mac 或已使用容器的 Mac 請準備 MDC 與 SorAPI，並先啟動本機 Docker。在[已啟用的虛擬環境](docs/install.md)中執行。

```bash
python -m pip install --no-index "https://github.com/billiswen-png/sor-mdc-guide/releases/download/v2.8.0/sor_mdc_guide-2.8.0-py3-none-any.whl#sha256=e2646945e8ef3a9d0a38e99761ce2dc306217b24a09e3721a592a4f41dc95ab4"
sormdc setup
sormdc doctor
```

看到 `DOCTOR OK` 代表元件可以建立並釋放，以上操作不登入。只要執行本機對帳或策略分析，安裝後即可使用 `sormdc reconcile --help` 或 `sormdc paper --help`。

## 在 Python 使用行情與帳務

[01C 完整教學](docs/pythonapi.md)　·　[行情、快照與分 K](examples/market.py)　·　[兩項國內與七項國外帳務](examples/accounts.py)

先試載已設定的元件。這段程式不需要帳密，電文 0 次。

```python
import sormdc

with sormdc.Client() as api:
    print("MDC", api.probe("mdc"))
    print("SOR", api.probe("sor"))
```

下載學員版 ZIP 並解壓，在含有 `examples` 的目錄選一項執行。程式會提示輸入登入資料，請勿將帳密寫進檔案。

```bash
python -I examples/market.py --minutes 60 --seconds 15
python -I examples/accounts.py QBal
python -I examples/accounts.py QBalF --currency USD
```

行情範例登入一次，查主檔、快照、歷史一分 K 並訂閱即時更新，合計 5 次。兩條帳務指令各 2 次。Mac 透過本機 Linux amd64 環境執行官方 SDK。

## 我想完成哪件事

| 目的 | 依序操作 | 驗收重點 |
| --- | --- | --- |
| 第一次使用 | [認清介面](docs/start.md) → [pip 安裝](docs/install.md) → [核對版本](docs/sdk.md) | 確認主機、權限與套件版本 |
| Windows | [安裝與登入](docs/connect.md) → [即時行情](docs/quotes.md) → [國內帳務](docs/ledger.md) | Python x64 與原生套件 |
| Apple Silicon | [Rosetta 安裝](docs/rosetta.md) → [Python API](docs/pythonapi.md) | 在終端機用 `sormdc` 連接官方 Linux SDK |
| Mac 容器版 | [本機容器](docs/mac.md) → [即時行情](docs/macquotes.md) → [國內帳務](docs/macledger.md) | Intel 或 Apple Silicon 運行 Linux amd64 元件 |
| 國外帳務 | [七項唯讀查詢](docs/foreign.md) → [排查空表](docs/diagnose.md) → [QHOIF 分段下載](docs/reconcile.md) | 逐段保存、比對成交與平倉日，分商品與幣別核對費稅及淨損益 |
| 逐筆對帳 | [匯入永豐期貨對帳單](docs/statement.md) → [追查差異](docs/exceptions.md) | 核對跨月成交與平倉，定位費稅、已實現損益及疑似漏列、重複紀錄 |
| 建立行情庫 | [歷史](docs/history.md) → [K 線](docs/candles.md) → [即時更新](docs/follow.md) → [品質報告](docs/review.md) | 使用 MDC 下載的行情，先檢查缺漏 |
| 研究策略 | [策略](docs/strategy.md) → [成本](docs/backtest.md) → [即時模擬](docs/paper.md) → [績效](docs/performance.md) | 行情取自 MDC，成交與成本由模型估算 |
| 風控與驗證 | [停損停利](docs/stops.md) → [部位](docs/sizing.md) → [日損](docs/daily.md) → [比較](docs/compare.md) → [最佳化](docs/optimize.md) → [樣本外](docs/split.md) → [滾動驗證](docs/walk.md) → [稽核](docs/audit.md) | 凍結參數，留出最後一段 |

## 國外沖銷對帳

先用 [QHOIF 下載歷史沖銷](docs/reconcile.md)，再準備同一帳戶的國外沖銷逐筆對帳單。[第 11D 課](https://billiswen-png.github.io/sor-mdc-guide/statement.html)提供可複製的雙平台指令，協助核對 Excel 表頭、日期系統與幣別。完成後可從報告中的差異連回原始列號。

![國外沖銷明細的檢查狀態，個人交易資訊已隱去](assets/qhoif-review.png)

## 開始前

1. 下載學員版，解壓後可直接開 `handbook/index.html`。CLI 需 Python 3.11 以上，另從[永豐期貨](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)取得與平台相符的套件。登入只在私人終端機進行。
2. 使用與帳戶授權相符的 SOR 或 MDC 連線資料。交易明細和行情留在本機，請勿上傳帳密、原始電文或個人報表。
3. [每日合計最多 1,000 次](docs/usage.md)。本機計數不涵蓋其他裝置與軟體，事先計入其他用量。`QHOIF` 新批次預留一次登入加分段數，已完成批次不重查。
4. `inspect`、`preflight` 和 `audit` 只讀本機檔案。查詢空表時先核對權限與範圍，缺少獨立帳單時只能驗算回傳資料。

[雙平台指令](docs/commands.md)　·　[異常排除](docs/troubleshooting.md)　·　[教學驗收](docs/teaching.md)　·　[來源限制](docs/sources.md)　·　[貢獻說明](CONTRIBUTING.md)
