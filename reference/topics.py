"""鍵名用於查閱與交叉核對，沒有封包編碼、帳戶資料或下單範例。"""

TASKS = {
    "QBal": ("bkno, ivac, [subac], MCODE", "MCODE / BALN / EXAMT / TASKID",
             "國內權益。教材用 NTX，只顯示約當幣別及權益 BALN。EXAMT 屬另一種金額。USX 為文件另列的約當美元選項。"),
    "QINV": ("bkno, ivac, [subac], QSUM", "SYMB / SIDE / OQTY / DQTY / MSG / TASKID",
             "國內未平倉。QSUM=Y 取彙整，明細另核對版本。OQTY 是未平倉口數，DQTY 是成交口數。MSG 可能表示截斷，須整批停用。"),
    "QINVF": ("bkno, ivac, [subac]", "EXG / COMNO / COMYM / BCOPTQTY / SCOPTQTY",
              "國外未平倉餘額。按交易所、契約、到期與方向分組，買賣留倉量不得與委託量混用。明細另看 QOpnPosF。"),
    "QBalF": ("bkno, ivac, [subac], CURRENCY", "CURRENCY / DBALN / DBALNE / QTIME",
              "國外權益。ALL 可能含各幣別和約當台幣，不能直接相加。DBALN 為本日權益，DBALNE 為可委託額。"),
    "QOpnPosF": ("bkno, ivac, [subac]", "EXG / TRDDT / BS / COMNO / OTQTY",
                 "國外未平倉明細。以成交日、買賣別與契約核對，不用列數代替口數。"),
    "QYINVF": ("Bkno, Ivac, [Subac]", "EXG / COMNO / COMYM / BSOPTQTY / SSOPTQTY / QTIME / PDATE",
               "國外昨日部位狀況。先對齊報表基準日和市場，再比較今天的餘額。"),
    "QYOpnPosF": ("Bkno, Ivac, [Subac]", "EXG / COMNO / TDATE / TTIME / TRDQTY",
                  "國外昨日部位明細。保留成交日期與時間，別把昨日留倉直接當今日持倉。"),
    "QOIF": ("Bkno, Ivac, [Subac]", "EXH / TRDDT / OSTRDDT / OSQTY / NETRTLOS",
             "國外當日沖銷。先核對開平倉日與沖銷口數。此節表頭使用 EXH，其他作業可能是 EXG。"),
    "QHOIF": ("Bkno, Ivac, [Subac], SDATE, EDATE", "EXH / TRDDT / OSTRDDT / ORDDT / OSQTY / FEE / TAX / NETRTLOS",
              "國外歷史沖銷。日期格式 yyyy/mm/dd，先核對起訖、最大跨度和權限。核對截斷及成交日期、平倉成交日與資料日期。用 --diagnose 比對日期範圍。"),
}

MESSAGES = {
    "0x80": ("指定作業", "OnSorTaskResultEvent", "依 WorkID 關聯單筆作業。教材只送國內兩項與國外七項唯讀查詢，仍須檢查資料列與錯誤。"),
    "0x81": ("委託要求", "OnSorRequestAckEvent / OnSorReportEvent", "含確認回覆的委託類別，ACK 不能當成交。僅辨識。"),
    "0x83": ("回補要求", "OnSorReportEvent", "回補及後續回報可能涉及帳戶資料。教材不發送，請比對本人既有的正式回報。"),
    "0x84": ("無 ACK 委託要求", "OnSorReportEvent", "依 V1R6 此類別沒有一般委託確認回覆，不能因沒有 ACK 就重送。僅辨識。"),
}

# 只提供跨版本的辨識重點。實際 ID、欄位數及順序一律以當次 SgnResult 為準。
TABLES = {
    "REQ:TwfNew": ("國內期權新單定義", "ClOrdID / Symbol / PriType", "辨識原始要求。輸入欄和後續回報欄各自有定義。"),
    "REQ:TwfChgQty": ("國內期權改量定義", "OrdID / Qty", "應關聯原始要求。不可從數量欄單獨推論改量已成功。"),
    "REQ:TwfChgPri": ("國內期權改價定義", "OrdID / PriType / Pri", "辨識價格型別與原委託。等待變更結果才更新本機狀態。"),
    "REQ:FrfNew": ("國外期權新單定義", "ClOrdID / Symbol / Price", "核對市場、價格格式和有效時間。不能直接套用國內欄位。"),
    "REQ:FrfChgQty": ("國外期權改量定義", "OrdID / Qty", "核對境外市場與原委託身分，保留每次變更事件。"),
    "REQ:FrfChgPri": ("國外期權改價定義", "OrdID / Pri / Pri2", "第二價格欄可能有獨立用途，核對交易所規格。"),
    "RPT:TwfNew": ("國內新單回報", "OrgSorRID / OrderSt / LastMessage", "由回報狀態及原因核對新單，與成交事件分開。"),
    "RPT:FrfNew": ("國外新單回報", "OrgSorRID / OrderSt / LastMessage", "辨識原要求與交易狀態，核對市場及時間。"),
    "RPT:TwfChg": ("國內變更回報", "OrgSorRID / ReqSorRID / ReqStep", "同時核對原始識別和此次變更識別，注意較晚抵達的舊回報。"),
    "RPT:FrfChg": ("國外變更回報", "OrgSorRID / ReqSorRID / ReqStep", "將每次變更與原委託關聯。拒絕一次變更不等於原委託取消。"),
    "RPT:TwfDeal": ("國內成交回報", "OrgSorRID / DealQty / DealPri", "以同一委託下的成交識別去重。多次部分成交要逐筆核算。"),
    "RPT:FrfDeal": ("國外成交回報", "OrgSorRID / DealUniKey / DealQty", "核對市場、交易日與成交鍵。不要只看委託編號去重。"),
    "ORD:TwfOrd": ("國內委託回補", "OrgSorRID / OrderSt", "重建當時狀態。已含的成交須與 DDS 明細交叉核對。"),
    "ORD:FrfOrd": ("國外委託回補", "OrgSorRID / OrderSt", "依市場與交易日校對，避免將回補與新增委託重複計算。"),
    "DDS:TwfOrd": ("國內成交明細回補", "UniKey / Qty / Pri", "先關聯對應委託，再與成交回報逐筆去重。"),
    "DDS:FrfOrd": ("國外成交明細回補", "UniKey / Qty / Pri", "核對成交及組合腳，不能只靠本機收到時間排序。"),
}
