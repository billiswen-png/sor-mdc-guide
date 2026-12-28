# 維護教材

先確認[技術範圍](docs/coverage.md)與[版本依據](docs/sources.md)。公開提交只放原創程式與教學。請勿提交券商元件、授權文件、對帳單、識別資料、憑證、行情、報表、截圖或個人路徑。討論問題時提供章節、平台、版本和不含私人資料的錯誤類別即可。

學員版由明確檔案清單建立。開發測試隔離在原始碼倉庫 tests 目錄，僅用來驗證程式控制流程，不得充當學員資料或正式驗收結果。保留唯讀清單、每日用量保護和登入分隔。正式連線僅限獲授權的帳戶持有人操作。

在 GitHub 原始碼根目錄建立獨立環境後，執行 `python -m unittest discover -s tests`、`python -m pip install --require-hashes -r web/requirements.txt`、`python -m web.build`。核對生成的 ZIP、章節連結、兩平台命令與資料界線。學員版 ZIP 不含網站建置工具。
