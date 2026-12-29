"""從平台對應的原生宣告建立 SOR 接收器。唯一的發送入口固定使用 0x80。"""

from contextlib import contextmanager
from ctypes import byref, create_string_buffer
import time

from .common import Events, Problem, choose, credentials
from .diagnose import GUIDE, Outcome, assess
from .foreign import FOREIGN, Filters
from .usage import Allowance
from .records import project, raw_table, read_account, request


class EmptyTable(Problem):
    """名為 records 的表存在，沒有欄位定義也沒有資料列。"""


def read_table(api, table, wanted=None, *, with_columns=False):
    if not table.Impl_:
        return []
    fields = api.CSorTable_Fields(byref(table))
    if not fields.Impl_:
        raise Problem("無法讀取 SOR 欄位。")
    size = api.CSorFields_Count(byref(fields))
    count = api.CSorTable_RecordsCount(byref(table))
    if size == count == 0 and with_columns:
        return (), []
    if size == count == 0 and wanted is None:
        raise EmptyTable("SOR 回覆沒有欄位定義與資料列。")
    if not 0 < size <= 256 or not 0 <= count <= 10000:
        raise Problem("SOR 表格大小異常。")
    indexes = {}
    for col in range(size):
        field = api.CSorFields_IndexField(byref(fields), col)
        if not field.Impl_:
            raise Problem("SOR 欄位無效。")
        props = api.CSorField_Properties(byref(field))
        if not props.Impl_:
            raise Problem("SOR 缺少欄位屬性。")
        key = (api.CSorProperties_Name(byref(props)) or b"").decode("ascii").upper()
        if wanted and key not in wanted:
            continue
        if not key or key in indexes:
            raise Problem("SOR 欄位缺少名稱或重複。")
        indexes[key] = col
    if not count and {"MSG", "ERRMSG", "ERRCODE", "ERRORCODE"}.intersection(indexes):
        raise Problem("SOR 錯誤表缺少可核對的回覆。")
    rows = [{key: api.CSorTable_RecordIndexField(byref(table), i, col) or b""
             for key, col in indexes.items()} for i in range(count)]
    return (tuple(indexes), rows) if with_columns else rows


def inspect_foreign(api, reply, table, task, account, filters, row_tag=None):
    """只在已配對的回呼內讀原生指標。回到主執行緒的僅有結果分類和允許的欄位。"""
    tables = api.CSorTaskResult_TableCount(reply)
    if tables not in (0, 1) or bool(table.Impl_) != (tables == 1):
        return Outcome("SCHEMA_MISMATCH")
    names, records, attributes = (), None, b""
    if tables:
        props = api.CSorTable_Properties(byref(table))
        if not props.Impl_ or (api.CSorProperties_Name(byref(props)) or b"").lower() != b"records":
            return Outcome("SCHEMA_MISMATCH")
        attributes = api.CSorProperties_ToString(byref(props)) or b""
        names, records = read_table(api, table, with_columns=True)
    raw = api.CSorTaskResult_OrigResult(reply)
    return assess(task, account, filters, tables=tables, attributes=attributes,
                  columns=len(names), records=records, raw=raw, names=names, row_tag=row_tag)


def accounts(rows, foreign=False):
    flag = 0x08 if foreign else 0x02  # SorAccMkt_FrFuo / SorAccMkt_TwFuo
    choices = []
    for row in rows:
        market = row.get("MKT", b"").strip()
        if not market.isdigit() or len(market) > 10 or not (int(market) & flag):
            continue
        if row.get("APIOK", b"").strip().upper() in (b"0", b"N", b"NO", b"FALSE"):
            continue
        item = read_account(row.get("ACNO", b"").decode("ascii").strip())
        if item not in choices:
            choices.append(item)
    return choices


class Ledger(Events):
    def __init__(self, module, foreign=False, diagnose=False):
        super().__init__()
        self.api = module["sor_api"]
        self.prompt = module.get("prompt")
        self.allowance = module.get("allowance") or Allowance()
        self.application = module.get("application")
        self.handler = module["CSorClientHandler"]()
        self.pending = None
        self.ready = False
        self.client = None
        self.foreign = foreign
        self.diagnose = diagnose
        self.row_tag = None
        self.market = "國外" if foreign else "國內"
        self.eligible = ()
        self.sent = set()
        hooks = {"OnSorConnectEvent": self.connection, "OnSorApReadyEvent": self.ap_ready,
                 "OnSorTaskResultEvent": self.result}
        for name, kind in self.handler._fields_:
            if name in ("deleted", "OnSorClientDelete"):
                # SDK 在刪除前通知。關閉時仍要接收，回呼內不重入 SDK。
                callback = self.before_delete
            else:
                callback = self.guarded(hooks.get(name, lambda *args: None))
            setattr(self.handler, name, kind(callback))

    def before_delete(self, sender, userdata):
        self.delete_notified = True

    def own(self, sender):
        return (self.client and sender and self.client.Impl_
                and sender[0].Impl_ == self.client.Impl_)

    def connection(self, sender, userdata, message):
        if not self.own(sender):
            return
        state = self.api.CSorClient_State(sender)
        if message or state < 0 or (self.ready and state != 3):
            self.failure = f"SOR 連線異常，state={state}，請核對環境與登入資格。"

    def ap_ready(self, sender, userdata):
        if not self.own(sender) or self.ready:
            return
        login = self.api.CSorClient_SgnResult(sender)
        if not login.Impl_:
            raise Problem("沒有有效 SOR 登入結果。")
        table = self.api.CSorTaskResult_NameTable(byref(login), b"Accs")
        rows = read_table(self.api, table, {"MKT", "ACNO", "APIOK"})
        self.eligible = tuple(accounts(rows, self.foreign))
        if hasattr(self, "capture_accounts"):
            self.capture_accounts(rows)
        self.ready = True
        self.events.put_nowait(("ready", self.eligible))

    def result(self, sender, userdata, reply):
        # 同一工作階段只有一筆未完成查詢，過期回覆不可覆蓋下一筆。
        if not self.own(sender) or not self.pending or not reply or not reply[0].Impl_:
            return
        work_id, task, account, filters = self.pending
        if self.api.CSorTaskResult_WorkID(reply) != work_id:
            return
        self.pending = None
        try:
            table = self.api.CSorTaskResult_NameTable(reply, b"records")
            if self.foreign:
                values = inspect_foreign(self.api, reply, table, task, account, filters, self.row_tag)
            else:
                rows = read_table(self.api, table)
                if not rows:
                    rows = raw_table(self.api.CSorTaskResult_OrigResult(reply))
                values = project(rows, task, account, filters)
        except EmptyTable:
            values = []
        except (Problem, UnicodeError):
            values = Outcome("SCHEMA_MISMATCH") if self.foreign else None
        self.events.put_nowait((work_id, values))

    @contextmanager
    def session(self):
        self.delete_notified = self.delete_returned = False
        self.client = self.api.CSorClient_Create(byref(self.handler), None)
        self.disconnect_requested = False
        if not self.client.Impl_:
            raise Problem("CSorClient_Create 失敗。")
        try:
            yield self
        finally:
            try:
                if not self.disconnect_requested:
                    self.disconnect()
            finally:
                self.api.CSorClient_Delete(byref(self.client))
                self.delete_returned = True

    def disconnect(self):
        self.closing = True
        self.pending = None
        self.eligible = ()
        self.ready = False
        self.disconnect_requested = True
        if self.api.CSorClient_State(byref(self.client)) > 0:
            self.api.CSorClient_Disconnect(byref(self.client))

    def confirm_disconnect(self):
        """先確認 SorClientState_Disconnected，再由 session 釋放 client。"""
        self.disconnect()
        until = time.monotonic() + 2
        while True:
            state = self.api.CSorClient_State(byref(self.client))
            if state <= 0 or time.monotonic() >= until:
                return state == -1
            time.sleep(.05)

    def login(self, *, provide=None):
        app = self.application() if self.application else (b"PySorTester", b"0.0.1.0", b"SINOPAC")
        host, user, password = (provide or self.prompt or credentials)("SOR")
        # Windows 使用官網 PySor 應用識別，Linux 依券商核發的設定互動輸入。
        self.allowance.take()
        accepted = self.api.CSorClient_Connect(
            byref(self.client), host, *app, user, password)
        del host, user, password, app
        if not accepted:
            raise Problem("SOR 未受理連線。")
        _, items = self.wait(time.monotonic() + 25, "SOR ApReady")
        print(f"SOR ApReady | 可選{self.market}期權帳戶 {len(items)} 個")
        return items

    def fetch(self, account, task, seq, filters=Filters()):
        self.check()
        if not self.ready or self.pending or self.api.CSorClient_State(byref(self.client)) != 3:
            raise Problem("SOR 尚未就緒或仍有未完成的查詢。")
        if (task in FOREIGN) != self.foreign or account not in self.eligible or seq in self.sent:
            raise Problem("市場、登入帳戶或查詢序號不符。")
        raw = request(account, task, seq, filters, session=getattr(self, "multi_query", False))
        # SDK 會回寫保留的前五位元組，使用可寫緩衝區，長度排除結尾 NUL。
        buf = create_string_buffer(raw)
        key = str(seq).encode("ascii")
        self.allowance.take()
        self.sent.add(seq)
        self.pending = (key, task, account, filters)
        if not self.api.CSorClient_SendSorRequest(byref(self.client), 0x80, buf, len(raw)):
            self.pending = None
            raise Problem("SOR 查詢未受理，請檢查權限與流量限制。")
        work_id, rows = self.wait(time.monotonic() + 20, task)
        if work_id != key:
            raise Problem("SOR 查詢序號不符。")
        return rows

    def query(self, account, task, seq, show, filters=Filters()):
        if self.diagnose and show:
            raise Problem("診斷模式不得解除遮蔽。")
        rows = self.fetch(account, task, seq, filters)
        if isinstance(rows, Outcome):
            if self.diagnose:
                print(f"DIAG {task} | WorkID=matched | {rows.summary()}")
            if rows.code != "PARSED":
                print(f"{task} UNKNOWN | {rows.code}，{GUIDE[rows.code]}")
                return False
            if rows.review_dates:
                print(f"DATE_REVIEW | {rows.date_summary()}，成交日和平倉成交日範圍不同，請先逐筆核對。")
            rows = rows.values
        if rows == []:
            print(f"{task} UNKNOWN | EMPTY_TABLE，回覆沒有欄位和資料列。請核對資格、報表日期及資料範圍。")
            return False
        if not rows:
            print(f"{task} UNKNOWN | 無法確認資料，請核對權限、回覆與欄位。")
            return False
        print(f"{task} PARSED | {len(rows)} 筆" + ("" if show else "，數值已遮蔽"))
        if show:
            for row in rows:
                print("  " + " ".join(f"{key}={value}" for key, value in row.items()))
        return True

    def query_selected(self, items, task, gap, show, filters=Filters()):
        if not items:
            raise Problem(f"沒有可選{self.market}期權帳戶。請核對市場與 API 資格。")
        for index, item in enumerate(items, 1):
            print(f"{index}. {item.masked()}")
        index = (self.prompt("pick", len(items)) if self.prompt else
                 choose(len(items), "請確認帳戶並輸入編號，無法分辨時按 Ctrl+C "))
        account = items[index]
        tasks = ["QBal", "QINV"] if task == "both" else [task]
        for seq, name in enumerate(tasks, 1):
            if seq > 1:
                time.sleep(gap)
            if not self.query(account, name, seq, show, filters):
                return False
        return True
