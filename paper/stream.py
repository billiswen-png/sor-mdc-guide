"""第 17、18 課。分 K 回測、離線事件重播與即時行情共用同一個帳本。"""

from dataclasses import replace

from bars.model import Bar, REALTIME, OPEN, UPDATE, CLOSE, iso
from live.common import Problem
from .data import check_bar, select


class Forward:
    """每次呼叫代表一批資料。歷史只暖機，不能用同一批行情決策又成交。"""

    def __init__(self, account):
        self.account = account
        self.volume = {}  # 每分鐘自己的累計量
        self.started = False

    def warm(self, book, start):
        p = self.account
        n = p.model.slow - 1
        # 只讀本次收盤之前的連續尾段。休市、缺口或未定案就從較新的一側重算。
        tail = []
        for row in book.db.execute("SELECT * FROM minutes WHERE start<? ORDER BY start DESC LIMIT ?",
                                   (start, n)):
            bar = Bar(*row)
            if bar.start != start - 60 * (1 + len(tail)) or bar.state != "CLOSED" or not bar.volume:
                break
            check_bar(bar)
            tail.append(bar)
        for bar in reversed(tail):
            p.append(bar)
        p.warm = len(tail)

    def __call__(self, book, changes, now):
        p = self.account
        current = now // 60 * 60
        if any(action == "CONFLICT" for _, _, action in changes):
            raise Problem("本次收盤資料衝突，暫停模擬。")
        ready = p.pending
        initial_fills = len(p.fills)
        for bar, flags, action in changes:
            if action != "WRITE" or not flags & REALTIME:
                continue
            check_bar(bar)
            if flags & CLOSE:
                if not 0 <= now - (bar.start + 60) <= 10:
                    raise Problem("收到延遲的收盤事件，停止模擬。")
                if not self.started:
                    if book is not None:
                        self.warm(book, bar.start)
                    self.started = True
                p.close(bar)
                if p.mode == "live":
                    print("PAPER", p.label, iso(bar.start), "收盤｜部位", p.position,
                          "下一分方向", p.pending["target"] if p.pending else "無變動", flush=True)
            elif bar.start == current and flags & (OPEN | UPDATE):
                # 累計量第一次出現只當作基準。新分鐘的開棒常和舊分鐘收盤一起送來。
                previous = self.volume.get(current)
                self.volume[current] = max(bar.volume, previous or 0)
                # 一批最多調整一次部位。已成交後，同批剩下的更新只推進量的基準。
                if (len(p.fills) == initial_fills and flags & UPDATE and previous is not None and bar.volume > previous
                        and p.last is not None and current == p.last + 60):
                    count = len(p.fills)
                    p.on_update(current, int(bar.close), (previous, bar.volume), ready)
                    if p.mode == "live" and p.position and len(p.fills) == count:
                        # 即使觀察在收盤前結束，也保留最後合格更新的估值。
                        if not p.equity or int(bar.close) != p.equity[-1]["mark"]:
                            p.mark(current, int(bar.close), "UPDATE")
                    if p.mode == "live" and len(p.fills) != count:
                        print("PAPER", p.label, iso(current), "本機模擬成交｜部位", p.position,
                              p.fills[-1]["reason"], flush=True)
        self.volume = {k: v for k, v in self.volume.items() if k >= current}
        self.check_time(now)

    def check_time(self, now):
        if self.started and now > self.account.last + 120 + 10:
            raise Problem("應收盤的分鐘未在期限內到達，停止模擬。")


def simulate(account, rows, since=None, until=None):
    selected, account.skipped = select(rows, since, until)
    if len(selected) < account.model.slow + 1:
        raise Problem("區間至少要有 slow + 1 根連續收盤棒。")
    if account.mode == "backtest":
        for bar in selected:
            account.on_bar(bar)
    elif account.mode == "replay":
        # 人工排出事件順序：開盤首筆作基準，有第二筆才以該分末價模擬最後一次更新。
        # 策略在這一分的 CLOSE 以前看不到這一分的收盤價。
        feed = Forward(account)
        def open_event(b):
            first = replace(b, high=b.open, low=b.open, close=b.open, volume=1, state="OPEN")
            return first, REALTIME | OPEN, "WRITE"

        feed(None, [open_event(selected[0])], selected[0].start)
        for i, bar in enumerate(selected):
            if bar.volume > 1:
                feed(None, [(replace(bar, state="OPEN"), REALTIME | UPDATE, "WRITE")], bar.start + 59)
            batch = [(bar, REALTIME | CLOSE, "WRITE")]
            if i + 1 < len(selected):
                batch.append(open_event(selected[i + 1]))
            feed(None, batch, bar.start + 60)
    else:
        raise Problem("未指定離線模式。")
    return account
