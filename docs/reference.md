# SOR / MDC 指令速查

用名稱、欄位或錯誤碼查用途。**教材有使用**代表原始碼含該呼叫或處理，**文件參考**供讀懂規格，**不執行**標出會改動帳務、委託或其他敏感操作。這裡只查文件，電文 0 次。

[Windows 與 Mac 執行指令](commands.md)　·　[MDC 回呼](mdcapi.md)　·　[SOR 作業](sorapi.md)　·　[核對範圍](coverage.md)

[國外帳務七項查詢](foreign.md)可選平台、幣別和日期，產生一行可複製的唯讀指令。勾選 `--diagnose` 可核對同一回覆的結構，詳見[空表與日期排查](diagnose.md)。

<!-- api-directory -->

## 如何找到正確的一筆

直接查 `QINV` 只顯示國內未平倉。鍵入 `未平倉` 可比較國內外作業。關鍵字用空白分隔，例如 `MDC 歷史`。只輸入數字會比對狀態及函式結果，請再看來源。`3` 在 SOR 和 MDC 的意義不同。請勿貼入帳密、真實回覆或其他私人資料。

在 GitHub 看原始課文時可打開[線上搜尋](https://billiswen-png.github.io/sor-mdc-guide/reference.html)或解壓後的 `handbook/reference.html`。索引和終端機共用[同一份資料](../reference/catalog.py)。`mdcal_` 是回呼型別名稱，實際 listener 成員去掉該前綴。參數順序供閱讀，指標、型別寬度、物件生命週期須依相符標頭確認。

## 用終端機離線查詢

在看得到 `reference` 的教材根目錄執行。第一行列出各類統計，第二行顯示指定函式的用法，第三行列出九個業務查詢，第四行比較同一數值在不同介面的語意。終端機的多個關鍵字需放在一對引號內，例如 `python3 -m reference "MDC 歷史"`。

### Windows PowerShell

```powershell
py -3.13 -m reference
py -3.13 -m reference mdca_history_request
py -3.13 -m reference --api SOR --kind task --list
py -3.13 -m reference 3
```

### Mac 終端機

```bash
python3 -m reference
python3 -m reference mdca_history_request
python3 -m reference --api SOR --kind task --list
python3 -m reference 3
```

`--kind` 可選 `call`、`event`、`python`、`task`、`result`、`message`、`table`、`state`、`code`。`--level used` 只列教材使用的介面，`info` 只查參考，`off` 只查停用操作的說明。`--list` 列簡表，`--help` 查語法。查無項目回傳退出碼 1，參數用法錯誤回傳 2。

```python
from reference.catalog import find

for item in find("3"):
    print(item.api, item.name)
print(find("OQTY", kind="task")[0].name)
```

核對 `Mdca_CS_Connected`、`SorClientState_ApReady` 及 `QINV`。這段 Python 不會載入 SDK。若要核對自己的套件版本，請接著查看[版本稽核](coverage.md)。
