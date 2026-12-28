# 27　檢查過度擬合與績效

先回答一個可檢查的問題。**付完成本後，逐輪重選能否比固定首輪提高樣本外淨額，而且不增加最大回撤？** 把判準寫在研究筆記裡，並保留原策略作對照。以下金額來自 `study demo` 合成行情，都是新臺幣。用私人資料實作時，數字應該不同。

## 1. 先看四輪樣本外，暫時不要開最終段

打開 `fit` 產出的 `report.html`。每一輪都是同商品、同時段、同成交假設。三組第一輪起點相同，之後的決策方式不同。

| 路徑 | 固定什麼 | 測試淨額 | 最大回撤 | 平倉筆數 | 獲利輪數 | 最差一輪 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 原策略 base | 快慢線 2／5、固定一口，沒有新增保護線 | −1,380 | 2,130 | 22 | 1／4 | −1,180 |
| 固定首輪 fixed | 只在首輪訓練選 P007，往後都用它 | −1,890 | 3,080 | 21 | 1／4 | −1,530 |
| 逐輪重選 rolling | P007 → P015 → P031 → P029 | −4,130 | 4,370 | 22 | 0／4 | −1,650 |

**這次沒有達標。** 逐輪重選比固定首輪多虧 2,240 元，最大回撤增加 1,290 元。原策略也虧損。這是對這組合成情境的描述，無法證明某個做法在其他行情仍會輸，也不足以斷定唯一原因是過度擬合。

### 核對淨額和回撤

1. `folds.csv` 只加總同一 `arm` 四段互不重疊的測試。滾動組是 −300 − 1,640 − 1,650 − 540 ＝ −4,130 元，未加訓練、預選或最後保留段。每段從同一本金獨立起算，無複利。獲利輪次與逐筆勝率是兩種不同統計。
2. `trades.csv` 逐筆檢查 `gross − fees − tax = net`。滑價已在成交價中，不能再扣一次。滾動組 22 筆的手續費合計 880 元，滑價影響 2,200 元，含 4 筆 `WINDOW_END`。保留 `CASH` 與 `NO_TRADE` 的零損益輪次，前者無人達門檻，後者有設定但沒有完成交易。
3. `equity.csv` 依原始順序篩選同一 `arm`。同分鐘可能有多個事件，不能只留最後一行。從累計淨額 0 起步，持續更新歷史最高點，計算每一刻「最高點減當前累計淨額」，其中最大值才是整體最大回撤。圖只連接各輪終點，會省略輪內低點。此風險量只涵蓋模擬估值事件。
4. `totals.csv` 可對照合計。`return_pct` 是合計淨額除以初始模擬本金的百分比。不要把四輪回撤相加，也不要將這個短窗績效年化。

可另存為 `check_oos.py`，用 Python 重建滾動組統計。改用自己檔案時，讀 `equity.csv` 的 `cumulative_net` 記得轉整數。

```python
from study.design import DEMO, synthetic
from study.research import fit

report, detail = fit("SIM.01", synthetic(), DEMO)
peak = worst = 0
for row in detail["marks"]:
    if row["arm"] == "rolling":
        value = row["cumulative_net"]
        peak = max(peak, value)
        worst = max(worst, peak - value)
assert worst == report["totals"]["rolling"]["max_drawdown"]
print(value, worst, report["changes"])
```

預期為 `-4130 4370 3`。這三次換窗全都更換選擇。若實際曾重新調整視窗或成本，請在實驗筆記另列所有版本，程式只知道本目錄的嘗試。

## 2. 如何判斷第一名是否可靠

| 觀察 | 檢查方式 | 本例讀法 |
| --- | --- | --- |
| 排名差距 | 展開 W01，比較第一、第二名和合格分數中位數 | 5,760、5,750、3,070。領先第二名僅 10 分 |
| 鄰近參數 | 保留其他條件，沿單一軸改相鄰一格，含關閉設定 | P007 快線改 4 得 5,750，停利改 6 卻剩 3,180。不同參數的敏感度不同 |
| 是否連續失效 | 找獲利輪數、零交易、最差一輪及負分勝出者 | W04 第一名仍是 −4,810 分，勝出只說明相對排名 |
| 試驗次數 | 記下手改策略、候選、窗口、成本和捨棄的版本 | 32 組乘上 5 次訓練，並非 160 份獨立證據 |

**防止過度擬合的實驗紀律**

- 先寫好假設、成本、最少交易數、是否做空、窗口、評分、比較方法和停止條件。鎖定小網格，避免看到結果才加一個恰好有利的數字。每輪相鄰分數只做診斷，不依後面的測試名次換人。
- 依時間切分。特徵、標準化、門檻及商品選擇皆只能用當時已知資料。不隨機洗牌，不把今後才知道的主力合約或完整樣本的最高最低價帶回去。標籤跨到測試區間時，要先剔除重疊樣本，不能假定 5 根隔離一定足夠。
- 事前約定成本壓力情境，例如固定同一組參數，另測較高的單邊滑價。若改了成本後再次 `fit`，連排名也會改，測到的是整套選參流程。保留兩種結果，勿只報較有利的一個。
- 只要根據某段樣本外結果修改過研究設計，就把它視為開發資料。保留真正沒看過的後段。若資料不足或輪次太少，記為「證據不足」。重疊訓練窗、相似候選與連續市場環境都會使觀察相關。此報告不估算過擬合機率或顯著性。

## 3. 凍結設定，再做一次最終驗證

先核對 `study.json` 的 `plan`、`candidates`、`refit`、`data_sha256` 與 `code_sha256`。預選 P013 是合成範例的最後訓練結果。`verify` 不接受新的策略或成本參數，會核對研究紀錄、相關程式及選定行情的一致性，再以原策略、首輪固定與最終預選三組評估，**不再搜尋**。

以下第一行可獨立跑完自動化測試。其餘指令適用於第 25 或 26 課以 `--data` 完成的私人 `fit`，在同一終端機沿用資料及實驗路徑。重開終端機時，把兩個變數設回當時的路徑，`--run` 指向含 `study.json` 的資料夾。若只做內建 `fit`，省略 `--data` 和它後面的路徑。`demo` 已做完最終驗證，直接讀報告即可。

### Windows PowerShell

```powershell
py -3.13 -m unittest discover -s tests -p test_study.py
py -3.13 -m study verify --run $run --data $data
Start-Process "$run\final\report.html"
```

### Mac 終端機

```bash
python3 -m unittest discover -s tests -p test_study.py
python3 -m study verify --run "$RUN" --data "$DATA"
open "$RUN/final/report.html"
```

同一目錄若已有 `final` 便拒絕覆蓋。這只能降低誤操作，無法阻止複製檔案重跑。**重新命名資料夾不會讓看過的行情變回未知**。保留失敗紀錄與原檔，後續修改請留待新的時間區間驗證。

### 沒有 MDC 檔案時，如何練習兩階段操作

只用合成棒的學員可獨立執行下列兩行。第一行結束先打開開發報告，寫下 P013、保留區間與預先選定的比較方式。第二行才會評分最後 50 根。範例目錄 `class-A` 只供這一次練習。

Windows PowerShell

```powershell
py -3.13 -m study fit --stop-loss 4,8 --take-profit 6,12 --trailing-stop off,5 --out "$HOME\MDC-Classroom\studies\class-A"
py -3.13 -m study verify --run "$HOME\MDC-Classroom\studies\class-A"
```

Mac 終端機

```bash
python3 -m study fit --stop-loss 4,8 --take-profit 6,12 --trailing-stop off,5 --out "$HOME/MDC-Classroom/studies/class-A"
python3 -m study verify --run "$HOME/MDC-Classroom/studies/class-A"
```

## 4. 寫下結論

看 `final/scores.csv`。合成最終 50 根裡原策略 ＋2,700、固定 P007 ＋1,330、重選 P013 ＋1,410 元。重選只在最後這一段比固定多 80 元，不能用這一段抹掉前面四輪虧損。`final/final.json` 保存獨立結果與開發紀錄指紋，`final/trades.csv` 和 `final/equity.csv` 可重建過程。開發報告會保留原貌。

**交作業時請用合成資料**，寫下研究問題、時間切分、總試驗次數、基準、成本、樣本內外落差、最終結果，以及一個可能的替代解釋。此例可以寫「盤勢轉變和成本都可能造成落差，現有證據不支持增加重選頻率」。不要提交私人行情、帳號或券商套件。

[上一課　Walk Forward](walk.md)　·　[研究依據](sources.md)　·　[打開完整合成報告](https://billiswen-png.github.io/sor-mdc-guide/study-example.html)
