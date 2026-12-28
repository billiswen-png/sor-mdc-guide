"""每個物件只代表一個工作階段。斷線後建立新的物件，不沿用舊資料。"""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

SNAPSHOT, REALTIME, LAST_RECORD = 0x1, 0x2, 0x10000
TRADE_FIELDS = {"Date", "Time", "LastPrice", "Volume", "TotalVolume"}


@dataclass
class Feed:
    """單一商品，單一交易時段。輸入為轉換後的欄名與值，沒有原生指標。"""

    exchange: str
    symbol: str
    ready: bool = False
    pending: int | None = None
    baseline: int | None = None
    updates: int = 0
    active: bool = False

    def connection(self, state: int) -> None:
        self.ready = state == 20
        if not self.ready:
            self.pending = self.baseline = None
            self.active = False
            self.updates = 0

    def request(self, rid: int) -> None:
        if not self.ready or self.pending is not None or rid <= 0 or self.active:
            raise ValueError("快照請求條件不符")
        self.pending = rid

    def response(self, rid: int, exchange: str, symbol: str, error: int, count: int) -> str:
        if self.pending is None or self.pending != rid:
            return "UNMATCHED"
        self.pending = None
        if error != 0 or count != 1 or (exchange, symbol) != (self.exchange, self.symbol):
            return "UNKNOWN"
        return "SNAPSHOT"

    def subscribe(self) -> None:
        if not self.ready or self.pending is not None or self.active:
            raise ValueError("尚未就緒、快照未完成或已訂閱")
        self.active = True
        self.baseline = None

    def change(self, exchange: str, symbol: str, flags: int, deal: dict,
               updated: set[str]) -> str:
        if not self.active or (exchange, symbol) != (self.exchange, self.symbol):
            return "UNMATCHED"
        total = deal.get("TotalVolume")
        if flags & SNAPSHOT:
            self.baseline = total if type(total) is int and total >= 0 else None
            return "BASELINE" if self.baseline is not None else "UNKNOWN"
        if not flags & REALTIME or "TotalVolume" not in updated:
            return "NO_TRADE"
        if (self.baseline is None or not TRADE_FIELDS.issubset(deal)
                or any(deal[k] is None for k in TRADE_FIELDS)
                or type(total) is not int or type(deal["Volume"]) is not int
                or deal["Volume"] <= 0 or total < self.baseline):
            self.baseline = None  # 重設、缺欄或未同步，重新等初始化快照
            return "UNKNOWN"
        if total == self.baseline:
            return "DUPLICATE"
        self.baseline = total
        self.updates += 1  # 計算「可採信的更新次數」，不推算成交筆數
        return "TRADE_UPDATE"

    def unsubscribe(self) -> None:
        self.active = False
        self.baseline = None


@dataclass
class Inquiry:
    """把原始 TaskResult 正規化後再交給這一層。每次只允許一筆查詢。"""

    ready: bool = False
    pending: tuple[int, str] | None = None
    status: str = "UNKNOWN"

    def begin(self, seq: int, task: str) -> None:
        if not self.ready or self.pending is not None or task not in {"QBal", "QINV"}:
            raise ValueError("未就緒、尚有查詢或不在唯讀清單內")
        self.pending = (seq, task)
        self.status = "PENDING"

    def finish(self, seq: int, task: str, *, ok: bool, rows: list[dict] | None) -> str:
        if self.pending != (seq, task):
            return "UNMATCHED"
        self.pending = None
        self.status = "UNKNOWN"
        if not ok or not rows:
            return self.status
        # 教學限定一筆 NTX 權益，或所有明細 OQTY 可讀。保留數值 0。
        if task == "QBal" and (len(rows) != 1 or rows[0].get("MCODE") != "NTX"):
            return self.status
        key = "BALN" if task == "QBal" else "OQTY"
        try:
            values = [Decimal(str(row[key])) for row in rows]
        except (KeyError, InvalidOperation):
            return self.status
        if not all(v.is_finite() for v in values):
            return self.status
        if task == "QINV" and any(v < 0 or v != v.to_integral_value() for v in values):
            return self.status
        self.status = "PARSED"
        return self.status

    def disconnect(self) -> None:
        self.ready = False
        self.pending = None
        self.status = "UNKNOWN"


@dataclass
class Order:
    """重播一筆委託的已正規化回報。沒有建立委託或連線能力。"""

    reference: str
    quantity: int
    state: str = "PENDING"
    filled: int = 0
    fills: dict[str, int] = field(default_factory=dict)

    def ack(self, accepted: bool) -> None:
        if self.state != "PENDING":
            self.state = "RECONCILE"
        else:
            self.state = "ACKED" if accepted else "REJECTED"

    def confirm(self) -> None:
        self.state = "WORKING" if self.state == "ACKED" else "RECONCILE"

    def fill(self, reference: str, trade_id: str, quantity: int) -> str:
        if reference != self.reference:
            return "UNMATCHED"
        if trade_id and self.fills.get(trade_id) == quantity:
            return "DUPLICATE"
        if (self.state not in {"WORKING", "PARTIAL"} or not trade_id
                or trade_id in self.fills or type(quantity) is not int
                or quantity <= 0 or self.filled + quantity > self.quantity):
            self.state = "RECONCILE"
            return self.state
        self.fills[trade_id] = quantity
        self.filled += quantity
        self.state = "FILLED" if self.filled == self.quantity else "PARTIAL"
        return self.state
