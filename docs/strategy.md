# 16　用收盤價寫第一個策略

先猜一題。09:04 這根一分 K 收在 105，策略想持有一口多單，能把 105 直接記成進場價嗎？

這根 K 線涵蓋 09:04 到 09:05。等你知道收盤價，這一分鐘已經結束。接下來我們會讓同一個策略分別用**下一分鐘的開盤價**和**下一分鐘才收到的更新價**模擬成交，再核對兩份報告。

[開啟合成績效報告](https://billiswen-png.github.io/sor-mdc-guide/example.html)　·　[下載完整教材](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)　·　[查看策略原始碼](../paper/strategy.py)

## 1. 五分鐘跑出兩份報告

需要 Python 3.11 以上版本。完整解壓後，從同時看得到 `paper`、`bars`、`live` 的資料夾開啟終端機。這一課只用標準函式庫，沒有券商套件也能完成，不登入、用量為零。

### Windows PowerShell

```powershell
py -3.13 -m paper demo
explorer.exe "$HOME\MDC-Classroom\paper-reports"
```

### Mac 終端機

```bash
python3 -m paper demo
open "$HOME/MDC-Classroom/paper-reports"
```

終端機會印出兩個新資料夾。先在名稱尾端為 `backtest` 的資料夾開啟 `report.html`，再開 `replay` 的同名檔。每次執行另存，不覆蓋舊結果。

| 核對項目 | 歷史回測 | 離線事件重播 |
| --- | ---: | ---: |
| 合成收盤棒 | 60 | 60 |
| 成交腿數／已平倉筆數 | 19／9 | 19／9 |
| 第一筆平倉淨額 | ＋10 元 | −90 元 |
| 含期末浮動的淨損益 | −1,880 元 | −1,930 元 |

兩邊都使用第 12 課的 `SIM.01`，不讀學員的行情。結果為負也能驗收成功。重點是能依輸入、規則和成本重算每一筆。

## 2. 把想法寫成目標部位

開啟 [paper/strategy.py](../paper/strategy.py)。`target(closes, fast, slow)` 每次只收到截至目前的連續收盤價，最多保留慢線需要的根數。請先照著寫一遍。下面兩段都能獨立存成教材根目錄的 `practice.py` 再執行，Windows 用 `py -3.13 practice.py`，Mac 用 `python3 practice.py`。

```python
def target(closes, fast, slow):
    if len(closes) < slow:
        return None
    difference = sum(closes[-fast:]) * slow - sum(closes[-slow:]) * fast
    if difference > 0:
        return 1
    if difference < 0:
        return -1
    return 0

cases = [(9,), (9, 10), (10, 10), (10, 9)]
print([target(values, 1, 2) for values in cases])
```

應看到 `[None, 1, 0, -1]`。`None` 表示還在暖機，`1` 是持有一口多單，`0` 是空手，`-1` 是持有一口空單。兩個平均數同乘正值 `fast × slow`，即可用整數比較。目標部位和目前相同時，維持原狀。從多轉空會先平多再開空，各計一次成本。

**手算第一個目標。** 前五根收盤價是 101、103、104、102、105。快線取最後兩根，平均 103.5。慢線取五根，平均 103。快線較高，目標為 1。打開 `signals.csv`，第一列應為 09:04，`eligible` 是 09:05。時間欄均用台北時區。

## 3. 改成只做多

先試下面的判斷。遇到負訊號時將目標改成 0，已有多單就等下一分鐘平倉，沒有持倉則維持空手。

```python
from paper.strategy import target

def long_only(closes, fast, slow):
    goal = target(closes, fast, slow)
    return None if goal is None else max(goal, 0)

cases = [(9,), (9, 10), (10, 10), (10, 9)]
print([long_only(values, 1, 2) for values in cases])
```

應看到 `[None, 1, 0, 0]`。正式練習用內建的 `--long-only` 就能套用相同規則。先固定快慢線，只改一個條件。

### Windows PowerShell

```powershell
py -3.13 -m paper demo --long-only
py -3.13 -m paper demo --long-only --fast 3 --slow 8
```

### Mac 終端機

```bash
python3 -m paper demo --long-only
python3 -m paper demo --long-only --fast 3 --slow 8
```

看兩份 `backtest`。只做多時有 10 次成交，淨額 −550 元。再把均線改成 3／8，淨額變成 −600 元。調參後不能用同一段資料宣稱新規則有效。

## 4. 換成自己的想法

先複製一份教材，保留原版作對照。只改複本的 `paper/strategy.py` 內 `target`。例如兩條均線的差距不到 1 點時，先回傳 0。由於程式比較的是交叉相乘後的值，可以在算出 `difference` 後、比較正負之前加入 `if abs(difference) < fast * slow: return 0`。用合成資料重跑，記下改動、哪些訊號消失和費用變化。`practice.py` 用於個別練習，主程式只匯入 `paper/strategy.py`。

策略只做判斷。試算、重播和即時版共用[模擬帳本](../paper/engine.py)。不讀未來價格、不讀帳密、不在策略內查行情。請先完成離線練習，再決定是否需要使用授權行情。

[上一課　研究報告實作](review.md)　·　[下一課　用 MDC 歷史 K 線回測](backtest.md)
