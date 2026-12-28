"""七項國外帳務合成練習。直接執行 python -m live.foreign_demo，不讀憑證或 SDK。"""

from .common import Problem
from .foreign import FOREIGN, Filters
from .records import project, read_account, request

ACCOUNT = read_account("DEMO-00001")
DATES = Filters(start="2026-01-02", end="2026-01-05")
OPTIONS = {"QBalF": Filters(currency="USD"), "QHOIF": DATES}
CONTRACT = dict(EXG="SIM", CURRENCY="USD", COMTYPE="0", COMNO="TEST", COMYM="202603")
CLOSED = dict(EXH="SIM", CURRENCY="USD", COMTYPE="0", COMNO="TEST", COMYM="202603",
              BS="B", TRDDT="2026/01/02", OSTRDDT="2026/01/05", OSQTY="1",
              OSPRTLOS="14.50", FEE="2.00", TAX="0", NETRTLOS="12.50")
DATA = {
    "QBalF": dict(CURRENCY="USD", DBALN="1234.56", DBALNE="750.00"),
    "QINVF": dict(CONTRACT, BCOPTQTY="2", SCOPTQTY="0"),
    "QOpnPosF": dict(CONTRACT, TRDDT="2026/01/02", BS="B", OTQTY="2"),
    "QYINVF": dict(CONTRACT, BSOPTQTY="3", SSOPTQTY="0", BCOPTQTY="2", SCOPTQTY="0"),
    "QYOpnPosF": dict(CONTRACT, TDATE="20260102", TTIME="150100", BS="B", TRDQTY="3"),
    "QOIF": CLOSED,
    "QHOIF": dict(CLOSED, ORDDT="2026/01/05"),
}


def sample(name):
    return {k: v.encode("ascii") for k, v in dict(DATA[name], BKNO="DEMO", ACNO="00001", TASKID=name).items()}


def main():
    print("OFFLINE | 合成國外帳務，未登入，電文 0 次。每個案例獨立。")
    for name, label in FOREIGN.items():
        filters = OPTIONS.get(name, Filters())
        # 只展示鍵名，避免養成輸出完整請求的習慣。
        parts = request(ACCOUNT, name, 1, filters).split(b"\x01")[2:]
        keys = ", ".join(p.split(b"=")[0].decode("ascii") for p in parts)
        print(f"{name} {label} | {keys}")
        values, = project([sample(name)], name, ACCOUNT, filters)
        print("  " + " ".join(f"{k}={v}" for k, v in values.items()))
    try:
        project([dict(sample("QINVF"), MSG=b"partial")], "QINVF", ACCOUNT)
    except Problem:
        print("UNKNOWN | 合成回覆附帶訊息，整批不採用。")


if __name__ == "__main__":
    main()
