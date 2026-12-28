"""保留每列來源，一對一配對。金額絕不作為挑選候選列的依據。"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal

from .statement import ECON, IDENTITY, DATES, PRICES
from .report import MONEY, TOTALS, money

STRICT = (*IDENTITY, *DATES, "OSQTY", *PRICES)
BASE = (*IDENTITY, *DATES)
MEASURES = (*TOTALS, *PRICES)


@dataclass(frozen=True)
class Entry:
    loc: str
    fields: dict
    inside: bool

    def key(self, keys):
        return tuple(self.fields[k] for k in keys)

    def priced(self):
        return all(self.key(PRICES))


def grouping(rows, fields):
    groups = defaultdict(list)
    for row in rows:
        groups[row.key(fields)].append(row)
    return groups


def info(entry, repeated):
    f = entry.fields
    flags = []
    if entry.key(ECON) in repeated:
        flags.append("CHECK_REPEAT")
    if not entry.inside:
        flags.append("OUTSIDE")
    if f["TRDDT"][:7] != f["OSTRDDT"][:7]:
        flags.append("CROSS_MONTH")
    if f["TRDDT"] > f["OSTRDDT"]:
        flags.append("DATE_ORDER")
    if not entry.priced():
        flags.append("MISSING_PRICE")
    calc, reason = money(f)
    if reason:
        flags.append("MISSING_AMOUNT" if reason == "MISSING_COST" else "NET_FORMULA")
    return calc, flags


def partition(left, right, coverage, preflight=False):
    """同價同量有多個候選時不依輸入順序湊對。跨期日期差僅列候選。"""
    result = []
    active = {
        "Q": {r.loc: r for r in left},
        "S": {r.loc: r for r in right},
    }
    repeated = {side: {k for k, n in Counter(r.key(ECON) for r in by_loc.values()).items() if n > 1}
                for side, by_loc in active.items()}

    def emit(status, a=None, b=None, group=""):
        data = {"STATUS": status, "GROUP": group}
        issues = set()
        for side, row in (("Q", a), ("S", b)):
            if row is None:
                continue
            active[side].pop(row.loc)
            calc, flags = info(row, repeated[side])
            if not any(start <= row.fields["TRDDT"] <= end for start, end in coverage):
                flags.append("OUT_OF_COVERAGE")
            data[side + "_LOC"] = row.loc
            data[side + "_FLAGS"] = "|".join(flags)
            data[side + "_IN_SCOPE"] = "Y" if row.inside else "N"
            data.update({side + "_" + k: v for k, v in {**row.fields, **calc}.items()})
            issues.update(flags)
        if a and b:
            different = []
            for k in (*DATES, *MEASURES):
                x, y = a.fields[k], b.fields[k]
                if k not in DATES and x and y:
                    data["DIFF_" + k] = format(Decimal(x) - Decimal(y), "f")
                if x != y:
                    different.append(k)
            data["DIFFERENT"] = "|".join(different)
            if status == "PAIRED":
                if set(different) & set((*DATES, "OSQTY", *PRICES)):
                    status = "TERMS_DIFF"
                elif different:
                    status = "AMOUNT_DIFF"
                elif issues - {"CROSS_MONTH"}:
                    status = "CHECK"
                else:
                    status = "MATCH"
        if not (a and a.inside or b and b.inside):
            status = "OUTSIDE"
        if status in ("ONLY_STATEMENT", "ONLY_QHOIF") and "OUT_OF_COVERAGE" in issues:
            status = "OUT_OF_COVERAGE"
        data["STATUS"] = status
        result.append(data)

    serial = 0

    def review_group(a, b):
        nonlocal serial
        serial += 1
        for r in a:
            emit("AMBIGUOUS", a=r, group=f"G{serial}")
        for r in b:
            emit("AMBIGUOUS", b=r, group=f"G{serial}")

    if not preflight:
        # 先找完整契約、日期、口數與兩價唯一相同的組合，再找同日唯一剩餘候選。
        for fields in (STRICT, BASE):
            x, y = [grouping(side.values(), fields) for side in active.values()]
            for key in sorted(x.keys() & y.keys()):
                a, b = x[key], y[key]
                if fields == STRICT and not a[0].priced():
                    continue
                if len(a) == len(b) == 1:
                    emit("PAIRED", a[0], b[0])
                elif fields == BASE:
                    review_group(a, b)

        # 同契約、兩價及口數相同且至少一日期相同或顛倒。跨月邊界保留兩側歸屬。
        fields = (*IDENTITY, "OSQTY", *PRICES)
        x, y = [grouping(side.values(), fields) for side in active.values()]
        for key in sorted(x.keys() & y.keys()):
            a, b = x[key], y[key]
            if not a[0].priced() or not any(r.inside for r in (*a, *b)):
                continue
            if len(a) == len(b) == 1:
                ad, bd = a[0].key(DATES), b[0].key(DATES)
                if ad[0] == bd[0] or ad[1] == bd[1] or ad == bd[::-1]:
                    emit("DATE_CANDIDATE", a[0], b[0])
            elif (set(r.fields["TRDDT"] for r in a) & set(r.fields["TRDDT"] for r in b)
                  or set(r.fields["OSTRDDT"] for r in a) & set(r.fields["OSTRDDT"] for r in b)):
                review_group(a, b)

    for row in list(active["Q"].values()):
        emit("PRECHECK" if preflight else "ONLY_QHOIF", a=row)
    for row in list(active["S"].values()):
        emit("ONLY_STATEMENT", b=row)
    # 輸入列守恆。候選、重複、區間外和缺單都不能消失或使用兩次。
    for side, rows in (("Q", left), ("S", right)):
        locations = [r[side + "_LOC"] for r in result if side + "_LOC" in r]
        if len(locations) != len(rows) or set(locations) != {r.loc for r in rows}:
            raise ValueError("row conservation")
    return result


def summarize(left, right, fields, preflight):
    """直接由區間內的來源列加總。保留原始觀察，不依配對列調整或補差。"""
    groups = [grouping((r for r in rows if r.inside), fields) for rows in (left, right)]
    for key in sorted(groups[0].keys() | groups[1].keys()):
        row = dict(zip(fields, key))
        for side, group in zip(("Q", "S"), groups):
            entries = group.get(key, [])
            if side == "S" and preflight:
                continue
            row[side + "_ROWS"] = len(entries)
            for k in TOTALS:
                if entries and all(e.fields[k] for e in entries):
                    row[side + "_" + k] = format(sum(Decimal(e.fields[k]) for e in entries), "f")
        for k in TOTALS:
            if "Q_" + k in row and "S_" + k in row:
                row["DIFF_" + k] = format(Decimal(row["Q_" + k]) - Decimal(row["S_" + k]), "f")
        yield row
