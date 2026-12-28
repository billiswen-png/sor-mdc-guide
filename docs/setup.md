# 01　設定 Python 環境

完成這一課後，你可以在沒有帳號、沒有行情的電腦上重播一次完整流程。上課前先下載練習檔與 Python，教室斷網也能跟著做。

## 1. 下載並找到專案根目錄

1. [下載練習 ZIP](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)，完整解壓。請勿在壓縮檔預覽視窗內操作。
2. 打開 `sor-mdc-guide-main`，找到 `README.md`、`monitor.py`、`lab` 和 `tests`。若只有一層同名資料夾，再進去一層。下載的課堂版還有 `handbook/index.html`，可直接用瀏覽器開啟。
3. Windows 在該資料夾空白處按右鍵，選「在終端機中開啟」。macOS 可在終端機打 `cd` 加一個空格，將資料夾拖進去後按 Enter。Linux 在檔案管理器選「在終端機開啟」。

熟悉 Git 的人可改用這兩行，資料夾會叫 `sor-mdc-guide`。

```bash
git clone https://github.com/billiswen-png/sor-mdc-guide.git
cd sor-mdc-guide
```

## 2. 選擇自己的作業系統

從 [Python 官網](https://www.python.org/downloads/) 安裝 Python 3.11 或更新版本。這是教材的版本要求。券商封裝若有特定版本限制，請另外建立環境。

**Windows PowerShell**

```powershell
py -3 --version
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m lab mdc
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

**macOS 或 Linux**

```bash
python3 --version
python3 -m venv .venv
.venv/bin/python -m lab mdc
.venv/bin/python -m unittest discover -s tests
```

若系統沒有 `py`，先試 `python --version`。只要版本符合，就能把上面的 `py -3` 換成 `python`。沒有安裝 `venv` 的 Linux 可先用 `python3 -m lab mdc` 跑練習。每章使用的都是標準函式庫。[虛擬環境說明](https://docs.python.org/zh-tw/3/library/venv.html)

## 3. 讀懂第一次輸出

開始會看到 `OFFLINE | SIMULATED`，中間經過六行行情事件，最後會看到 `TRADE_UPDATE`。測試輸出應以 `OK` 結束。

| 看到什麼 | 接下來做什麼 |
| --- | --- |
| `No module named lab` | 回到能看見 `monitor.py` 的那一層，再執行 `-m lab` |
| `Ran 0 tests` | 確認 `tests/test_lab.py` 已解壓，並保留 `-s tests` |
| 離線課要求輸入券商密碼 | 立即停止並檢查檔案來源。前五課不需要帳密。只有 [Windows](connect.md) 或 [Mac](mac.md) 的實際登入步驟需要本人帳密 |
| 中文亂碼 | 在 Python 指令名稱後加入 `-X utf8`，例如 `py -3 -X utf8 -m lab mdc` |

## 4. 用同一個環境完成後續課程

後續章節以 `python` 代表剛才的直譯器。你可以在目前終端機啟用環境，或持續使用完整路徑。

- Windows PowerShell 可輸入 `.\.venv\Scripts\Activate.ps1`。若系統不允許執行，直接將 `python` 換成 `.\.venv\Scripts\python.exe`，不需要修改執行政策。
- macOS 或 Linux 可輸入 `source .venv/bin/activate`，或將 `python` 換成 `.venv/bin/python`。
- 每段標為 Python 的練習，都可獨立存成根目錄的 `practice.py`，使用 `python practice.py` 執行。不同課的片段請分開試。

## 5. 先認清三條資料流

| 來源 | 它能回答的問題 | 它無法證明的事 |
| --- | --- | --- |
| MDC | 目前有哪些商品？行情何時改變？ | 你的委託是否成交 |
| SOR 帳務查詢 | 查詢當下帳戶回覆了什麼？ | 某筆成交的完整先後次序 |
| SOR 委託與成交回報 | 某個請求收到什麼回覆？成交了幾口？ | 目前的市場報價 |

**自我檢查**　關掉網路後執行 `python -m lab all`。能看到三段各六步就能進入下一課。第一次只練離線流程，先不用準備 DLL 或憑證。

[下一課　MDC 行情](mdc.md)　·　[Windows 串接](connect.md)　·　[Mac 串接](mac.md)　·　[核對 SDK](sdk.md)
