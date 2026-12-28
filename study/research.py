"""純離線比較。搜尋函式只接收當輪訓練資料，從未傳入任何待測行情。"""

from dataclasses import asdict
from statistics import median

from bars.model import iso
from live.common import Problem
from paper.engine import Portfolio, percent
from paper.risk import Managed
from .design import experiment

ARMS = ("base", "fixed", "rolling")


def span(units):
    return dict(start=iso(units[0][0].start), end=iso(units[-1][-1].start + 60))


def evaluate(symbol, groups, trial, warm, by_day, capital):
    """指定窗口獨立起算，最後分鐘開盤結束。相同窗口使用相同的暖機長度。"""
    blocks = groups if by_day else [[b for chunk in groups for b in chunk]]
    trades, marks = [], []
    offset = forced = fees = taxes = friction = contracts = ambiguous = 0
    for block in blocks:
        if trial is None:
            marks.extend((iso(b.start), "CASH", 0) for b in block[warm:])
            continue
        m, rules = trial.model, trial.rules
        p = Managed(m, symbol, "backtest", rules) if rules else Portfolio(m, symbol, "backtest")
        for b in block[:warm]:
            p.append(b)
        for b in block[warm:-1]:
            p.on_bar(b)
        # 事先規定這根開盤只准平倉。不讓前段持倉免費消失，也不在收盤回填價格。
        last = block[-1]
        p.pending = None
        if p.position:
            p.leg(last.start, int(last.open), "OPEN", -p.position, (None, None), "WINDOW_END")
            forced += 1
        p.mark(last.start, int(last.open), "END")
        trades.extend(p.trades)
        fees += p.fees
        taxes += p.taxes
        friction += p.friction
        contracts += sum(f["contracts"] for f in p.fills)
        ambiguous += getattr(p, "ambiguous", 0)
        marks.extend((e["minute"], e["event"], offset + e["equity"] - capital) for e in p.equity)
        offset = marks[-1][2]
    peak = draw = 0
    for _, _, value in marks:
        peak = max(peak, value)
        draw = max(draw, peak - value)
    pnl = [t["net"] for t in trades]
    if sum(pnl) != offset:
        raise Problem("逐筆交易與權益無法對帳，停止評分。")
    return dict(candidate=trial.key if trial else "CASH", bars=sum(map(len, blocks)), net=offset,
                max_drawdown=draw, natural=len(pnl) - forced, forced=forced, trades=len(pnl),
                wins=sum(v > 0 for v in pnl), contracts=contracts, fees=fees, taxes=taxes,
                slippage_cost=friction, ambiguous=ambiguous, return_pct=percent(offset, capital),
                state="CASH" if not trial else ("OK" if pnl else "NO_TRADE")), marks, trades


def neighbors(trials, ranking, winner):
    """只用既有訓練排名，找與第一名相差一個參數、相鄰一格的候選。"""
    axes = ("fast", "slow", "stop_loss", "take_profit", "trailing_stop", "daily_loss")
    parameters = {t.key: t.params() for t in trials}
    selected = parameters[winner["candidate"]]
    nearest = {}
    for row in ranking:
        other = parameters[row["candidate"]]
        changed = [k for k in axes if selected[k] != other[k]]
        if len(changed) != 1:
            continue
        key = changed[0]
        delta = (other[key] or 0) - (selected[key] or 0)
        side = (key, delta > 0)
        if side not in nearest or abs(delta) < nearest[side][0]:
            nearest[side] = (abs(delta), row)
    result = []
    for (key, _), (_, row) in sorted(nearest.items()):
        value = parameters[row["candidate"]][key]
        result.append(dict(candidate=row["candidate"], axis=key, value=value,
                           score=row["score"] if row["eligible"] else None))
    return result


def search(symbol, training, plan, trials, warm):
    ranking = []
    for trial in trials:
        stats = evaluate(symbol, training, trial, warm, plan.day_window, plan.capital)[0]
        score = stats["net"] - (stats["max_drawdown"] if plan.objective == "net-dd" else 0)
        ranking.append(dict(**stats, score=score, eligible=stats["natural"] >= plan.min_trades))
    ranking.sort(key=lambda r: (not r["eligible"], -r["score"], r["max_drawdown"],
                                r["contracts"], r["candidate"]))
    for i, row in enumerate(ranking, 1):
        row["rank"] = i if row["eligible"] else None
    valid = [r for r in ranking if r["eligible"]]
    winner = valid[0] if valid else None
    return dict(candidate=winner["candidate"] if winner else "CASH", eligible=len(valid),
                neighbors=neighbors(trials, ranking, winner) if winner else [],
                winner=winner, runner_up=valid[1]["score"] if len(valid) > 1 else None,
                median_score=median(r["score"] for r in valid) if valid else None), ranking


def score_period(symbol, testing, plan, choices, warm, name, detail):
    metrics = {}
    for arm, trial in zip(ARMS, choices, strict=True):
        row, marks, trades = evaluate(symbol, testing, trial, warm, plan.day_window, plan.capital)
        metrics[arm] = row
        detail["trades"].extend(dict(fold=name, arm=arm, candidate=row["candidate"], **t) for t in trades)
        detail["marks"].extend(dict(fold=name, arm=arm, minute=ts, event=event, net=n) for ts, event, n in marks)
    return metrics


def combine(folds, marks, arm, capital):
    """只串接互不重疊的測試期。累加各期淨額，從整條權益序列重算最大回撤。"""
    stats = [f["test"][arm] for f in folds]
    totals = {k: sum(s[k] for s in stats) for k in ("net", "bars", "trades", "wins", "forced", "fees",
              "taxes", "slippage_cost", "contracts", "ambiguous")}
    offset, peak, dd = 0, 0, 0
    offsets = {}
    for fold in folds:
        offsets[fold["name"]] = offset
        offset += fold["test"][arm]["net"]
    for item in marks:
        if item["arm"] != arm:
            continue
        value = offsets[item["fold"]] + item["net"]
        peak = max(peak, value)
        dd = max(dd, peak - value)
        item["cumulative_net"] = value
    positives = sum(r["net"] > 0 for r in stats)
    return dict(**totals, max_drawdown=dd, positive=positives, periods=len(folds),
                worst=min(s["net"] for s in stats), idle=sum(s["trades"] == 0 for s in stats),
                win_rate_pct=percent(totals["wins"], totals["trades"]), return_pct=percent(offset, capital))


def fit(symbol, rows, plan):
    groups, excluded, base, trials, windows, final, warm = experiment(rows, plan)
    table = {t.key: t for t in trials}
    table["CASH"] = None
    detail = dict(grid=[], trades=[], marks=[])
    folds = []
    first = None
    for index, (a, b, c, d) in enumerate(windows, 1):
        name = f"W{index:02d}"
        training, testing = groups[a:b], groups[c:d]
        pick, scores = search(symbol, training, plan, trials, warm)
        if index == 1:
            first = pick["candidate"]
        detail["grid"].extend(dict(fold=name, **r) for r in scores)
        test = score_period(symbol, testing, plan, (base, table[first], table[pick["candidate"]]),
                            warm, name, detail)
        folds.append(dict(name=name, train_span=span(training), test_span=span(testing),
                          bounds=[a, b, c, d], pick=pick, test=test))
    totals = {arm: combine(folds, detail["marks"], arm, plan.capital) for arm in ARMS}
    a, b, c, d = final
    final_pick, scores = search(symbol, groups[a:b], plan, trials, warm)
    detail["grid"].extend(dict(fold="REFIT", **r) for r in scores)
    refit = dict(train_span=span(groups[a:b]), test_span=span(groups[c:d]), bounds=list(final), pick=final_pick)
    report = dict(symbol=symbol, plan=asdict(plan), baseline=base.params(),
                  candidates=[t.params() for t in trials], folds=folds, totals=totals, refit=refit,
                  initial=first, warm=warm, units=len(groups), excluded=excluded, unused=windows[0][0],
                  intervals=[span([g]) for g in groups] if plan.day_window else [],
                  changes=sum(x["pick"]["candidate"] != y["pick"]["candidate"] for x, y in zip(folds, folds[1:])),
                  trials=len(detail["grid"]))
    return report, detail


def verify(symbol, rows, plan, report):
    """只評估已經鎖定的三條路徑。這裡不呼叫 search，也不再依測試成績排序。"""
    groups, _, base, trials, _, final, warm = experiment(rows, plan)
    if symbol != report["symbol"] or list(final) != report["refit"]["bounds"] or asdict(plan) != report["plan"]:
        raise Problem("最終測試與先前計畫不符。")
    table = {t.key: t for t in trials}
    table["CASH"] = None
    choices = (base, table[report["initial"]], table[report["refit"]["pick"]["candidate"]])
    detail = dict(trades=[], marks=[])
    testing = groups[final[2]:final[3]]
    test = score_period(symbol, testing, plan, choices, warm, "FINAL", detail)
    for e in detail["marks"]:
        e["cumulative_net"] = e["net"]
    return test, detail
