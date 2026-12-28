from contextlib import closing
import sqlite3
from decimal import Decimal
from tests.fixtures import demo
from bars.store import Book, DDL
from bars.model import minute, Bar
from paper.engine import Model, Portfolio
from paper.report import render
from paper.compare import render_pair, results
from paper.risk import Managed, Rules
from paper.stream import simulate
from study.design import Plan

def example():
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(DDL)
        book = Book(None, "demo", demo.SYMBOL, db)
        list(demo.simulate(book))
        return book.rows()


def sample():
    account = simulate(Portfolio(Model(), "SIM.01", "backtest"), example())
    return render(account, public=True)


def sample_pair():
    rows, m = example(), Model()
    a = simulate(Portfolio(m, "SIM.01", "backtest"), rows)
    b = simulate(Managed(m, "SIM.01", "backtest", demo_rules()), rows)
    return render_pair(a, b, results(a, b), public=True)


def demo_rules():
    return Rules(4, 4, 5, Decimal("0.07"), 3, 100000, 1500)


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


DEMO = Plan(tax_rate="0", stop_loss="4,8", take_profit="6,12", trailing_stop="off,5")
