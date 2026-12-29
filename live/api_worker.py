"""唯讀 SDK 程序。所有原生指標和未遮蔽帳號都留在此處。"""

from contextlib import contextmanager
from ctypes import byref
import json
import os
from pathlib import Path
import queue
import re
import sys
from threading import Event
import time

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bars.native import History, request
from bars.model import CLOSE
from lab.model import Feed, SNAPSHOT
from live.common import Problem, Timeout
from live.diagnose import Outcome
from live.foreign import FOREIGN, Filters
from live.mdc import EXCHANGE, DEAL_ONLY
from live.records import TASKS
from live.sor import Ledger, accounts
from live.usage import Allowance, MAX_SEGMENTS


class Quotes(History):
    def __init__(self, module):
        self.opening_states = ()
        super().__init__(module, b"")
        self.rid = 0
        self.known = set()
        self.feed = None
        self.following = False
        self.capture = False

    def connection(self, handle, state, description):
        # Three states suffice to disqualify every sequence except exactly
        # Connecting -> ConnectFail. A user close during cleanup is expected.
        if (handle == self.handle and len(self.opening_states) < 3
                and not (self.closing and state == 32)):
            self.opening_states += (state,)
        super().connection(handle, state, description)

    def failed_before_handshake(self, exc):
        return (self.opening_states == (1, 2) and not self.ready
                and self.close_ok and self.terminal_ok
                and str(exc).startswith("MDC 連線中止，state=2，"))

    @contextmanager
    def session(self):
        with super().session() as engine:
            try:
                yield engine
            finally:
                self.end_follow()

    def end_follow(self):
        if self.following:
            self.following = False
            active = self.active
            self.active = None
            if not self.released:
                rc = self.api.mdca_history_unsubscribe(self.handle, active.RequestId)
                if rc < 0 and not self.failure:
                    raise Problem("MDC 分 K 解除訂閱未受理，請核對連線。")

    def start(self, login):
        self.allowance.take()
        self.result(self.api.mdca_connection_start(self.handle, *login), "登入")
        # One deadline across handshake, login and resource loading. The host
        # waits 50 s, leaving time for teardown. Never submit a second login.
        try:
            self.receive("ready", timeout=35)
        except Timeout:
            state = self.last_state if self.last_state in (1, 3, 4, 5, 6, 7) else 0
            raise Problem(f"MDC READY_TIMEOUT state={state} | 等候就緒逾時。") from None
        return []

    def action(self, cmd, args):
        self.check()
        if cmd == "poll" and self.subscribed:
            return self.poll()
        if cmd == "follow" and self.subscribed and self.active is None:
            self.capture = args.get("capture") is True
            left = args["left"]
            if (type(left) is not int or left % 60 or not 0 <= time.time() - left <= 86400
                    or self.symbol != args["symbol"].encode("ascii")):
                raise Problem("分 K 時間或訂閱契約不符。")
            self.rid += 1
            self.active = request(self.argument, self.symbol, left, None)
            self.active.RequestId = self.rid
            self.allowance.take()
            rc = self.api.mdca_history_request(self.handle, byref(self.active))
            self.following = rc >= 0
            self.result(rc, "分 K 訂閱")
            return None
        if cmd == "unsubscribe" and self.subscribed:
            self.end_follow()
            self.subscribed = False
            self.result(self.api.mdca_quotation_unsubscribe(
                self.handle, EXCHANGE, self.symbol, DEAL_ONLY), "解除訂閱")
            self.feed.unsubscribe()
            return None
        if self.subscribed:
            raise Problem("請先結束目前的訂閱。")
        self.rid += 1
        if cmd == "contracts":
            if not re.fullmatch("[A-Z0-9]{1,12}", args["root"]):
                raise Problem("商品根格式不符。")
            self.root = args["root"].encode("ascii")
            self.expected = ("catalog", self.rid)
            self.allowance.take()
            self.result(self.api.mdca_commodity_request(
                self.handle, self.rid, EXCHANGE, self.root, b""), "主檔")
            rows = self.receive("catalog")[1]
            self.known.update(code for day, code in rows)
            return [[day, code.decode("ascii")] for day, code in rows]
        self.symbol = args["symbol"].encode("ascii")
        if self.symbol not in self.known:
            raise Problem("請先從當次主檔選擇契約。")
        if cmd == "postclose":
            return self.postclose(args["start"], args["kind"], self.rid)
        if cmd == "snapshot":
            self.expected = ("snapshot", self.rid)
            self.allowance.take()
            self.result(self.api.mdca_quotation_request(
                self.handle, self.rid, EXCHANGE, self.symbol), "快照")
            return self.receive("snapshot")[1]
        if cmd == "subscribe":
            self.feed = Feed("TAIFEX", args["symbol"])
            self.feed.connection(20)
            self.feed.subscribe()
            # 丟棄上一次已解除訂閱的待讀事件，只有本次初始化能建立新基準。
            while True:
                try:
                    self.events.get_nowait()
                except queue.Empty:
                    break
            self.allowance.take()
            self.subscribed = True
            rc = self.api.mdca_quotation_subscribe(self.handle, EXCHANGE, self.symbol, DEAL_ONLY)
            if rc < 0:
                self.subscribed = False
            self.result(rc, "訂閱")
            return None
        if cmd == "kbars":
            left, end = args["left"], args["end"]
            if (type(left) is not int or type(end) is not int or left % 60 or end % 60
                    or not 60 <= end - left <= 86400 or end > int(time.time() // 60) * 60):
                raise Problem("歷史範圍須為已結束的 1 至 1440 分鐘。")
            records = []

            def collect(tag, value):
                if tag == "rows":
                    records.extend(value)
                    if len(records) > 5000:
                        raise Problem("回覆超過批次上限。")

            self.stream(self.symbol, left, end, 30, collect, Event(), request_id=self.rid)
            # 既有分 K 解碼器在主機驗證時區、收盤旗標和價格。
            return records
        raise Problem("未知行情操作。")

    def poll(self):
        # The first callback wakes the queue immediately. Long observations
        # need fewer empty pipe round trips during quiet periods.
        until = time.monotonic() + (.8 if self.following else .2)
        batch = []
        for _ in range(64):
            try:
                event = self.wait(until, "訂閱") if not batch else self.events.get_nowait()
            except (Timeout, queue.Empty):
                break
            if event[0] == "change":
                _, flags, values, changed = event
                state = self.feed.change(self.feed.exchange, self.feed.symbol, flags, values, changed)
                if self.following and getattr(self, "capture", False) is True:
                    values = dict(values, _flags=flags, _updated=sorted(changed))
                batch.append(["BASELINE" if flags & SNAPSHOT and state == "BASELINE" else state, values])
            elif event[0] == "bars" and self.following:
                if getattr(self, "capture", False) is True:
                    batch.append(["BAR_TRACE", event[1]])
                # Open candles can change on every trade. Only closed candles
                # are eligible for storage. The host validates every OHLCV row.
                closed = [row for row in event[1] if row[-1] & CLOSE]
                if closed:
                    batch.append(["CLOSED_BARS", closed])
        self.check()
        return batch


def first_dual(rows):
    """以登入回覆的原始順序鎖定首個國內戶，絕不遞補。僅回傳完整配對的帳戶。"""
    first = None
    overseas = set()
    denied = set()
    has_api = any("APIOK" in row for row in rows)
    for row in rows:
        field = row.get("MKT", b"").strip()
        if not field.isdigit() or len(field) > 10 or (has_api and "APIOK" not in row):
            return None
        flags = int(field)
        if not flags & (0x02 | 0x08):
            continue
        code = row.get("ACNO", b"").strip()
        if not code:
            return None
        if has_api and row["APIOK"].strip().upper() != b"Y":
            denied.add(code)
        if first is None and flags & 0x02:
            first = code
        if flags & 0x08:
            overseas.add(code)
    if first is None or first not in overseas or first in denied:
        return None
    from live.records import read_account
    return read_account(first.decode("ascii"))


class Accounts(Ledger):
    multi_query = True

    def capture_accounts(self, rows):
        self.local = tuple(accounts(rows))
        self.overseas = tuple(accounts(rows, foreign=True))
        self.all_accounts = tuple(dict.fromkeys(self.local + self.overseas))
        self.first = first_dual(rows)

    def start(self, login):
        self.login(provide=lambda _: login)
        return [[a.masked(), a in self.local, a in self.overseas, a == self.first]
                for a in self.all_accounts]

    def action(self, cmd, args):
        if cmd != "query" or args["task"] not in TASKS:
            raise Problem("僅支援帳務查詢清單。")
        seq = len(self.sent) + 1
        if seq > MAX_SEGMENTS:
            raise Problem("已達單次 SOR 工作階段筆數上限。")
        idx, task = args["account"], args["task"]
        if type(idx) is not int or not 0 <= idx < len(self.all_accounts):
            raise Problem("請使用本次登入的帳戶。")
        self.foreign = task in FOREIGN
        self.eligible = self.overseas if self.foreign else self.local
        filters = Filters(args["currency"], args["start"], args["end"])
        filters.validate(task)
        rows = self.fetch(self.all_accounts[idx], task, seq, filters)
        if isinstance(rows, Outcome):
            return [rows.code, rows.values if rows.code == "PARSED" else [], rows.review_dates]
        return ["PARSED" if rows else "EMPTY_TABLE" if rows == [] else "UNKNOWN", rows or [], False]


@contextmanager
def bindings(service):
    if service == "mdc":
        from bars.worker import bindings as market
        with market() as module:
            yield module
    elif sys.platform == "win32":
        from live.sdk import bindings as windows
        with windows() as (_, ledger):
            yield ledger
    else:
        from maclab.worker import load
        yield load(Path("/lesson/sdk"), "sor")[1]


def read():
    line = sys.stdin.buffer.readline(65536)
    if not line.endswith(b"\n"):
        raise EOFError
    return json.loads(line)


def main():
    if not sys.flags.isolated or len(sys.argv) != 2 or sys.argv[1] not in ("mdc", "sor"):
        return 2
    service = sys.argv[1]
    # 原廠 stdout/stderr 不得混入通訊管線。所有回覆都經過欄位白名單。
    pipe = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    with open(os.devnull, "wb") as devnull:
        os.dup2(devnull.fileno(), 1)
        os.dup2(devnull.fileno(), 2)

    def reply(value=None, error=None):
        pipe.write(json.dumps([error, value], allow_nan=False, separators=(",", ":")) + "\n")

    engine = cmd = None
    try:
        interrupted = False
        if read() is not None:
            return 2
        with bindings(service) as module:
            if service == "sor" and sys.platform != "win32":
                module["application"] = None
            with (Quotes if service == "mdc" else Accounts)(module).session() as engine:
                reply()
                cmd, args, ticket = read()
                if cmd != "close":
                    if cmd != "login":
                        raise Problem("請先登入。")
                    engine.allowance = Allowance(ticket)
                    login = tuple(x.encode("utf-8") for x in args["credentials"])
                    if service == "sor" and sys.platform != "win32":
                        app = tuple(x.encode("ascii") for x in args["application"])
                        if len(app) != 3:
                            raise Problem("請確認應用識別。")
                        engine.application = lambda: app
                    if len(login) != 3:
                        raise Problem("登入欄位不符。")
                    result = engine.start(login)
                    del args, login
                    reply(result)
                    while True:
                        cmd, args, ticket = read()
                        if cmd == "disconnect" and service == "sor":
                            reply(engine.confirm_disconnect())
                            if read() != ["close", {}, "-"]:
                                raise Problem("斷線後只接受釋放連線物件。")
                            break
                        if cmd == "close":
                            break
                        engine.allowance = Allowance(ticket)
                        try:
                            reply(engine.action(cmd, args))
                        except Problem:
                            if service != "mdc" or cmd != "poll" or not engine.lost_stream:
                                raise
                            interrupted = True
                            break
        # 只有離開 session 且 Delete 已返回，才送出最後一筆狀態。
        if service == "sor":
            reply({"notified": engine.delete_notified, "returned": engine.delete_returned})
        else:
            reply({"interrupted": interrupted, "closed": engine.close_ok, "terminal": engine.terminal_ok})
        return 0
    except (EOFError, BrokenPipeError, KeyboardInterrupt):
        return 0
    except Problem as exc:
        if (cmd == "login" and isinstance(engine, Quotes)
                and engine.failed_before_handshake(exc)):
            # The bridge also has to verify the worker's normal exit.
            reply({"connect_failed": True, "closed": True, "terminal": True, "interrupted": False})
            return 0
        reply(error=str(exc))
    except Exception as exc:
        reply(error=f"元件中止（{type(exc).__name__}），未傳回原始內容。")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
