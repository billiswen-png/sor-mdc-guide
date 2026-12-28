"""整數口、整數點、新臺幣。研究用模擬帳本，沒有連線或下單介面。"""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from bars.model import iso
from live.common import Problem
from . import strategy


# MDC 商品根、每點金額、每跳點數。
PRODUCTS = {"TX": ("TXF", 200, 1), "MTX": ("MXF", 50, 1)}


@dataclass(frozen=True)
class Model:
    product: str = "MTX"
    fast: int = 2
    slow: int = 5
    capital: int = 1_000_000
    fee: int = 20
    slippage: int = 1
    tax_rate: Decimal = Decimal("0")
    long_only: bool = False

    def __post_init__(self):
        if self.product not in PRODUCTS or not 1 <= self.fast < self.slow <= 60:
            raise Problem("請核對商品。均線需要 1 ≤ fast < slow ≤ 60。")
        if not (1 <= self.capital <= 10**12 and 0 <= self.fee <= 10**6 and 0 <= self.slippage <= 100):
            raise Problem("請核對正整數本金、非負單邊手續費與滑價跳數（0 至 100）。")
        if not self.tax_rate.is_finite() or not 0 <= self.tax_rate <= 1:
            raise Problem("稅率請填 0 至 1 之間的小數。")

    @property
    def point(self):
        return PRODUCTS[self.product][1]

    @property
    def slip(self):
        return PRODUCTS[self.product][2] * self.slippage

    def tax(self, price):
        return int((price * self.point * self.tax_rate).to_integral_value(rounding=ROUND_HALF_UP))


def percent(value, total):
    return round(value * 100 / total, 4) if total else None


class Portfolio:
    label = "原策略"

    def __init__(self, model, symbol, mode):
        self.model, self.symbol, self.mode = model, symbol, mode
        self.closes = []
        self.position = 0
        self.entry = self.pending = self.last = None
        self.gross = self.fees = self.taxes = self.friction = 0
        self.peak = model.capital
        self.signals, self.fills, self.trades, self.equity = [], [], [], []
        self.warm = self.skipped = self.seen = 0

    def append(self, bar):
        if self.last is not None and bar.start != self.last + 60:
            raise Problem("分鐘不連續。請另選連續區間，不跨缺口模擬。")
        self.last = bar.start
        self.closes.append(int(bar.close))
        self.closes = self.closes[-self.model.slow:]

    def close(self, bar):
        """先結束上一個訊號的有效期，再產生新的目標。"""
        self.append(bar)
        if self.pending is not None:
            self.pending["result"] = "EXPIRED"
            self.pending = None
        self.seen += 1
        self.mark(bar.start, int(bar.close), "CLOSE")
        m = self.model
        goal = strategy.target(tuple(self.closes), m.fast, m.slow)
        if goal is None:
            return
        if type(goal) is not int or goal not in (-1, 0, 1):
            raise Problem("策略只能回傳 None、-1、0 或 1。")
        if m.long_only:
            goal = max(goal, 0)
        signal = dict(bar=iso(bar.start), eligible=iso(bar.start + 60), close=int(bar.close),
                      position=self.position, target=goal, result="HOLD")
        self.signals.append(signal)
        if goal != self.direction:
            signal["result"] = "PENDING"
            self.pending = signal

    def match(self, start, price, event, volumes=(None, None)):
        """只有下一分鐘的指定事件可改變持倉。反手拆成平倉和新倉。"""
        if self.pending is None or start != self.last + 60:
            return
        goal = self.pending["target"]
        if self.position:
            self.leg(start, price, event, -self.position, volumes)
        if goal:
            self.leg(start, price, event, goal, volumes)
        self.pending["result"] = "FILLED"
        self.pending = None
        self.mark(start, price, event)

    @property
    def direction(self):
        return (self.position > 0) - (self.position < 0)

    def on_update(self, start, price, volumes, ready):
        if ready is not None and self.pending is ready:
            self.match(start, price, "UPDATE", volumes)

    def on_replay(self, bar):
        self.match(bar.start, int(bar.close), "NEXT_CLOSE")
        self.close(bar)

    def on_bar(self, bar):
        self.match(bar.start, int(bar.open), "OPEN")
        self.close(bar)

    def leg(self, start, price, event, quantity, volumes, reason="STRATEGY"):
        m = self.model
        size = abs(quantity)
        side = 1 if quantity > 0 else -1
        if not size or self.position and quantity != -self.position:
            raise Problem("只允許整批建倉或平倉。")
        executed = price + side * m.slip
        if executed <= 0:
            raise Problem("滑價後價格不合理，請調低跳數。")
        tax = size * m.tax(executed)
        fee = size * m.fee
        slip = size * m.slip * m.point
        self.fees += fee
        self.taxes += tax
        self.friction += slip
        signal = self.pending["bar"] if reason == "STRATEGY" else self.entry["signal"]
        fill = dict(signal=signal, minute=iso(start), event=event, contracts=size, reason=reason,
                    side="BUY" if side > 0 else "SELL", action="EXIT" if self.position else "ENTER",
                    reference=price, price=executed, slippage=slip, fee=fee, tax=tax,
                    volume_before=volumes[0], volume_now=volumes[1])
        self.fills.append(fill)
        if self.position:
            old = self.entry
            gross = self.position * (executed - old["price"]) * m.point
            self.gross += gross
            costs = old["fee"] + fee + old["tax"] + tax
            self.trades.append(dict(entry=old["minute"], exit=iso(start), position=self.position,
                                    entry_price=old["price"], exit_price=executed, gross=gross,
                                    fees=old["fee"] + fee, tax=old["tax"] + tax, net=gross - costs,
                                    reason=reason))
            self.entry = None
        else:
            self.entry = fill
        self.position += quantity

    def value(self, price):
        floating = self.position * (price - self.entry["price"]) * self.model.point if self.position else 0
        return self.model.capital + self.gross - self.fees - self.taxes + floating

    def mark(self, start, price, event):
        floating = self.position * (price - self.entry["price"]) * self.model.point if self.position else 0
        value = self.value(price)
        self.peak = max(self.peak, value)
        loss = self.peak - value
        self.equity.append(dict(minute=iso(start), event=event, mark=price, position=self.position,
                                floating=floating, equity=value, drawdown=loss,
                                drawdown_pct=percent(loss, self.peak)))

    def summary(self, partial=False):
        pnl = [trade["net"] for trade in self.trades]
        wins = [n for n in pnl if n > 0]
        losses = -sum(n for n in pnl if n < 0)
        mark = self.equity[-1] if self.equity else {}
        net = mark.get("equity", self.model.capital) - self.model.capital
        status = "COMPLETE" if self.signals else "WARMUP"
        if self.mode == "live":
            status = "OBSERVED" if self.signals else "WARMUP"
        if partial:
            status = "PARTIAL"
        m = self.model
        return dict(mode=self.mode, status=status, symbol=self.symbol, product=m.product,
                    fast=m.fast, slow=m.slow, long_only=m.long_only, capital=m.capital,
                    point=m.point, tick=PRODUCTS[m.product][2], fee=m.fee,
                    slippage=m.slippage, tax_rate=str(m.tax_rate),
                    start=self.equity[0]["minute"] if self.equity else None, end=mark.get("minute"),
                    bars=self.seen, warmup=self.warm, excluded=self.skipped,
                    signals=len(self.signals), expired=sum(s["result"] == "EXPIRED" for s in self.signals),
                    pending=self.pending is not None, fills=len(self.fills), trades=len(pnl),
                    contracts=sum(f["contracts"] for f in self.fills),
                    max_position=max((f["contracts"] for f in self.fills), default=0),
                    wins=len(wins), win_rate_pct=percent(len(wins), len(pnl)),
                    profit_factor=round(sum(wins) / losses, 4) if losses else None,
                    position=self.position, gross=self.gross, fees=self.fees, taxes=self.taxes,
                    slippage_cost=self.friction, realized_net=sum(pnl), floating=mark.get("floating", 0),
                    net=net, return_pct=percent(net, m.capital), equity=m.capital + net,
                    max_drawdown=max((e["drawdown"] for e in self.equity), default=0),
                    max_drawdown_pct=max((e["drawdown_pct"] for e in self.equity), default=0))
