"""參數網格、可重現的資料範例與按時間排序的固定長度窗口。"""

from dataclasses import dataclass, replace
from decimal import Decimal
from itertools import product
import re

from bars.model import Bar, iso, minute
from live.common import Problem
from paper.data import dataset, select
from paper.engine import Model
from paper.risk import Rules


def synthetic():
    """300 根合成棒。行情先有方向，接著來回變動，最後方向再改變。"""
    start = minute("2026-01-05 08:45")
    price, seed = 1000, 275
    rows = []
    for i in range(300):
        seed = (seed * 16807) % 2147483647
        noise = seed % 7 - 3
        trend = (2, -2, 1, -1, 2, -2)[i // 50]
        move = trend + noise if i < 150 or i >= 240 else (4 if i % 2 else -4) + noise
        end = price + move
        rows.append(Bar(start + 60 * i, price, max(price, end) + seed % 3,
                        min(price, end) - (seed // 3) % 3, end, 5 + seed % 21, "CLOSED"))
        price = end
    return rows


@dataclass(frozen=True)
class Plan:
    product: str = "DEMO"
    train: int = 120
    test: int = 30
    gap: int = 5
    holdout: int = 50
    min_trades: int = 2
    objective: str = "net-dd"
    fast: str = "2,4"
    slow: str = "6,10"
    stop_loss: str = "off"
    take_profit: str = "off"
    trailing_stop: str = "off"
    daily_loss: str = "off"
    risk_pct: str | None = None
    max_contracts: int = 1
    margin: int | None = None
    capital: int = 1_000_000
    fee: int = 20
    slippage: int = 1
    tax_rate: str | None = None
    long_only: bool = False
    since: str | None = None
    until: str | None = None
    day_window: str | None = None


DEMO = Plan(stop_loss="4,8", take_profit="6,12", trailing_stop="off,5")


@dataclass(frozen=True)
class Trial:
    key: str
    model: Model
    rules: Rules | None

    def params(self):
        return dict(candidate=self.key, fast=self.model.fast, slow=self.model.slow,
                    **(self.rules or Rules()).settings())


def values(text, optional=False):
    items = set()
    for token in text.split(","):
        token = token.strip()
        if optional and token == "off":
            items.add(None)
        elif re.fullmatch("[1-9][0-9]{0,11}", token):
            items.add(int(token))
        else:
            raise Problem("參數清單請用半形逗號分隔正整數。風控項目可填 off。")
    return sorted(items, key=lambda x: x or 0)


def grid(plan):
    if plan.min_trades < 1 or plan.objective not in ("net", "net-dd"):
        raise Problem("至少需要 1 筆自然平倉，請核對評分方式。")
    tax = plan.tax_rate if plan.tax_rate is not None else ("0" if plan.product == "DEMO" else "0.00002")
    base = Model(product=plan.product, capital=plan.capital, fee=plan.fee, slippage=plan.slippage,
                 tax_rate=Decimal(tax), long_only=plan.long_only)
    pct = Decimal(plan.risk_pct) if plan.risk_pct is not None else None
    fasts, slows = values(plan.fast), values(plan.slow)
    if max(fasts) >= 60 or max(slows) > 60:
        raise Problem("快線最多 59 根，慢線最多 60 根。")
    pairs = [(f, s) for f in fasts for s in slows if f < s]
    if not pairs:
        raise Problem("沒有快線小於慢線的有效組合。")
    axes = [values(x, True) for x in (plan.stop_loss, plan.take_profit, plan.trailing_stop, plan.daily_loss)]
    trials = []
    for (f, s), stop, take, trail, daily in product(pairs, *axes):
        model = replace(base, fast=f, slow=s)
        rules = Rules(stop, take, trail, pct, plan.max_contracts, plan.margin, daily)
        if rules == Rules():
            rules = None
        else:
            rules.validate(model)
        trials.append(Trial(f"P{len(trials) + 1:03d}", model, rules))
        if len(trials) > 512:
            raise Problem("單次教學搜尋上限為 512 組。請先縮小網格，這是本機運算限制。")
    return Trial("BASE", base, None), trials


def source(plan, data):
    if data is None:
        if plan.product != "DEMO":
            raise Problem("請指定已下載的資料夾、SQLite 或一分 K CSV。")
        return "SIM.01", synthetic()
    return dataset(data, plan.product)


def prepare(rows, plan):
    """預設一根一單位。指定每日區間時，一個完整日內區間為一單位。"""
    if not plan.day_window:
        chosen, excluded = select(rows, plan.since, plan.until)
        return [[bar] for bar in chosen], excluded
    if plan.since or plan.until:
        raise Problem("每日固定時段與 --from、--to 請擇一使用。")
    m = re.fullmatch(r"(\d\d:\d\d)-(\d\d:\d\d)", plan.day_window)
    if not m:
        raise Problem("每日時段格式為 09:00-10:00。")
    a, b = m.groups()
    minute("2000-01-01 " + a)
    minute("2000-01-01 " + b)
    if a >= b:
        raise Problem("多日時段須在同一個日曆日內，起點早於終點。")
    dates, previous = {}, -1
    for bar in rows:
        stamp = iso(bar.start)
        if a <= stamp[11:16] < b:
            if bar.start <= previous:
                raise Problem("每日區間出現重複或逆序資料。")
            previous = bar.start
            dates.setdefault(stamp[:10], []).append(bar)
    if not dates:
        raise Problem("每日區間沒有資料。")
    groups = [select(day, date + " " + a, date + " " + b)[0] for date, day in dates.items()]
    return groups, len(rows) - sum(map(len, groups))


def windows(n, plan):
    """右端不含。先保留最終段與隔離，再從右邊對齊所有完整的測試段。"""
    t, v, g, h = plan.train, plan.test, plan.gap, plan.holdout
    if min(t, v, h) < 1 or g < 0:
        raise Problem("訓練、測試與最終段需大於零，隔離長度不能為負。")
    need = t + 2 * v + 2 * g + h
    if n < need:
        raise Problem(f"至少需 {need} 個單位才能做兩輪，目前只有 {n}。請縮短窗口或改選已下載資料。")
    boundary = n - h - g
    offset = (boundary - g - t) % v
    folds = [(i, i + t, i + t + g, i + t + g + v)
             for i in range(offset, boundary - t - g, v)]
    return folds, (boundary - t, boundary, n - h, n)


def experiment(rows, plan):
    base, trials = grid(plan)
    groups, excluded = prepare(rows, plan)
    folds, final = windows(len(groups), plan)
    warm = max([base.model.slow] + [x.model.slow for x in trials]) - 1
    shortest = len(groups[0]) if plan.day_window else min(plan.train, plan.test, plan.holdout)
    if shortest < warm + 3:
        raise Problem(f"每個獨立區間至少需 {warm+3} 根，含共同暖機、訊號、成交和期末結束。")
    return groups, excluded, base, trials, folds, final, warm
