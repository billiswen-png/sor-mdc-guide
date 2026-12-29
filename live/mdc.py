"""TAIFEX 單商品行情。保留回呼的生命週期，不把 SDK 指標交給別的執行緒。"""

from contextlib import contextmanager
from ctypes import byref, c_char_p, c_int
from datetime import date, datetime, timedelta, timezone
import math
import re
import time

from lab.mapping import DEAL_BITS, deal_fields
from lab.model import Feed, SNAPSHOT, REALTIME
from .common import Events, Problem, Timeout, choose, credentials
from .usage import Allowance

EXCHANGE = b"TAIFEX"
DEAL_ONLY = 1
TAIPEI = timezone(timedelta(hours=8))


def valid_day(day):
    try:
        date(day // 10000, day // 100 % 100, day % 100)
        return True
    except ValueError:
        return False


def available(response, root, today):
    if response.ErrorCode:
        raise Problem(f"商品檔 ErrorCode={response.ErrorCode}")
    count = response.CommodityCount
    if not 0 < count <= 500000 or not response.Commodity:
        raise Problem("沒有可讀的商品資料，請檢查行情權限。")
    result = set()
    for index in range(count):
        row = response.Commodity[index]
        if row.ExchangeAbbr != EXCHANGE or row.CommRootAbbr != root:
            continue
        if not re.fullmatch(rb"[A-Za-z0-9_.-]{1,32}", row.Code):
            continue
        end = row.LastTradingday or row.ExpireDate
        if (end < today or row.CreateDate > today or not valid_day(end)
                or (row.CreateDate and not valid_day(row.CreateDate))):
            continue
        result.add((end, row.Code))
    if not result:
        raise Problem("沒有符合日期和商品根的有效契約，請核對主檔及電腦日期。")
    return sorted(result)


def quote_values(q):
    if not q.Deal:
        return {}, set()
    deal = q.Deal[0]
    values = {name: getattr(deal, name) for name, flag in DEAL_BITS.items()
              if deal._flag.Exist & flag}
    if "LastPrice" in values and not math.isfinite(values["LastPrice"]):
        values.pop("LastPrice")
    if "Date" in values and not valid_day(values["Date"]):
        values.pop("Date")
    return deal_fields(deal._flag.Exist, deal._flag.Update, values)


def display_values(values, show):
    if not show:
        return "數值已遮蔽"
    return " ".join(f"{key}={values.get(key, 'NA')}" for key in DEAL_BITS)


class Market(Events):
    def __init__(self, module, root):
        super().__init__()
        self.api = module["mdc_api"]
        self.prompt = module.get("prompt")
        self.allowance = module.get("allowance") or Allowance()
        self.linux_version = module.get("linux_version")
        self.platform_name = module.get("platform_name", "MDC Linux" if self.linux_version else "MDC DLL")
        self.root = root
        self.handle = 0
        self.symbol = None
        self.released = False
        self.close_ok = self.terminal_ok = False
        self.lost_stream = False
        self.last_state = 0
        self.subscribed = False
        self.ready = False
        self.expected = None
        self.listener = module["MdcaListener"]()
        hooks = {"connection_state": self.connection, "commodity_response": self.catalog,
                 "quotation_response": self.snapshot, "quotation_change": self.change}
        if hasattr(self, "history_response"):
            hooks["history_response"] = self.history_response
        for name, kind in self.listener._fields_:
            callback = hooks.get(name, lambda *args: None)
            setattr(self.listener, name, kind(self.guarded(callback)))

    def connection(self, handle, state, description):
        if handle != self.handle:
            return
        self.last_state = state
        # Only a connection failure on an active stream can be retried.
        # Login errors, local close and server kick-out remain terminal.
        if state == 2 and self.ready and self.subscribed and not self.closing:
            self.lost_stream = True
        if state >= 30:
            self.released = True
        if state == 2 or state >= 30 or (self.ready and state != 20):
            self.failure = f"MDC 連線中止，state={state}，請核對端點、權限與資源。"
        elif state == 20:
            if not self.ready:
                self.ready = True
                self.events.put_nowait(("ready",))
        else:
            self.events.put_nowait(("state", state))

    def catalog(self, handle, rid, response):
        if handle != self.handle or self.expected != ("catalog", rid):
            return
        if not response:
            raise Problem("商品檔回呼缺少資料。")
        today = int(datetime.now(TAIPEI).strftime("%Y%m%d"))
        contracts = available(response[0], self.root, today)
        self.expected = None
        self.events.put_nowait(("catalog", contracts))

    def matches(self, q):
        return q.Exchange == EXCHANGE and self.symbol and q.Commodity == self.symbol

    def snapshot(self, handle, rid, response):
        if handle != self.handle or self.expected != ("snapshot", rid):
            return
        if not response:
            raise Problem("快照回呼缺少資料。")
        reply = response[0]
        if reply.ErrorCode or reply.QuotationCount != 1 or not reply.Quotation:
            raise Problem(f"單商品快照無法確認，ErrorCode={reply.ErrorCode}，筆數={reply.QuotationCount}")
        q = reply.Quotation[0]
        if not self.matches(q):
            raise Problem("快照交易所或契約與請求不符。")
        values, _ = quote_values(q)
        self.expected = None
        self.events.put_nowait(("snapshot", values))

    def change(self, handle, quotation, flags):
        if handle != self.handle or not self.subscribed or not quotation:
            return
        q = quotation[0]
        if self.matches(q) and flags & (SNAPSHOT | REALTIME):
            values, changes = quote_values(q)
            self.events.put_nowait(("change", flags, values, changes))

    @contextmanager
    def session(self):
        api = self.api
        api.mdca_file_version.argtypes = []
        api.mdca_file_version.restype = c_char_p
        version = api.mdca_file_version() or b""
        if not re.fullmatch(rb"[0-9.]{1,32}", version):
            raise Problem("無法辨認目前載入的 MDC 版本。")
        if self.linux_version and version != self.linux_version:
            raise Problem(f"{self.platform_name} 版號不符，停止載入。")
        print(self.platform_name, version.decode("ascii"))
        if not api.mdca_initial():
            raise Problem("mdca_initial 失敗。")
        try:
            api.mdca_log_flag.argtypes = [c_int]
            api.mdca_log_flag.restype = c_int
            if api.mdca_log_flag(0) < 0:
                raise Problem("無法關閉 MDC 日誌，停止登入。")
            self.handle = api.mdca_connection_create(byref(self.listener), False, False)
            if self.handle <= 0:
                raise Problem("無法建立 MDC handle。")
            yield self
        finally:
            self.closing = True
            try:
                if self.handle > 0 and not self.released:
                    if self.subscribed:
                        rc = api.mdca_quotation_unsubscribe(
                            self.handle, EXCHANGE, self.symbol, DEAL_ONLY)
                        print(f"MDC 已要求解除訂閱，回傳碼 {rc}")
                    self.close_ok = api.mdca_connection_close(self.handle) == 0
                elif self.released:
                    self.close_ok = True
            finally:
                self.terminal_ok = bool(api.mdca_terminal())

    def result(self, rc, action):
        if rc < 0:
            raise Problem(f"MDC {action} 未受理，回傳碼 {rc}。")
        self.check()

    def receive(self, name, timeout=25):
        deadline = time.monotonic() + timeout
        while True:
            event = self.wait(deadline, name)
            if event[0] == name:
                return event
            if event[0] == "state":
                print(f"MDC state={event[1]}")

    def login(self):
        login = (self.prompt or credentials)("MDC")
        self.allowance.take()
        self.result(self.api.mdca_connection_start(self.handle, *login), "登入")
        del login
        self.receive("ready")
        print("MDC Complete (20) | 已就緒")

    def watch(self, seconds, show):
        self.expected = ("catalog", 1)
        self.allowance.take()
        self.result(self.api.mdca_commodity_request(
            self.handle, 1, EXCHANGE, self.root, b""), "查商品檔")
        contracts = self.receive("catalog")[1]
        for i, (end, code) in enumerate(contracts, 1):
            print(f"{i}. TAIFEX / {code.decode('ascii')}  最後交易日 {end}")
        selection = self.prompt("pick", len(contracts)) if self.prompt else choose(len(contracts), "請輸入一個合約編號，勿選已收盤的到期契約 ")
        self.check()
        self.symbol = contracts[selection][1]
        self.expected = ("snapshot", 2)
        self.allowance.take()
        self.result(self.api.mdca_quotation_request(
            self.handle, 2, EXCHANGE, self.symbol), "查快照")
        values = self.receive("snapshot")[1]
        print("SNAPSHOT | 單次快照", display_values(values, show))
        feed = Feed("TAIFEX", self.symbol.decode("ascii"))
        feed.connection(20)
        feed.subscribe()
        self.check()
        self.allowance.take()
        self.subscribed = True  # 原生函式返回前就可能有回呼
        rc = self.api.mdca_quotation_subscribe(self.handle, EXCHANGE, self.symbol, DEAL_ONLY)
        if rc < 0:
            self.subscribed = False
        self.result(rc, "訂閱")
        print(f"已受理訂閱，觀察 {seconds} 秒。每秒最多顯示一次即時更新。")
        deadline = time.monotonic() + seconds
        realtime = 0
        printed = 0.0
        baseline = False
        while True:
            try:
                event = self.wait(deadline, "觀察")
            except Timeout:
                break
            if event[0] != "change":
                continue
            _, flags, data, changed = event
            state = feed.change(feed.exchange, feed.symbol, flags, data, changed)
            if flags & SNAPSHOT:
                baseline = state == "BASELINE"
                print(state, "| 訂閱初始化", display_values(data, show))
            elif flags & REALTIME:
                realtime += 1
                now = time.monotonic()
                if now - printed >= 1:
                    print("REALTIME |", state, display_values(data, show))
                    printed = now
        self.check()
        print(f"即時回呼 {realtime} 次，可信成交更新 {feed.updates} 次。")
        if not baseline or not realtime or not feed.updates or feed.baseline is None:
            print("INCOMPLETE | 尚未完整驗證即時成交。請檢查時段、權限和欄位。")
            return False
        return True
