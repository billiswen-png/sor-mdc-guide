"""第 20–22 課。所有規則只作用在本機模擬帳本。"""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from bars.model import TZ, iso
from live.common import Problem
from .engine import Portfolio


def day_key(start):
    """本課以台北 15:00 為分界，標示區間起始的日曆日，不推算交易所營業日。"""
    return (datetime.fromtimestamp(start, TZ) - timedelta(hours=15)).date().isoformat()


@dataclass(frozen=True)
class Rules:
    stop_loss: int | None = None
    take_profit: int | None = None
    trailing_stop: int | None = None
    risk_pct: Decimal | None = None
    max_contracts: int = 1
    margin: int | None = None
    daily_loss: int | None = None

    def validate(self, model):
        for n in (self.stop_loss, self.take_profit, self.trailing_stop, self.daily_loss, self.margin,
                  self.max_contracts):
            if n is not None and (type(n) is not int or not 1 <= n <= 10**12):
                raise Problem("停損、停利、移動距離、保證金、日限額和口數須為正整數。")
        if self.risk_pct is not None:
            if not self.risk_pct.is_finite() or not 0 < self.risk_pct <= 100 or not self.stop_loss:
                raise Problem("--risk-pct 須大於 0、至多 100，並指定 --stop-loss。")
        if self.max_contracts > 1 and self.risk_pct is None:
            raise Problem("多口練習請先指定 --risk-pct 與 --stop-loss，由可承擔損失決定口數。")
        if any(x is not None and x <= model.slip for x in (self.stop_loss, self.trailing_stop)):
            raise Problem("停損及移動距離須大於單邊滑價點數，避免進場當下已碰線。")
        if self == Rules():
            raise Problem("請至少選擇一條風控規則。")

    def settings(self):
        return {k: str(v) if isinstance(v, Decimal) else v for k, v in asdict(self).items()}

    def size(self, m, equity, direction, reference, day_pnl):
        """以滑價後進場價設定固定停損，再估出場滑價、雙邊費稅。"""
        entry = reference + direction * m.slip
        stop = entry - direction * self.stop_loss if self.stop_loss else reference
        exit_price = stop - direction * m.slip
        if min(entry, exit_price) <= 0:
            raise Problem("進出價不合理，請核對點數、滑價和商品。")
        per_lot = abs(entry - exit_price) * m.point + 2 * m.fee + m.tax(entry) + m.tax(exit_price)
        budget = max(0, equity)
        if self.risk_pct is not None:
            budget = int(budget * self.risk_pct / 100)
        if self.daily_loss:
            budget = min(budget, max(0, self.daily_loss + day_pnl))
        qty = min(self.max_contracts, budget // max(1, per_lot))
        if self.margin:
            qty = min(qty, max(0, equity) // self.margin)
        return qty, per_lot, budget


class Managed(Portfolio):
    label = "風控版"

    def __init__(self, model, symbol, mode, rules):
        super().__init__(model, symbol, mode)
        rules.validate(model)
        self.rules = rules
        self.events = []
        self.day = self.anchor = self.exited = self.wait_exit = None
        self.base = model.capital
        self.prior = 0
        self.locked = False
        self.locks = self.ambiguous = self.rejected = 0
        self.worst_day = 0

    def log(self, start, code, price, **details):
        self.events.append(dict(minute=iso(start), day=self.day, code=code, reference=price,
                                position=self.position, day_pnl=self.value(price) - self.base, **details))

    def roll(self, start):
        key = day_key(start)
        if self.day == key:
            return
        if self.day is not None:
            if self.mode == "live" and self.rules.daily_loss:
                raise Problem("跨過台北 15:00，請結束本段並重新核對新時段。")
            self.base = self.equity[-1]["equity"] if self.equity else self.model.capital
            self.locked = False
        else:
            self.base = self.model.capital - self.prior
        self.day = key

    def check_day(self, start, price):
        pnl = self.value(price) - self.base
        self.worst_day = min(self.worst_day, pnl)
        if self.rules.daily_loss and pnl <= -self.rules.daily_loss and not self.locked:
            self.locked = True
            self.locks += 1
            self.log(start, "LOCK", price)
            if self.mode == "live":
                print("PAPER 風控版｜已觸及單日虧損門檻，停止新增部位。", flush=True)
        return self.locked

    def levels(self):
        """傳回當下已生效的防守線、原因及停利線。防守線同價時日限額優先。"""
        d, r, entry = self.direction, self.rules, self.entry["price"]
        candidates = []
        if r.daily_loss:
            # 最小的不利整點變動，使含浮動權益跌至日初權益減限額。
            step = abs(self.position) * self.model.point
            room = self.value(entry) - self.base + r.daily_loss
            points = (room + step - 1) // step
            candidates.append((entry - d * points, "DAILY_LOSS"))
        if r.stop_loss:
            candidates.append((entry - d * r.stop_loss, "STOP_LOSS"))
        if r.trailing_stop:
            candidates.append((self.anchor - d * r.trailing_stop, "TRAIL"))
        stop, why = max(candidates, key=lambda a: d * a[0], default=(None, None))
        target = entry + d * r.take_profit if r.take_profit else None
        return stop, why, target

    def advance(self, start, price):
        if self.rules.trailing_stop and self.direction * (price - self.anchor) > 0:
            self.anchor = price
            self.log(start, "RATCHET", price, level=price - self.direction * self.rules.trailing_stop)

    def touch(self, price):
        if not self.position:
            return None
        stop, why, target = self.levels()
        d = self.direction
        if stop is not None and d * (price - stop) <= 0:
            return why, stop
        if target is not None and d * (price - target) >= 0:
            return "TAKE_PROFIT", target
        return None

    def cancel(self, result):
        if self.pending is not None:
            self.pending["result"] = result
            self.pending = None

    def protect(self, start, price, event, hit, volumes=(None, None)):
        reason, level = hit
        self.cancel("CANCELLED")
        self.check_day(start, price)
        self.leg(start, price, event, -self.position, volumes, reason)
        self.mark(start, price, event)
        self.log(start, reason, price, level=level, contracts=self.fills[-1]["contracts"])
        self.check_day(start, price)
        self.anchor = self.wait_exit = None
        self.exited = start

    def match(self, start, price, event, volumes=(None, None)):
        if self.pending is None or start != self.last + 60:
            return
        goal = self.pending["target"]
        if self.position:
            self.leg(start, price, event, -self.position, volumes)
            self.anchor = None
        # 反手先清算平倉費用，扣完才重算日損及新部位。
        self.check_day(start, price)
        result = "FILLED"
        if goal and not self.locked:
            equity = self.value(price)
            qty, unit, budget = self.rules.size(self.model, equity, goal, price, equity - self.base)
            self.log(start, "SIZE" if qty else "NO_SIZE", price,
                     contracts=qty, per_lot=unit, budget=budget)
            if qty:
                self.leg(start, price, event, goal * qty, volumes)
                self.anchor = self.entry["price"]
            else:
                self.rejected += 1
                result = "NO_SIZE"
        elif goal:
            result = "LOCKED"
        self.cancel(result)
        self.mark(start, price, event)
        self.check_day(start, price)

    def observe(self, start, price, event, volumes, ready):
        self.roll(start)
        if self.wait_exit:
            if ready is self.pending:
                self.protect(start, price, event, self.wait_exit, volumes)
            return
        hit = self.touch(price)
        if hit:
            self.protect(start, price, event, hit, volumes)
            return
        if ready is not None and ready is self.pending:
            self.match(start, price, event, volumes)
        if self.position and event == "UPDATE":
            self.check_day(start, price)
            self.advance(start, price)

    def on_update(self, start, price, volumes, ready):
        self.observe(start, price, "UPDATE", volumes, ready)

    def on_replay(self, bar):
        self.observe(bar.start, int(bar.close), "NEXT_CLOSE", (None, None), self.pending)
        self.close(bar)

    def on_bar(self, bar):
        # 開盤跳空先處理已有部位，才考慮上根的策略訊號。
        self.observe(bar.start, int(bar.open), "OPEN", (None, None), self.pending)
        if self.position:
            stop, why, target = self.levels()
            low, high = int(bar.low), int(bar.high)
            adverse, best = (low, high) if self.position > 0 else (high, low)
            down = stop is not None and self.direction * (adverse - stop) <= 0
            up = target is not None and self.direction * (best - target) >= 0
            if down and up:
                self.ambiguous += 1
                self.log(bar.start, "BOTH", int(bar.open), level=stop)
            if down or up:
                level, code = (stop, why) if down else (target, "TAKE_PROFIT")
                self.protect(bar.start, level, "RANGE", (code, level))
            else:
                # 高低點的先後順序未知，這次更新的移動線從下一根開始用。
                self.advance(bar.start, best)
        self.close(bar)

    def close(self, bar):
        self.roll(bar.start)
        price = int(bar.close)
        if self.mode != "backtest" and self.position and not self.wait_exit:
            # 只在收盤才看到越線，保留強制出場，不能倒填該分鐘高低價。
            self.wait_exit = self.touch(price)
            if self.wait_exit:
                self.log(bar.start, "WAIT_" + self.wait_exit[0], price, level=self.wait_exit[1])
            else:
                self.advance(bar.start, price)
        self.check_day(bar.start, price)
        super().close(bar)
        if self.wait_exit:
            self.cancel("OVERRIDDEN")
            self.pending = dict(bar=iso(bar.start), eligible=iso(bar.start + 60), close=price,
                                position=self.position, target=0, result="PENDING")
            self.signals.append(self.pending)
        elif self.locked or self.exited == bar.start:
            self.cancel("LOCKED" if self.locked else "COOLDOWN")

    def summary(self, partial=False):
        data = super().summary(partial)
        data.update(rules=self.rules.settings(), locked=self.locked, locks=self.locks,
                    rejected=self.rejected, ambiguous=self.ambiguous, day=self.day,
                    prior_day_pnl=self.prior, day_pnl=data["equity"] - self.base,
                    worst_day_pnl=self.worst_day, waiting=self.wait_exit[0] if self.wait_exit else None)
        return data
