# 永豐期貨 SOR / MDC 技術手冊

**Windows 與 Mac 的 Python 正式串接教學。** 用自己的授權與正式資料，從訂閱、歷史分 K、國外帳務到已實現損益核對。策略回測與即時模擬只在本機計算，沒有送單、刪改單或變更帳務入口。這是非官方教學專案。

[閱讀教學網站](https://billiswen-png.github.io/sor-mdc-guide/)　·　[下載學員版 ZIP](https://billiswen-png.github.io/sor-mdc-guide/sor-mdc-guide.zip)　·　[直接看歷史沖銷與對帳](docs/reconcile.md)　·　[搜尋 API](docs/reference.md)

![SOR 與 MDC 技術手冊封面設計](assets/sor-mdc-guide.png)

## 我想完成哪件事

| 目的 | 依序操作 | 驗收重點 |
| --- | --- | --- |
| 第一次使用 | [認清介面](docs/start.md) → [環境建置](docs/setup.md) → [核對版本](docs/sdk.md) | 正式主機、本人權限與套件相符 |
| Windows | [安裝與登入](docs/connect.md) → [即時行情](docs/quotes.md) → [國內帳務](docs/ledger.md) | Python x64 與原生套件 |
| Mac | [本機容器](docs/mac.md) → [即時行情](docs/macquotes.md) → [國內帳務](docs/macledger.md) | Intel 或 Apple Silicon 運行 Linux amd64 元件 |
| 國外帳務 | [七項唯讀查詢](docs/foreign.md) → [排查空表](docs/diagnose.md) → [QHOIF 分段下載](docs/reconcile.md) | 逐段保存、比對成交與平倉日，分商品與幣別核對費稅及淨損益 |
| 建立行情庫 | [歷史](docs/history.md) → [K 線](docs/candles.md) → [即時更新](docs/follow.md) → [品質報告](docs/review.md) | 只接受本人 MDC 資料，遇缺口先檢查 |
| 研究策略 | [策略](docs/strategy.md) → [成本](docs/backtest.md) → [即時模擬](docs/paper.md) → [績效](docs/performance.md) | 行情取自 MDC，成交與成本由模型估算 |
| 風控與驗證 | [停損停利](docs/stops.md) → [部位](docs/sizing.md) → [日損](docs/daily.md) → [比較](docs/compare.md) → [最佳化](docs/optimize.md) → [樣本外](docs/split.md) → [滾動驗證](docs/walk.md) → [稽核](docs/audit.md) | 凍結參數，留出最後一段 |

## 先確認資料界線

1. 下載學員版，解壓後可直接開 `handbook/index.html`。CLI 需 Python 3.11 以上，另從[永豐期貨](https://www.spf.com.tw/spfDownload/15dbfc63984000007a95082ddee59559.html)取得本人可用的套件。登入只在私人終端機進行。
2. 2.0 移除舊版示範資料命令、預製報表與網頁重播。新課程只讀本人正式查詢或其本機下載檔。缺資料時會提示，沒有內建行情或帳戶。開發測試的隔離案例只在原始碼測試目錄，不進入學員 ZIP。
3. [每日合計最多 1,000 次](docs/usage.md)。本機計數不涵蓋其他裝置與軟體，事先計入其他用量。`QHOIF` 新批次預留一次登入加分段數，已完成批次不重查。
4. SDK、原始文件、金鑰、端點、帳務及行情都留在私人電腦。對帳需要獨立取得的同口徑報表。程式不會把內部算式一致當成外部對帳完成。

[雙平台指令](docs/commands.md)　·　[異常排除](docs/troubleshooting.md)　·　[教學驗收](docs/teaching.md)　·　[來源限制](docs/sources.md)　·　[貢獻說明](CONTRIBUTING.md)
