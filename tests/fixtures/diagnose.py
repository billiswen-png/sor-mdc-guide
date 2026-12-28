from live.foreign import Filters
from live.diagnose import assess, GUIDE

def examples():
    from .foreign import ACCOUNT, DATES as PERIOD, sample

    def case(props, *, declared=None):
        original = props if declared is None else declared
        return assess("QINVF", ACCOUNT, Filters(), tables=1, attributes=props,
                      columns=0, records=[],
                      raw=b"big5\n\x02records\x04" + original.replace(b"\x01", b"\x04") + b"\n")

    yield case(b"RowCount=0")
    yield case(b"")
    yield case(b"RowCount=0\x01ErrMsg=" + "未授權".encode("cp950"))
    yield case(b"RowCount=0\x01MSG=Invalid date")
    yield case(b"RowCount=0\x01ErrCode=17")
    yield case(b"RowCount=0", declared=b"RowCount=1")
    yield case(b"RowCount=0\x01ROWCOUNT=0")
    for label in ("missing", "outside", "split"):
        task = "QINVF" if label == "missing" else "QHOIF"
        row = sample(task)
        if label == "missing":
            row.pop("ACNO")
        else:
            row.update(OSTRDDT=b"2025/12/31", ORDDT=b"2026/01/08")
            if label == "outside":
                row.update(TRDDT=b"2026/01/01")
        raw = (b"big5\n\x02records\x04RowCount=1\n\x03" + b"\x01".join(k.encode() for k in row)
               + b"\n" + b"\x01".join(row.values()) + b"\n")
        yield assess(task, ACCOUNT, PERIOD if task == "QHOIF" else Filters(), tables=1,
                     attributes=b"\x01RowCount=1", columns=len(row), records=[row], raw=raw)


def main():
    print("OFFLINE | 十組合成回覆。未登入，電文 0 次。")
    for case in examples():
        print(case.summary())
        print("  " + GUIDE[case.code])
        if case.review_dates:
            print("  DATE_REVIEW | 成交日期和平倉成交日範圍不同。")


if __name__ == "__main__":
    main()
