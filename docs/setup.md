# 01　準備 Python 與私人工作目錄

想直接使用指令工具，請先看 [01A　pip 安裝](install.md)與 [01B　sormdc 使用方式](terminal.md)。本頁說明如何在解壓後的原始碼目錄執行各課 Python 指令。

[下載學員版 ZIP](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)，完整解壓到 Downloads。請在 `sor-mdc-guide-main` 資料夾執行指令，檢查能看見 `bars`、`live`、`reconcile`、`study` 和 `monitor.py`。`handbook/index.html` 可離線閱讀。Python 3.11 以上可執行本機教材，正式連線另需各平台相符套件。

## 1. 測試命令列

Windows 先安裝 [Python 3.13 x64](https://www.python.org/downloads/windows/)，Mac 使用 [Python 3](https://www.python.org/downloads/macos/) 新版本。解壓位置不同時只改第一行。路徑含空白請保留雙引號。

### Windows PowerShell

```powershell
Set-Location "$HOME\Downloads\sor-mdc-guide-main"
py -3.13 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py --version
& $py -m live.usage
& $py -m reconcile --help
```

### Mac 終端機

```bash
cd "$HOME/Downloads/sor-mdc-guide-main"
python3 -m venv .venv
source .venv/bin/activate
python3 --version
python3 -m live.usage
python3 -m reconcile --help
```

這一步使用標準函式庫。看到台北日期、本機計數和對帳子命令後繼續。若顯示找不到模組，先確認不是在 `handbook` 子目錄。新開終端機時回到根目錄，重設 `$py` 或啟用虛擬環境。

## 2. 選擇要連的服務

- 只要國外帳務，完成 [Windows](connect.md) 或 [Mac](mac.md) 的 SOR 測載，接著選[七項查詢](foreign.md)或[歷史對帳](reconcile.md)。不需要啟動行情。
- 只要策略研究，先讀[行情原理](mdc.md)，再下載[有權使用的歷史資料](history.md)。不需要登入帳務。
- 兩者都有時，分開確認成功後再做[整合驗收](integration.md)。任何一邊失敗請記錄停在哪一步，不使用替代數字。

請關閉螢幕分享，以私人本機終端機操作。帳務和行情輸出放在專用目錄，避開 Git 與雲端同步。網站不接受帳密。
